from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from greaseweazle_gui.disk_formats import DISK_FORMATS, DiskFormat
from greaseweazle_gui.image_detection import detect_image_format

CATALOG = DISK_FORMATS + tuple(
    DiskFormat(name, "", name, suffix, cylinders, heads, 10)
    for name, suffix, cylinders, heads in (
        ("acorn.dfs.ss", ".ssd", 40, 1),
        ("acorn.dfs.ss80", ".ssd", 80, 1),
        ("acorn.dfs.ds", ".dsd", 40, 2),
        ("acorn.dfs.ds80", ".dsd", 80, 2),
        ("acorn.adfs.800", ".adf", 80, 2),
    )
)


def adfs_image(size: int, declared_sectors: int | None = None) -> bytes:
    image = bytearray(size)
    sectors = size // 256 if declared_sectors is None else declared_sectors
    image[0xFC:0xFF] = sectors.to_bytes(3, "little")
    image[0x201:0x205] = b"Hugo"
    return bytes(image)


def dfs_catalogue(sectors: int, files: int = 1) -> bytes:
    catalogue = bytearray(512)
    catalogue[:8] = b"GAMES   "
    catalogue[0x105] = files * 8
    catalogue[0x106] = sectors >> 8
    catalogue[0x107] = sectors & 0xFF
    return bytes(catalogue)


class ImageDetectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = patch(
            "greaseweazle_gui.image_detection.supported_formats",
            return_value=CATALOG,
        )
        self.catalog.start()
        self.addCleanup(self.catalog.stop)

    def test_atari_boot_sector_content_overrides_unknown_extension(self) -> None:
        header = bytearray(512)
        header[11:13] = (512).to_bytes(2, "little")
        header[13] = 2
        header[19:21] = (1600).to_bytes(2, "little")
        header[24:26] = (10).to_bytes(2, "little")
        header[26:28] = (2).to_bytes(2, "little")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "mystery.bin"
            path.write_bytes(header)

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "content")
        self.assertIsNotNone(guess.disk_format)
        assert guess.disk_format is not None
        self.assertEqual(guess.disk_format.gw_format, "atarist.800")

    def test_st_extension_and_size_are_used_when_content_is_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "disk.st"
            with path.open("wb") as image:
                image.truncate(80 * 2 * 9 * 512)

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "extension")
        self.assertIsNotNone(guess.disk_format)
        assert guess.disk_format is not None
        self.assertEqual(guess.disk_format.gw_format, "atarist.720")

    def test_scp_track_table_selects_lossless_raw_write_and_geometry(self) -> None:
        header = bytearray(0x2B0)
        header[:3] = b"SCP"
        struct.pack_into("<I", header, 0x10, 0x2B0)
        struct.pack_into("<I", header, 0x10 + 159 * 4, 0x400)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "protected.scp"
            path.write_bytes(header)

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "content")
        self.assertIsNotNone(guess.disk_format)
        assert guess.disk_format is not None
        self.assertEqual(guess.disk_format.gw_format, "")
        self.assertEqual(guess.disk_format.cylinders, 80)
        self.assertEqual(guess.disk_format.heads, 2)

    def test_unknown_image_requires_manual_selection(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "mystery.bin"
            path.write_bytes(b"not a recognised image")

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "unknown")
        self.assertIsNone(guess.disk_format)

    def test_hfe_v1_header_selects_direct_write_and_geometry(self) -> None:
        header = bytearray(1024)
        header[:8] = b"HXCPICFE"
        header[9] = 82
        header[10] = 2
        header[18:20] = (1).to_bytes(2, "little")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "disk.hfe"
            path.write_bytes(header)

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "content")
        self.assertIsNotNone(guess.disk_format)
        assert guess.disk_format is not None
        self.assertEqual(guess.disk_format.label, "HxC HFE v1")
        self.assertEqual(guess.disk_format.cylinders, 82)
        self.assertEqual(guess.disk_format.heads, 2)
        self.assertTrue(guess.disk_format.direct_write)
        self.assertFalse(guess.disk_format.raw_flux)

    def test_hfe_v3_header_is_recognised(self) -> None:
        header = bytearray(1024)
        header[:8] = b"HXCHFEV3"
        header[9] = 80
        header[10] = 1
        header[18:20] = (1).to_bytes(2, "little")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "disk.hfe"
            path.write_bytes(header)

            guess = detect_image_format(path)

        self.assertIsNotNone(guess.disk_format)
        assert guess.disk_format is not None
        self.assertEqual(guess.disk_format.label, "HxC HFE v3")
        self.assertEqual(guess.disk_format.heads, 1)

    def test_invalid_hfe_is_not_accepted_from_extension_alone(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "broken.hfe"
            path.write_bytes(b"not an HFE image")

            guess = detect_image_format(path)

        self.assertEqual(guess.method, "unknown")
        self.assertIsNone(guess.disk_format)
        self.assertIn("valid HxC HFE", guess.explanation)

    def detect(self, name: str, data: bytes, size: int | None = None):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / name
            path.write_bytes(data)
            if size is not None:
                with path.open("r+b") as image:
                    image.truncate(size)
            return detect_image_format(path)

    def assert_format(self, guess, gw_format: str, method: str = "content") -> None:
        self.assertIsNotNone(guess.disk_format, guess.explanation)
        self.assertEqual(guess.disk_format.gw_format, gw_format)
        self.assertEqual(guess.method, method)

    def test_adfs_images_named_adf_are_not_taken_as_amiga(self) -> None:
        for size, expected in (
            (163840, "acorn.adfs.160"),
            (327680, "acorn.adfs.320"),
            (655360, "acorn.adfs.640"),
        ):
            with self.subTest(size=size):
                self.assert_format(self.detect("disc.adf", adfs_image(size)), expected)

    def test_adfs_content_overrides_a_misleading_extension(self) -> None:
        guess = self.detect("disc.ads", adfs_image(327680))

        self.assert_format(guess, "acorn.adfs.320")

    def test_adfs_sector_count_mismatch_is_explained(self) -> None:
        guess = self.detect("disc.adf", adfs_image(163840, declared_sectors=1280))

        self.assert_format(guess, "acorn.adfs.160")
        self.assertIn("1280 sectors", guess.explanation)

    def test_adfs_signature_at_an_unknown_size_is_not_guessed(self) -> None:
        guess = self.detect("disc.adf", adfs_image(200704))

        self.assertIsNone(guess.disk_format)
        self.assertEqual(guess.method, "unknown")

    def test_amiga_signature_and_size_select_amigados(self) -> None:
        guess = self.detect("disk.adf", b"DOS\0", 901120)

        self.assert_format(guess, "amiga.amigados")

    def test_unsigned_amiga_sized_adf_is_an_extension_guess(self) -> None:
        guess = self.detect("game.adf", b"", 901120)

        self.assert_format(guess, "amiga.amigados", "extension")

    def test_unsigned_800k_adf_is_guessed_as_adfs(self) -> None:
        guess = self.detect("disc.adf", b"", 819200)

        self.assert_format(guess, "acorn.adfs.800", "extension")

    def test_adf_of_unknown_size_is_not_assumed_to_be_amiga(self) -> None:
        guess = self.detect("mystery.adf", b"", 327680)

        self.assertIsNone(guess.disk_format)
        self.assertIn(".adf", guess.explanation)

    def test_dfs_track_count_comes_from_the_catalogue(self) -> None:
        for name, sectors, expected in (
            ("disc.ssd", 400, "acorn.dfs.ss"),
            ("disc.ssd", 800, "acorn.dfs.ss80"),
            ("disc.dsd", 400, "acorn.dfs.ds"),
            ("disc.dsd", 800, "acorn.dfs.ds80"),
        ):
            with self.subTest(name=name, sectors=sectors):
                guess = self.detect(name, dfs_catalogue(sectors), sectors * 128)
                self.assert_format(guess, expected)

    def test_dfs_sides_are_found_without_a_known_extension(self) -> None:
        side = dfs_catalogue(800).ljust(2560, b"\0")
        single = self.detect("disc.img", side, 204800)
        double = self.detect("disc.img", side + side, 409600)

        self.assert_format(single, "acorn.dfs.ss80")
        self.assert_format(double, "acorn.dfs.ds80")

    def test_ssd_without_a_valid_catalogue_falls_back_to_extension(self) -> None:
        guess = self.detect("blank.ssd", b"", 102400)

        self.assert_format(guess, "acorn.dfs.ss", "extension")


if __name__ == "__main__":
    unittest.main()
