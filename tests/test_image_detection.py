from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from greaseweazle_gui.disk_formats import DISK_FORMATS, DiskFormat
from greaseweazle_gui.image_detection import (
    ImageFormatGuess,
    detect_image_format,
    presentation_suffix,
)

CATALOG = (
    DISK_FORMATS
    + tuple(
        DiskFormat(name, "", name, suffix, cylinders, heads, 10)
        for name, suffix, cylinders, heads in (
            ("acorn.dfs.ss", ".ssd", 40, 1),
            ("acorn.dfs.ss80", ".ssd", 80, 1),
            ("acorn.dfs.ds", ".dsd", 40, 2),
            ("acorn.dfs.ds80", ".dsd", 80, 2),
            ("acorn.adfs.800", ".img", 80, 2),
            ("commodore.1541", ".d64", 40, 1),
            ("commodore.1571", ".d71", 35, 2),
            ("commodore.1581", ".d81", 80, 2),
            ("commodore.cmd.fd2000.dd", ".d1m", 81, 2),
            ("apple2.appledos.140", ".do", 35, 1),
            ("apple2.prodos.140", ".po", 35, 1),
        )
    )
    + (
        DiskFormat("ibm.720", "", "ibm.720", ".img", 80, 2, 9),
        DiskFormat("ibm.1440", "", "ibm.1440", ".img", 80, 2, 18),
        DiskFormat("msx.1dd", "", "msx.1dd", ".img", 80, 1, 9),
    )
)


def fat_boot(cylinders: int, heads: int, sectors: int, jump: bytes = b"") -> bytes:
    boot = bytearray(512)
    boot[: len(jump)] = jump
    boot[11:13] = (512).to_bytes(2, "little")
    boot[13] = 2
    boot[19:21] = (cylinders * heads * sectors).to_bytes(2, "little")
    boot[24:26] = sectors.to_bytes(2, "little")
    boot[26:28] = heads.to_bytes(2, "little")
    return bytes(boot)


def cbm_image(size: int, header_offset: int = 0x16500, header: bytes = b"\x12\x01A"):
    image = bytearray(size)
    image[header_offset : header_offset + len(header)] = header
    return bytes(image)


def apple_dos33(prodos_order: bool) -> bytes:
    image = bytearray(143360)
    vtoc = 0x11000
    image[vtoc + 1 : vtoc + 3] = b"\x11\x0f"
    image[vtoc + 0x27] = 0x7A
    image[vtoc + 0x35] = 16
    sector14 = vtoc + (0x100 if prodos_order else 0xE00)
    image[sector14 + 1 : sector14 + 3] = b"\x11\x0d"
    return bytes(image)


def apple_prodos(prodos_order: bool) -> bytes:
    image = bytearray(143360)
    block2 = 0x400 if prodos_order else 0xB00
    image[block2 + 2] = 3
    image[block2 + 4] = 0xF4
    image[block2 + 5 : block2 + 9] = b"DISK"
    image[block2 + 0x23] = 0x27
    image[block2 + 0x24] = 0x0D
    return bytes(image)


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

    def test_unsigned_amiga_sized_image_is_a_size_guess(self) -> None:
        for name in ("game.adf", "game.bin"):
            with self.subTest(name=name):
                guess = self.detect(name, b"", 901120)
                self.assert_format(guess, "amiga.amigados", "size")

    def test_amiga_signature_wins_over_a_wrong_extension(self) -> None:
        guess = self.detect("disk.d64", b"DOS\0", 901120)

        self.assert_format(guess, "amiga.amigados")
        self.assertIn(".d64 extension suggests a different format", guess.explanation)

    def test_adfs_800k_root_directory_is_recognised(self) -> None:
        for offset, name in ((0x401, b"Nick"), (0x801, b"Nick"), (0x401, b"Hugo")):
            with self.subTest(offset=offset, name=name):
                image = bytearray(819200)
                image[offset : offset + 4] = name
                self.assert_format(
                    self.detect("disc.adf", bytes(image)), "acorn.adfs.800"
                )

    def test_commodore_images_are_recognised_under_any_name(self) -> None:
        for name, image, expected in (
            ("game.img", cbm_image(174848), "commodore.1541"),
            ("game.adf", cbm_image(175531), "commodore.1541"),
            ("game.d64", cbm_image(196608), "commodore.1541"),
            ("game.d64", cbm_image(349696), "commodore.1571"),
            ("game.img", cbm_image(819200, 0x61800, b"\x28\x03D"), "commodore.1581"),
        ):
            with self.subTest(name=name, size=len(image)):
                self.assert_format(self.detect(name, image), expected)

    def test_commodore_size_without_a_bam_is_only_a_size_guess(self) -> None:
        self.assert_format(
            self.detect("blank.bin", b"", 174848), "commodore.1541", "size"
        )
        self.assert_format(
            self.detect("blank.bin", b"", 829440), "commodore.cmd.fd2000.dd", "size"
        )

    def test_800k_image_is_adfs_or_1581_by_content_not_size(self) -> None:
        guess = self.detect("disc.d81", b"", 819200)

        self.assert_format(guess, "commodore.1581", "extension")

    def test_apple_sector_order_is_read_from_the_catalogue(self) -> None:
        for name, image, expected in (
            ("disk.po", apple_dos33(prodos_order=False), "apple2.appledos.140"),
            ("disk.do", apple_dos33(prodos_order=True), "apple2.prodos.140"),
            ("disk.dsk", apple_prodos(prodos_order=True), "apple2.prodos.140"),
            ("disk.po", apple_prodos(prodos_order=False), "apple2.appledos.140"),
        ):
            with self.subTest(name=name, expected=expected):
                self.assert_format(self.detect(name, image), expected)

    def test_blank_apple_image_falls_back_to_extension(self) -> None:
        guess = self.detect("blank.po", b"", 143360)

        self.assert_format(guess, "apple2.prodos.140", "extension")

    def test_pc_boot_sector_selects_ibm_and_st_extension_selects_atari(self) -> None:
        pc = fat_boot(80, 2, 9, jump=b"\xeb\x3c\x90")
        self.assert_format(self.detect("disk.img", pc, 737280), "ibm.720")
        self.assert_format(self.detect("disk.st", pc, 737280), "atarist.720")
        self.assert_format(
            self.detect("disk.adf", fat_boot(80, 2, 18, b"\xeb\x3c\x90"), 1474560),
            "ibm.1440",
        )
        self.assert_format(
            self.detect("disk.img", fat_boot(80, 2, 9, b"\x60\x38"), 737280),
            "atarist.720",
        )

    def test_msx_boot_sector_selects_msx(self) -> None:
        boot = fat_boot(80, 1, 9, jump=b"\xeb\xfe\x90")

        self.assert_format(self.detect("game.dsk", boot, 368640), "msx.1dd")

    def test_dfs_image_larger_than_its_catalogue_gets_a_format_that_holds_it(
        self,
    ) -> None:
        guess = self.detect("padded.ssd", dfs_catalogue(400), 204800)

        self.assert_format(guess, "acorn.dfs.ss80")
        self.assertIn("declares 40 tracks", guess.explanation)

    def test_unsigned_pc_image_is_guessed_from_extension_and_size(self) -> None:
        guess = self.detect("disk.img", b"", 1474560)

        self.assert_format(guess, "ibm.1440", "extension")

    def test_track_containers_are_recognised_by_signature(self) -> None:
        for name, data, suffix in (
            ("disk.img", b"IMD 1.18: 01/01/2020", ".imd"),
            ("disk.img", b"EXTENDED CPC DSK File\r\nDisk-Info\r\n", ".dsk"),
            ("disk.edsk", b"EXTENDED CPC DSK File\r\nDisk-Info\r\n", ".edsk"),
            ("disk.img", b"MV - CPCEMU Disk-File\r\nDisk-Info\r\n", ".dsk"),
            ("disk.adf", b"CAPS\0\0\0\x0c", ".ipf"),
            ("disk.img", b"TD\0\x15", ".td0"),
            ("disk.st", b"\x0e\x0f\0\x09\0\x01\0\0\0\x4f", ".msa"),
        ):
            with self.subTest(name=name, suffix=suffix):
                guess = self.detect(name, data)
                self.assertEqual(guess.method, "content")
                self.assertTrue(guess.disk_format.direct_write)
                self.assertFalse(guess.disk_format.raw_flux)
                self.assertEqual(guess.disk_format.suffix, suffix)

    def test_a2r_version_2_is_not_offered_as_readable_flux(self) -> None:
        guess = self.detect("disk.img", b"A2R2\xff\n\r\n")

        self.assertIsNone(guess.disk_format)

    def test_fat_size_mismatch_is_explained(self) -> None:
        guess = self.detect("disk.img", fat_boot(80, 2, 18, b"\xeb\x3c\x90"), 737280)

        self.assert_format(guess, "ibm.1440")
        self.assertIn("truncated or padded", guess.explanation)

    def test_double_sided_dfs_named_ssd_is_recognised(self) -> None:
        side = dfs_catalogue(800).ljust(2560, b"\0")

        guess = self.detect("disc.ssd", side + side, 409600)

        self.assert_format(guess, "acorn.dfs.ds80")

    def test_extension_is_not_believed_for_an_image_it_cannot_hold(self) -> None:
        for name, size in (("d.adl", 819200), ("d.d64", 819200), ("d.ads", 327680)):
            with self.subTest(name=name):
                guess = self.detect(name, b"\xff", size)
                self.assertIsNone(guess.disk_format)
                self.assertIn("too large", guess.explanation)

    def test_blank_80_track_ssd_gets_the_80_track_format(self) -> None:
        guess = self.detect("blank.ssd", b"\xff", 204800)

        self.assert_format(guess, "acorn.dfs.ss80", "extension")

    def test_empty_file_is_not_a_disk_image(self) -> None:
        guess = self.detect("empty.d64", b"")

        self.assertIsNone(guess.disk_format)
        self.assertIn("empty", guess.explanation)

    def test_a2r_keeps_its_own_suffix(self) -> None:
        guess = self.detect("disk.a2r", b"A2R3\xff\n\r\n")

        self.assertEqual(guess.disk_format.suffix, ".a2r")
        self.assertTrue(guess.disk_format.raw_flux)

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


class PresentationSuffixTests(unittest.TestCase):
    D81 = DiskFormat("1581", "", "commodore.1581", ".d81", 80, 2, 10)
    IBM = DiskFormat("ibm.720", "", "ibm.720", ".img", 80, 2, 9)

    def test_identified_image_is_given_the_suffix_of_its_contents(self) -> None:
        guess = ImageFormatGuess(self.D81, "content", "")

        self.assertEqual(presentation_suffix(Path("game.img"), self.D81, guess), ".d81")
        self.assertIsNone(presentation_suffix(Path("game.D81"), self.D81, guess))

    def test_an_override_leaves_a_file_gw_can_read_alone(self) -> None:
        guess = ImageFormatGuess(self.D81, "content", "")

        self.assertIsNone(presentation_suffix(Path("disk.imd"), self.IBM, guess))

    def test_extension_guess_does_not_rename(self) -> None:
        guess = ImageFormatGuess(self.IBM, "extension", "")

        self.assertIsNone(presentation_suffix(Path("disk.st"), self.IBM, guess))

    def test_suffix_gw_rejects_is_replaced_even_on_override(self) -> None:
        guess = ImageFormatGuess(None, "unknown", "")

        self.assertEqual(
            presentation_suffix(Path("mystery.bin"), self.IBM, guess), ".img"
        )


if __name__ == "__main__":
    unittest.main()
