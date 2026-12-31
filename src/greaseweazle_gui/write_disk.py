"""Write a disk image with live Greaseweazle progress."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .disk_formats import DiskFormat
from .operation import OperationController
from .subprocess_runner import run_streaming_process
from .track_diff import _gw_python

# gw's own default of 3 is too few for a marginal drive: a write that fails
# verification on one track in a hundred still loses the whole disk.
DEFAULT_RETRIES = 8

TIGHT_DISKDEFS = Path(__file__).parent / "diskdefs" / "acorn_tight.cfg"

# Stock formats that have a definition with shorter sector gaps in
# TIGHT_DISKDEFS. The geometry and image layout are identical.
TIGHT_FORMATS = {
    "acorn.adfs.160": "acorn.adfs.160.tight",
    "acorn.adfs.320": "acorn.adfs.320.tight",
    "acorn.adfs.640": "acorn.adfs.640.tight",
}


@dataclass(frozen=True, slots=True)
class WriteOptions:
    retries: int = DEFAULT_RETRIES
    pre_erase: bool = False
    tight_gaps: bool = False


def default_write_options(disk_format: DiskFormat) -> WriteOptions:
    """Return the options that give the most reliable write for a format."""
    tight = disk_format.gw_format in TIGHT_FORMATS
    return WriteOptions(pre_erase=tight, tight_gaps=tight)


_CAPACITY_SCRIPT = """
import json, sys
from greaseweazle.codec.codec import get_diskdef
from greaseweazle.image.img import IMG
disk = get_diskdef(sys.argv[1])
image = IMG("x", disk)
total = 0
for cyl, head in image.track_list():
    track = disk.mk_track(cyl, head)
    if track is not None:
        total += track.set_img_track(bytes(65536))
print(json.dumps(total))
"""


@lru_cache(maxsize=64)
def format_capacity(gw_format: str) -> int | None:
    """Return the sector-image size in bytes of a format, if gw can say."""
    if not gw_format:
        return None
    try:
        completed = subprocess.run(
            [_gw_python(), "-c", _CAPACITY_SCRIPT, gw_format],
            capture_output=True,
            check=False,
            text=True,
            timeout=15,
        )
        capacity = json.loads(completed.stdout) if completed.returncode == 0 else 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return capacity if isinstance(capacity, int) and capacity > 0 else None


def oversize_message(image_size: int, disk_format: DiskFormat) -> str | None:
    """Explain why an image cannot be written whole, or return ``None``.

    gw writes as many tracks as the format has and ignores the rest of the
    image without comment, which leaves a disk that looks written but is not.
    """
    if not disk_format.gw_format or disk_format.direct_write:
        return None
    capacity = format_capacity(disk_format.gw_format)
    if capacity is None:
        return None
    allowed = capacity
    if disk_format.gw_format.startswith("commodore.15"):
        # A D64 or D71 may end with one error byte per sector, which gw skips.
        allowed += capacity // 256
    if image_size <= allowed:
        return None
    return (
        f"The image is {image_size:,} bytes but {disk_format.label} holds only "
        f"{capacity:,} bytes. Writing it would leave out the last "
        f"{image_size - capacity:,} bytes. Choose a larger format."
    )


@dataclass(frozen=True, slots=True)
class WriteResult:
    succeeded: bool
    summary: str
    diagnostic: str = ""
    verified: bool = False
    progress: tuple[WriteProgress, ...] = ()


@dataclass(frozen=True, slots=True)
class WriteProgress:
    fraction: float
    cylinder: int
    head: int
    track_number: int
    track_count: int
    retry: str | None
    message: str


_TRACK = re.compile(r"^T(\d+)\.(\d+)(?:\s+->.*?)?:\s*(.*)$")
_RETRY = re.compile(r"Retry #(\d+)")
_FAILED_TRACK = re.compile(r"Failed to verify Track (\d+)\.(\d+)")
_COMMAND_FAILED = re.compile(r"^Command Failed:\s*(.+)$", re.MULTILINE)


def gw_error_message(output: str) -> str:
    """Return the error gw reported, without the progress lines before it."""
    lines = output.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("** FATAL ERROR:"):
            inline = line.removeprefix("** FATAL ERROR:").strip()
            rest = [item.strip() for item in lines[index + 1 :] if item.strip()]
            return " ".join(([inline] if inline else []) + rest)
    if failed := _COMMAND_FAILED.search(output):
        return failed.group(1).strip()
    return ""


def describe_write_failure(output: str, progress: tuple[WriteProgress, ...]) -> str:
    """Say which track failed, after how many retries, and what gw reported."""
    message = gw_error_message(output)
    failed = _FAILED_TRACK.search(message)
    if failed is not None:
        cylinder, head = int(failed.group(1)), int(failed.group(2))
        retries = max(
            (
                int(update.retry)
                for update in progress
                if update.retry and (update.cylinder, update.head) == (cylinder, head)
            ),
            default=0,
        )
        attempts = (
            f"after {retries} {'retry' if retries == 1 else 'retries'}"
            if retries
            else "on the first attempt"
        )
        summary = (
            f"Cylinder {cylinder}, head {head} did not read back as written "
            f"{attempts}. Tracks before it were written and verified."
        )
    elif progress:
        last = progress[-1]
        summary = f"Writing stopped at cylinder {last.cylinder}, head {last.head}."
    else:
        summary = "The disk could not be written."
    if message:
        summary += f"\n\nGreaseweazle reported: {message}"
    return summary


def parse_write_progress(line: str, disk_format: DiskFormat) -> WriteProgress | None:
    match = _TRACK.match(line.strip())
    if match is None:
        return None
    cylinder, head = int(match.group(1)), int(match.group(2))
    if cylinder >= disk_format.cylinders or head >= disk_format.heads:
        return None
    message = match.group(3)
    index = cylinder * disk_format.heads + head
    retry = _RETRY.search(message)
    return WriteProgress(
        min((index + 1) / disk_format.track_count, 1.0),
        cylinder,
        head,
        index + 1,
        disk_format.track_count,
        retry.group(1) if retry else None,
        message,
    )


def write_disk(
    image_path: Path,
    disk_format: DiskFormat,
    timeout: float = 900,
    progress: Callable[[WriteProgress], None] | None = None,
    controller: OperationController | None = None,
    drive: str | None = None,
    tracks: str | None = None,
    options: WriteOptions | None = None,
    image_suffix: str | None = None,
) -> WriteResult:
    """Write an image with gw.

    gw chooses how to read an image from its suffix. ``image_suffix`` names
    the suffix that matches the contents when the file's own does not; gw is
    then given a link with that suffix, and the file itself is left alone.
    """
    if image_suffix is not None:
        with tempfile.TemporaryDirectory(prefix="greaseweazle-write-") as folder:
            link = Path(folder) / f"image{image_suffix}"
            try:
                link.symlink_to(image_path.resolve())
            except OSError as error:
                return WriteResult(
                    False, f"The image could not be prepared for writing: {error}"
                )
            return write_disk(
                link, disk_format, timeout, progress, controller, drive, tracks, options
            )
    executable = shutil.which("gw")
    if executable is None:
        return WriteResult(False, "The Greaseweazle host tool (‘gw’) is unavailable.")
    if options is None:
        options = default_write_options(disk_format)
    try:
        refusal = oversize_message(image_path.stat().st_size, disk_format)
    except OSError:
        # gw reports an unreadable image itself.
        refusal = None
    if refusal:
        return WriteResult(False, refusal)
    command = [executable, "write"]
    if drive is not None:
        command.extend(("--drive", drive))
    if tracks:
        command.extend(("--tracks", tracks))
    if disk_format.gw_format and not disk_format.direct_write:
        gw_format = disk_format.gw_format
        if options.tight_gaps and gw_format in TIGHT_FORMATS:
            command.extend(("--diskdefs", str(TIGHT_DISKDEFS)))
            gw_format = TIGHT_FORMATS[gw_format]
        command.extend(("--format", gw_format))
        command.extend(("--retries", str(options.retries)))
    if options.pre_erase:
        command.append("--pre-erase")
    command.append(str(image_path))
    progress_updates: list[WriteProgress] = []

    def process_line(line: str) -> None:
        update = parse_write_progress(line, disk_format)
        if update is not None:
            progress_updates.append(update)
            if progress is not None:
                progress(update)

    try:
        process_result = run_streaming_process(
            command,
            timeout=timeout,
            on_line=process_line,
            controller=controller,
            process_factory=subprocess.Popen,
        )
    except OSError as error:
        return WriteResult(False, f"Greaseweazle could not be started: {error}")
    output = process_result.output
    if process_result.cancelled:
        return WriteResult(
            False,
            "Writing was cancelled safely.",
            output,
            progress=tuple(progress_updates),
        )
    if process_result.timed_out:
        return WriteResult(
            False,
            "Writing the disk timed out.",
            output,
            progress=tuple(progress_updates),
        )
    # gw catches a device error such as a write-protected disk, prints
    # "Command Failed" and still exits with 0.
    if process_result.return_code != 0 or _COMMAND_FAILED.search(output):
        return WriteResult(
            False,
            describe_write_failure(output, tuple(progress_updates)),
            output,
            progress=tuple(progress_updates),
        )
    verified = "All tracks verified" in output
    summary = (
        "The disk was written and verified."
        if verified
        else "The disk was written. Greaseweazle reported that track verification was unavailable."
    )
    return WriteResult(True, summary, output, verified, tuple(progress_updates))
