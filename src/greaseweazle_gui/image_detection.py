"""Identify a disk image before writing it to physical media."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .disk_formats import RAW_FLUX_FORMAT, DiskFormat
from .format_catalog import supported_formats


@dataclass(frozen=True, slots=True)
class ImageFormatGuess:
    disk_format: DiskFormat | None
    method: str
    explanation: str


def _find_format(name: str) -> DiskFormat | None:
    return next((item for item in supported_formats() if item.gw_format == name), None)


def _hfe_format(header: bytes, image_size: int) -> DiskFormat | None:
    """Return container geometry for a valid HxC HFE v1 or v3 header."""
    signature = header[:8]
    if signature not in {b"HXCPICFE", b"HXCHFEV3"} or len(header) < 20:
        return None
    cylinders, heads = header[9], header[10]
    track_list_offset = int.from_bytes(header[18:20], "little") * 512
    if (
        not cylinders
        or heads not in {1, 2}
        or track_list_offset < 512
        or track_list_offset + cylinders * 4 > image_size
    ):
        return None
    version = "v3" if signature == b"HXCHFEV3" else "v1"
    return DiskFormat(
        f"HxC HFE {version}",
        "HxC floppy-emulator track image; write encoded tracks directly",
        "",
        ".hfe",
        cylinders,
        heads,
        0,
        direct_write=True,
    )


def _atari_geometry(header: bytes) -> tuple[int, int, int] | None:
    if len(header) < 64:
        return None
    little = lambda offset, size: int.from_bytes(
        header[offset : offset + size], "little"
    )
    if little(11, 2) != 512:
        return None
    sectors_per_cluster = header[13]
    total_sectors = little(19, 2) or little(32, 4)
    sectors_per_track = little(24, 2)
    heads = little(26, 2)
    if not (
        sectors_per_cluster
        and sectors_per_cluster & (sectors_per_cluster - 1) == 0
        and total_sectors
        and sectors_per_track
        and heads in (1, 2)
    ):
        return None
    track_sectors = sectors_per_track * heads
    if total_sectors % track_sectors:
        return None
    return total_sectors // track_sectors, heads, sectors_per_track


_ADFS_SECTOR = 256
_ADFS_FORMATS = {
    640: ("acorn.adfs.160", "S"),
    1280: ("acorn.adfs.320", "M"),
    2560: ("acorn.adfs.640", "L"),
}
_AMIGA_SIZES = {
    80 * 2 * 11 * 512: "amiga.amigados",
    80 * 2 * 22 * 512: "amiga.amigados_hd",
}
_DFS_TRACK = 10 * 256


def _adfs_format(header: bytes, image_size: int) -> tuple[str, str] | None:
    """Identify an old-map ADFS S, M or L image from its root directory.

    The root directory starts at sector 2 with a sequence byte followed by
    "Hugo". The free-space map holds the disc size in sectors at 0xFC. The
    image size decides the format, since that is what has to fit on the disc.
    """
    if header[0x201:0x205] != b"Hugo" or image_size % _ADFS_SECTOR:
        return None
    found = _ADFS_FORMATS.get(image_size // _ADFS_SECTOR)
    if found is None:
        return None
    name, letter = found
    declared = int.from_bytes(header[0xFC:0xFF], "little")
    explanation = (
        f"ADFS root directory and {image_size // 1024} KB image size (ADFS {letter})"
    )
    if declared != image_size // _ADFS_SECTOR:
        explanation += (
            f"; the free-space map declares {declared} sectors, so the image "
            "may be truncated or padded"
        )
    return name, explanation


def _dfs_sectors(catalogue: bytes) -> int | None:
    """Return the sector count from a plausible DFS catalogue, else ``None``."""
    if len(catalogue) < 512:
        return None
    if catalogue[0x105] % 8 or catalogue[0x105] > 31 * 8:
        return None
    if any(byte & 0x80 or 0 < byte < 0x20 for byte in catalogue[:8]):
        return None
    sectors = (catalogue[0x106] & 0x03) << 8 | catalogue[0x107]
    return sectors if sectors in (400, 800) else None


def _dfs_format(
    header: bytes, image_size: int, extension: str
) -> tuple[str, str] | None:
    """Identify a DFS image from the catalogue in sectors 0 and 1.

    DFS has no signature, so the catalogue must be well formed and declare a
    40 or 80 track disc. A .dsd image interleaves the two sides by track, which
    puts the second catalogue one track into the file.
    """
    sectors = _dfs_sectors(header[:512])
    if sectors is None:
        return None
    tracks = sectors // 10
    second_side = _dfs_sectors(header[_DFS_TRACK : _DFS_TRACK + 512])
    if extension == ".dsd":
        double_sided = True
    elif extension == ".ssd":
        double_sided = False
    else:
        double_sided = second_side == sectors and image_size > sectors * 256
    if image_size > sectors * 256 * (2 if double_sided else 1):
        return None
    name = (
        "acorn.dfs." + ("ds" if double_sided else "ss") + ("80" if tracks == 80 else "")
    )
    sides = "double-sided" if double_sided else "single-sided"
    return name, f"DFS catalogue: {tracks} tracks, {sides}"


_EXTENSION_DEFAULTS = {
    ".ssd": "acorn.dfs.ss",
    ".dsd": "acorn.dfs.ds",
    ".ads": "acorn.adfs.160",
    ".adm": "acorn.adfs.320",
    ".adl": "acorn.adfs.640",
    ".do": "apple2.appledos.140",
    ".po": "apple2.prodos.140",
    ".d64": "commodore.1541",
    ".d71": "commodore.1571",
    ".d81": "commodore.1581",
    ".d1m": "commodore.cmd.fd2000.dd",
    ".d2m": "commodore.cmd.fd2000.hd",
    ".d4m": "commodore.cmd.fd4000.ed",
    ".sf7": "sega.sf7000",
}


def detect_image_format(path: Path) -> ImageFormatGuess:
    """Inspect image content, falling back to its filename extension."""
    try:
        size = path.stat().st_size
        with path.open("rb") as image:
            header = image.read(4096)
    except OSError as error:
        return ImageFormatGuess(
            None, "error", f"The image could not be opened: {error}"
        )

    extension = path.suffix.lower()

    if header[:3] == b"DOS":
        name = _AMIGA_SIZES.get(size)
        if name and (disk_format := _find_format(name)) is not None:
            return ImageFormatGuess(
                disk_format,
                "content",
                f"AmigaDOS signature and {size // 1024} KB image size",
            )

    if (adfs := _adfs_format(header, size)) and (disk_format := _find_format(adfs[0])):
        return ImageFormatGuess(disk_format, "content", adfs[1])

    geometry = _atari_geometry(header)
    if geometry is not None:
        cylinders, heads, sectors = geometry
        disk_format = next(
            (
                item
                for item in supported_formats()
                if item.gw_format.startswith("atarist.")
                and (item.cylinders, item.heads, item.sectors_per_track)
                == (cylinders, heads, sectors)
            ),
            None,
        )
        if disk_format is not None:
            return ImageFormatGuess(
                disk_format,
                "content",
                f"FAT boot sector: {cylinders} cylinders, {heads} heads, {sectors} sectors/track",
            )

    if hfe_format := _hfe_format(header, size):
        return ImageFormatGuess(
            hfe_format,
            "content",
            f"{hfe_format.label} header: {hfe_format.cylinders} cylinders, "
            f"{hfe_format.heads} {'head' if hfe_format.heads == 1 else 'heads'}; "
            "encoded tracks will be written directly",
        )

    if header[:3] == b"SCP":
        # SCP has 168 track offsets at 0x10. Their indices are physical track
        # numbers (cylinder * 2 + head), so the table tells us the actual range
        # to show while writing without interpreting the flux itself.
        cylinders, heads = RAW_FLUX_FORMAT.cylinders, RAW_FLUX_FORMAT.heads
        if len(header) >= 0x2B0:
            offsets = struct.unpack_from("<168I", header, 0x10)
            populated = [index for index, offset in enumerate(offsets) if offset]
            if populated:
                cylinders = max(populated) // 2 + 1
                heads = 2 if any(index % 2 for index in populated) else 1
        disk_format = DiskFormat(
            RAW_FLUX_FORMAT.label,
            RAW_FLUX_FORMAT.description,
            "",
            ".scp",
            cylinders,
            heads,
            0,
        )
        return ImageFormatGuess(
            disk_format,
            "content",
            f"SCP raw-flux track table: {cylinders} cylinders, {heads} "
            f"{'head' if heads == 1 else 'heads'}; no conversion will be applied",
        )

    if header[:4] in {b"A2R2", b"A2R3"}:
        return ImageFormatGuess(
            RAW_FLUX_FORMAT,
            "content",
            "AppleSauce A2R raw-flux image; no conversion will be applied",
        )

    if (dfs := _dfs_format(header, size, extension)) and (
        disk_format := _find_format(dfs[0])
    ):
        return ImageFormatGuess(disk_format, "content", dfs[1])

    if extension == ".adf":
        # .adf is used for both Amiga and Acorn ADFS images, so the extension
        # alone says nothing. Without a signature only the size can decide.
        name = _AMIGA_SIZES.get(size) or {
            80 * 2 * 5 * 1024: "acorn.adfs.800",
            80 * 2 * 10 * 1024: "acorn.adfs.1600",
        }.get(size)
        if name and (disk_format := _find_format(name)):
            return ImageFormatGuess(
                disk_format,
                "extension",
                f"Guessed from .adf extension and {size // 1024} KB image size",
            )
        return ImageFormatGuess(
            None,
            "unknown",
            f"A {size // 1024} KB .adf image is neither a standard Amiga disk "
            "nor a recognised Acorn ADFS disc.",
        )
    if extension == ".st":
        size_formats = {
            80 * 1 * 9 * 512: "atarist.360",
            80 * 1 * 10 * 512: "atarist.400",
            80 * 1 * 11 * 512: "atarist.440",
            80 * 2 * 9 * 512: "atarist.720",
            80 * 2 * 10 * 512: "atarist.800",
            80 * 2 * 11 * 512: "atarist.880",
        }
        if (name := size_formats.get(size)) and (disk_format := _find_format(name)):
            return ImageFormatGuess(
                disk_format,
                "extension",
                f"Guessed from .st extension and {size // 1024} KB image size",
            )
    if extension in {".scp", ".a2r"}:
        return ImageFormatGuess(
            RAW_FLUX_FORMAT,
            "extension",
            f"Guessed raw flux from the {extension} filename extension",
        )
    if extension == ".hfe":
        return ImageFormatGuess(
            None,
            "unknown",
            "The .hfe filename does not contain a valid HxC HFE v1 or v3 header.",
        )
    if (name := _EXTENSION_DEFAULTS.get(extension)) and (
        disk_format := _find_format(name)
    ):
        return ImageFormatGuess(
            disk_format,
            "extension",
            f"Guessed from the {extension} filename extension",
        )
    return ImageFormatGuess(
        None,
        "unknown",
        "The image contents and filename extension did not identify a format.",
    )
