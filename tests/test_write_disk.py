from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from greaseweazle_gui.disk_formats import (
    DISK_FORMATS,
    RAW_FLUX_FORMAT,
    DiskFormat,
)
from greaseweazle_gui.write_disk import (
    DEFAULT_RETRIES,
    TIGHT_DISKDEFS,
    WriteOptions,
    describe_write_failure,
    gw_error_message,
    oversize_message,
    parse_write_progress,
    write_disk,
)

RETRIES = ["--retries", str(DEFAULT_RETRIES)]
ADFS_M = next(item for item in DISK_FORMATS if item.gw_format == "acorn.adfs.320")
ADFS_S = next(item for item in DISK_FORMATS if item.gw_format == "acorn.adfs.160")
VERIFY_FAILURE = [
    "T7.0: Erasing Track\n",
    "T7.0: Writing Track (IBM MFM (16/16 sectors))\n",
    "T8.0: Erasing Track\n",
    "T8.0: Writing Track (IBM MFM (16/16 sectors))\n",
    "T8.0: Erasing Track\n",
    "T8.0: Writing Track (Verify Failure: Retry #1)\n",
    "T8.0: Erasing Track\n",
    "T8.0: Writing Track (Verify Failure: Retry #2)\n",
    "T8.0: Erasing Track\n",
    "T8.0: Writing Track (Verify Failure: Retry #3)\n",
    "** FATAL ERROR:\n",
    "Failed to verify Track 8.0\n",
]


def fake_process(lines: list[str], return_code: int = 0) -> Mock:
    process = Mock()
    process.stdout = lines
    process.wait.return_value = return_code
    process.poll.return_value = return_code
    return process


class WriteDiskTests(unittest.TestCase):
    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_sector_image_uses_confirmed_format(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(
            ["T79.1: Writing Track\n", "All tracks verified\n"]
        )

        result = write_disk(Path("disk.adf"), DISK_FORMATS[0])

        self.assertTrue(result.succeeded)
        self.assertTrue(result.verified)
        self.assertEqual(
            popen.call_args.args[0],
            [
                "/usr/bin/gw",
                "write",
                "--format",
                "amiga.amigados",
                *RETRIES,
                "disk.adf",
            ],
        )

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_adfs_defaults_to_tight_gaps_and_pre_erase(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(["All tracks verified\n"])

        write_disk(Path("disc.adf"), ADFS_M)

        self.assertEqual(
            popen.call_args.args[0],
            [
                "/usr/bin/gw",
                "write",
                "--diskdefs",
                str(TIGHT_DISKDEFS),
                "--format",
                "acorn.adfs.320.tight",
                *RETRIES,
                "--pre-erase",
                "disc.adf",
            ],
        )

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_chosen_options_replace_the_defaults(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(["All tracks verified\n"])

        write_disk(Path("disc.adf"), ADFS_M, options=WriteOptions(retries=12))

        self.assertEqual(
            popen.call_args.args[0],
            [
                "/usr/bin/gw",
                "write",
                "--format",
                "acorn.adfs.320",
                "--retries",
                "12",
                "disc.adf",
            ],
        )

    @patch("greaseweazle_gui.write_disk.format_capacity", return_value=None)
    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_misnamed_image_reaches_gw_under_the_suffix_of_its_contents(
        self, _which: object, popen: Mock, _capacity: object
    ) -> None:
        seen: dict[str, object] = {}

        def run(command: list[str], **_kwargs: object) -> Mock:
            link = Path(command[-1])
            seen["suffix"] = link.suffix
            seen["content"] = link.read_bytes()
            return fake_process(["All tracks verified\n"])

        popen.side_effect = run
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / "game.img"
            image.write_bytes(b"1581 image")
            d81 = DiskFormat("1581", "", "commodore.1581", ".d81", 80, 2, 10)

            result = write_disk(image, d81, image_suffix=".d81")

            self.assertTrue(image.exists())
        self.assertTrue(result.succeeded)
        self.assertEqual(seen, {"suffix": ".d81", "content": b"1581 image"})
        self.assertFalse(Path(popen.call_args.args[0][-1]).exists())

    def test_tight_definitions_cover_each_format_they_replace(self) -> None:
        definitions = TIGHT_DISKDEFS.read_text()

        for name in ("160", "320", "640"):
            self.assertIn(f"disk acorn.adfs.{name}.tight\n", definitions)
        self.assertEqual(definitions.count("    gap3 = 40\n"), 3)

    @patch("greaseweazle_gui.write_disk.format_capacity", return_value=163840)
    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_image_larger_than_the_format_is_refused(
        self, _which: object, popen: Mock, _capacity: object
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image = Path(temporary) / "disc.adf"
            image.write_bytes(bytes(327680))

            result = write_disk(image, ADFS_S)

        self.assertFalse(result.succeeded)
        self.assertIn("327,680 bytes", result.summary)
        self.assertIn("163,840 bytes", result.summary)
        popen.assert_not_called()

    @patch("greaseweazle_gui.write_disk.format_capacity", return_value=327680)
    def test_image_that_fits_is_not_refused(self, _capacity: object) -> None:
        self.assertIsNone(oversize_message(327680, ADFS_M))
        self.assertIsNone(oversize_message(163840, ADFS_M))

    @patch("greaseweazle_gui.write_disk.format_capacity", return_value=196608)
    def test_d64_error_bytes_are_not_counted_as_data(self, _capacity: object) -> None:
        d64 = DiskFormat("1541", "", "commodore.1541", ".d64", 40, 1, 21)

        self.assertIsNone(oversize_message(197376, d64))
        self.assertIsNotNone(oversize_message(349696, d64))

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_command_failure_with_a_zero_exit_is_a_failure(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(
            ["Writing c=0-79:h=0\n", "Command Failed: Disk is write protected\n"]
        )

        result = write_disk(Path("disc.adf"), ADFS_M)

        self.assertFalse(result.succeeded)
        self.assertIn("Greaseweazle reported: Disk is write protected", result.summary)

    @patch("greaseweazle_gui.write_disk.format_capacity", return_value=None)
    def test_unknown_capacity_does_not_block_a_write(self, _capacity: object) -> None:
        self.assertIsNone(oversize_message(10**9, ADFS_M))

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_verify_failure_names_the_track_retries_and_gw_message(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(VERIFY_FAILURE, return_code=1)

        result = write_disk(Path("disc.adf"), ADFS_M)

        self.assertFalse(result.succeeded)
        self.assertIn("Cylinder 8, head 0", result.summary)
        self.assertIn("after 3 retries", result.summary)
        self.assertIn(
            "Greaseweazle reported: Failed to verify Track 8.0", result.summary
        )
        self.assertIn("T8.0: Writing Track", result.diagnostic)

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_raw_flux_image_is_written_without_format_conversion(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(["T79.1: Writing Track\n"])

        result = write_disk(Path("protected.scp"), RAW_FLUX_FORMAT)

        self.assertTrue(result.succeeded)
        self.assertFalse(result.verified)
        self.assertIn("unavailable", result.summary)
        self.assertEqual(
            popen.call_args.args[0],
            ["/usr/bin/gw", "write", "protected.scp"],
        )

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_hfe_container_is_written_directly(
        self, _which: object, popen: Mock
    ) -> None:
        popen.return_value = fake_process(["T0.0: Written\n"])
        hfe = DiskFormat("HxC HFE v1", "", "", ".hfe", 80, 2, 0, True)

        result = write_disk(Path("disk.hfe"), hfe)

        self.assertTrue(result.succeeded)
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/gw", "write", "disk.hfe"])

    @patch("greaseweazle_gui.write_disk.subprocess.Popen")
    @patch("greaseweazle_gui.write_disk.shutil.which", return_value="/usr/bin/gw")
    def test_failed_verification_is_reported(self, _which: object, popen: Mock) -> None:
        popen.return_value = fake_process(
            ["T2.0: Verify Failure: Retry #3\n", "Verification failed\n"],
            return_code=1,
        )

        result = write_disk(Path("disk.st"), DISK_FORMATS[2])

        self.assertFalse(result.succeeded)
        self.assertIn("Verification failed", result.diagnostic)
        self.assertIn("cylinder 2, head 0", result.summary)


class WriteFailureTests(unittest.TestCase):
    def test_fatal_error_text_follows_the_marker_line(self) -> None:
        output = "".join(VERIFY_FAILURE)

        self.assertEqual(gw_error_message(output), "Failed to verify Track 8.0")

    def test_command_failure_is_reported(self) -> None:
        output = "Writing c=0-79:h=0\nCommand Failed: GetFluxStatus: No Index"

        self.assertEqual(gw_error_message(output), "GetFluxStatus: No Index")
        self.assertEqual(
            describe_write_failure(output, ()),
            "The disk could not be written.\n\n"
            "Greaseweazle reported: GetFluxStatus: No Index",
        )

    def test_failure_on_the_first_attempt_is_worded_without_retries(self) -> None:
        summary = describe_write_failure(
            "** FATAL ERROR:\nFailed to verify Track 0.1", ()
        )

        self.assertIn("Cylinder 0, head 1", summary)
        self.assertIn("on the first attempt", summary)


class WriteProgressTests(unittest.TestCase):
    def test_final_track_reaches_complete_and_reports_retry(self) -> None:
        update = parse_write_progress(
            "T79.1: Writing Track (Verify Failure: Retry #2)", DISK_FORMATS[0]
        )

        self.assertIsNotNone(update)
        assert update is not None
        self.assertEqual(update.fraction, 1.0)
        self.assertEqual(update.retry, "2")
        self.assertEqual(update.track_number, 160)


if __name__ == "__main__":
    unittest.main()
