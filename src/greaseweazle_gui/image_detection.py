"""Identify a disk image before writing it to physical media.

The contents decide wherever they can. Several formats share an extension
(.adf is Amiga and Acorn, .dsk and .img are almost anything) and files are
often misnamed, so the extension is used only when the contents say nothing.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .disk_formats import RAW_FLUX_FORMAT, DiskFormat
from .format_catalog import supported_formats


@dataclass(frozen=True, slots=True)
class ImageFormatGuess:
    """A suggested format and how it was reached.

    ``method`` is "content" for a signature or filesystem structure, "size"
    when only the image size matched, "extension" for a filename guess, and
    "unknown" or "error" when there is no suggestion.
    """

    disk_format: DiskFormat | None
    method: str
    explanation: str


# Suffixes gw 1.23 accepts. gw picks the image reader, and with it the order
# of sides and sectors in the file, from the suffix alone.
GW_SUFFIXES = frozenset(
    [
        ".a2r",
        ".adf",
        ".ads",
        ".adm",
        ".adl",
        ".ctr",
        ".d1m",
        ".d2m",
        ".d4m",
        ".d64",
        ".d71",
        ".d81",
        ".d88",
        ".dcp",
        ".dim",
        ".dmk",
        ".do",
        ".dsd",
        ".dsk",
        ".edsk",
        ".fd",
        ".fdi",
        ".hdm",
        ".hfe",
        ".ima",
        ".img",
        ".imd",
        ".ipf",
        ".mgt",
        ".msa",
        ".nfd",
        ".nsi",
        ".po",
        ".raw",
        ".sf7",
        ".scp",
        ".ssd",
        ".st",
        ".td0",
        ".xdf",
    ]
)


def presentation_suffix(
    image_path: Path, disk_format: DiskFormat, guess: ImageFormatGuess
) -> str | None:
    """Return the suffix gw must see to read the image correctly, if not its own.

    A misnamed image would be read with the wrong reader: a .d81 named .img
    has its sides swapped, a .dsd named .ssd is taken as one side after the
    other. When the contents identified the image, gw is given the suffix that
    goes with them. A file gw would reject outright gets the suffix of the
    chosen format.
    """
    actual = image_path.suffix.lower()
    wanted = disk_format.suffix.lower()
    if not wanted or actual == wanted:
        return None
    identified = (
        guess.method in {"content", "size"} and guess.disk_format == disk_format
    )
    if identified or actual not in GW_SUFFIXES:
        return wanted
    return None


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
    interleaved = second_side == sectors and image_size > sectors * 256
    if extension == ".dsd":
        double_sided = True
    elif extension == ".ssd":
        # Too big for one side and a second catalogue a track in: it is a
        # double-sided image under the wrong name.
        double_sided = interleaved and image_size > 800 * 256
    else:
        double_sided = interleaved
    sides = 2 if double_sided else 1
    explanation = f"DFS catalogue: {tracks} tracks, "
    if image_size > sectors * 256 * sides:
        if image_size > 800 * 256 * sides:
            return None
        tracks = 80
        explanation = (
            f"DFS catalogue declares {sectors // 10} tracks but the image holds 80: "
        )
    name = "acorn.dfs." + ("ds" if double_sided else "ss")
    name += "80" if tracks == 80 else ""
    return name, explanation + ("double-sided" if double_sided else "single-sided")


_CONTAINERS = (
    # signature, suffix, label
    (b"IMD ", ".imd", "ImageDisk IMD"),
    (b"EXTENDED CPC DSK", ".dsk", "Extended CPC DSK"),
    (b"MV - CPC", ".dsk", "CPC DSK"),
    (b"CAPS", ".ipf", "IPF"),
)


def _container_format(data: bytes, extension: str) -> DiskFormat | None:
    """Recognise a track container that carries its own layout."""
    found = next(
        (
            (suffix, label)
            for signature, suffix, label in _CONTAINERS
            if data.startswith(signature)
        ),
        None,
    )
    if found is None and data[:2] in {b"TD", b"td"} and data[2:3] == b"\0":
        found = (".td0", "Teledisk TD0")
    if found is None and data[:2] == b"\x0e\x0f" and len(data) >= 10:
        sectors, sides = struct.unpack_from(">HH", data, 2)
        if 8 <= sectors <= 22 and sides in (0, 1):
            found = (".msa", "Atari MSA")
    if found is None:
        return None
    suffix, label = found
    # .edsk and .ctr name the same containers as .dsk and .ipf.
    if (suffix, extension) in {(".dsk", ".edsk"), (".ipf", ".ctr")}:
        suffix = extension
    return DiskFormat(
        f"{label} container",
        "Track image that describes its own layout; written as it stands",
        "",
        suffix,
        RAW_FLUX_FORMAT.cylinders,
        RAW_FLUX_FORMAT.heads,
        0,
        direct_write=True,
    )


def _fat_format(
    data: bytes, size: int, extension: str
) -> tuple[DiskFormat, str] | None:
    """Match a FAT boot sector's geometry to an Atari ST, PC or MSX format.

    The families share most layouts, so the choice comes from the extension,
    then from the jump the boot sector starts with.
    """
    geometry = _atari_geometry(data[:512])
    if geometry is None or not 35 <= geometry[0] <= 86:
        return None
    if extension == ".st":
        families = ("atarist.", "ibm.")
    elif data[:2] == b"\xeb\xfe":
        # MSX-DOS boot sectors start with a jump to themselves.
        families = ("msx.", "ibm.", "atarist.")
    elif data[0] in (0xEB, 0xE9) or extension == ".ima":
        families = ("ibm.", "atarist.")
    else:
        families = ("atarist.", "ibm.")
    for family in families:
        for item in supported_formats():
            if (
                item.gw_format.startswith(family)
                and (item.cylinders, item.heads, item.sectors_per_track) == geometry
            ):
                cylinders, heads, sectors = geometry
                explanation = (
                    f"FAT boot sector: {cylinders} cylinders, {heads} heads, "
                    f"{sectors} sectors/track"
                )
                expected = cylinders * heads * sectors * 512
                if len(data) >= 512 and size != expected:
                    explanation += (
                        f"; that is {expected:,} bytes but the image is "
                        f"{size:,}, so it may be truncated or padded"
                    )
                return item, explanation
    return None


_D64_SIZES = {174848: 35, 175531: 35, 196608: 40, 197376: 40}
_D71_SIZES = {349696, 351062}
_CBM_BAM = 0x16500  # track 18, sector 0
_D81_HEADER = 0x61800  # track 40, sector 0


def _commodore_format(data: bytes, size: int) -> tuple[str, str, str] | None:
    """Identify 1541, 1571, 1581 and CMD FD images by size and directory header."""
    bam = data[_CBM_BAM : _CBM_BAM + 3]
    signed = bam[:2] == b"\x12\x01" and bam[2:3] in {b"A", b"\0"}
    method = "content" if signed else "size"
    proof = "BAM on track 18" if signed else "image size only"
    if size in _D64_SIZES:
        return (
            "commodore.1541",
            method,
            f"Commodore 1541, {_D64_SIZES[size]} tracks ({proof})",
        )
    if size in _D71_SIZES:
        return "commodore.1571", method, f"Commodore 1571 ({proof})"
    if size == 819200 and data[_D81_HEADER : _D81_HEADER + 3] == b"\x28\x03D":
        return "commodore.1581", "content", "Commodore 1581 header on track 40"
    cmd = {
        829440: "commodore.cmd.fd2000.dd",
        1658880: "commodore.cmd.fd2000.hd",
        3317760: "commodore.cmd.fd4000.ed",
    }.get(size)
    if cmd is not None:
        return cmd, "size", f"CMD FD image size of {size // 1024} KB"
    return None


_APPLE_SIZE = 35 * 16 * 256
_APPLE_VTOC = 0x11000  # track 17, sector 0: the same place in either order


def _prodos_header(data: bytes, offset: int) -> bool:
    block = data[offset : offset + 0x25]
    return (
        len(block) == 0x25
        and block[:2] == b"\0\0"
        and block[4] >> 4 == 0xF
        and block[0x23] == 0x27
        and block[0x24] == 0x0D
    )


def _apple2_format(data: bytes, size: int) -> tuple[str, str] | None:
    """Tell DOS-order from ProDOS-order 140K images, whichever filesystem is on them.

    gw's two formats differ only in the order of sectors in the file, so the
    question is where a known sector landed, not which system wrote the disk.
    """
    if size != _APPLE_SIZE or len(data) < size:
        return None
    vtoc = data[_APPLE_VTOC : _APPLE_VTOC + 256]
    if vtoc[1] == 0x11 and vtoc[0x27] == 0x7A and vtoc[0x35] == 16:
        # The catalogue runs from sector 15 down. Sector 14 holds the link to
        # sector 13, and sits at a different offset in each order.
        link = b"\x11\x0d"
        if data[_APPLE_VTOC + 0xE01 : _APPLE_VTOC + 0xE03] == link:
            return "apple2.appledos.140", "DOS 3.3 catalogue in DOS sector order"
        if data[_APPLE_VTOC + 0x101 : _APPLE_VTOC + 0x103] == link:
            return "apple2.prodos.140", "DOS 3.3 catalogue in ProDOS sector order"
    if _prodos_header(data, 0x400):
        return "apple2.prodos.140", "ProDOS volume directory in ProDOS sector order"
    if _prodos_header(data, 0xB00):
        return "apple2.appledos.140", "ProDOS volume directory in DOS sector order"
    return None


def _adfs_large_format(data: bytes, size: int) -> tuple[str, str] | None:
    """Identify ADFS D and E images by the root directory after the map."""
    if size != 80 * 2 * 5 * 1024:
        return None
    for offset in (0x401, 0x801):
        if data[offset : offset + 4] in {b"Hugo", b"Nick"}:
            return "acorn.adfs.800", "ADFS root directory and 800 KB image size"
    return None


_SIZE_ONLY = {
    80 * 2 * 11 * 512: "amiga.amigados",
    80 * 2 * 22 * 512: "amiga.amigados_hd",
}

_EXTENSION_SIZES = {
    ".adf": {
        80 * 2 * 5 * 1024: "acorn.adfs.800",
        80 * 2 * 10 * 1024: "acorn.adfs.1600",
    },
    ".st": {
        80 * 1 * 9 * 512: "atarist.360",
        80 * 1 * 10 * 512: "atarist.400",
        80 * 1 * 11 * 512: "atarist.440",
        80 * 2 * 9 * 512: "atarist.720",
        80 * 2 * 10 * 512: "atarist.800",
        80 * 2 * 11 * 512: "atarist.880",
    },
    ".img": {
        40 * 1 * 8 * 512: "ibm.160",
        40 * 1 * 9 * 512: "ibm.180",
        40 * 2 * 8 * 512: "ibm.320",
        40 * 2 * 9 * 512: "ibm.360",
        80 * 2 * 9 * 512: "ibm.720",
        80 * 2 * 15 * 512: "ibm.1200",
        80 * 2 * 18 * 512: "ibm.1440",
        80 * 2 * 36 * 512: "ibm.2880",
    },
}
_EXTENSION_SIZES[".ima"] = _EXTENSION_SIZES[".img"]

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

# The largest image each extension can name. Commodore images may carry one
# error byte per sector after the data.
_EXTENSION_LIMITS = {
    ".ssd": 80 * 10 * 256,
    ".dsd": 80 * 2 * 10 * 256,
    ".ads": 163840,
    ".adm": 327680,
    ".adl": 655360,
    ".do": 143360,
    ".po": 143360,
    ".d64": 197376,
    ".d71": 351062,
    ".d81": 822400,
}

# Enough to reach every structure checked below on any sector image; flux and
# track containers are identified from their first bytes.
_READ_LIMIT = 4 * 1024 * 1024


def _raw_flux_guess(data: bytes, extension: str) -> ImageFormatGuess | None:
    if data[:3] == b"SCP":
        # SCP has 168 track offsets at 0x10. Their indices are physical track
        # numbers (cylinder * 2 + head), so the table tells us the actual range
        # to show while writing without interpreting the flux itself.
        cylinders, heads = RAW_FLUX_FORMAT.cylinders, RAW_FLUX_FORMAT.heads
        if len(data) >= 0x2B0:
            offsets = struct.unpack_from("<168I", data, 0x10)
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
            True,
            True,
        )
        return ImageFormatGuess(
            disk_format,
            "content",
            f"SCP raw-flux track table: {cylinders} cylinders, {heads} "
            f"{'head' if heads == 1 else 'heads'}; no conversion will be applied",
        )
    # gw reads only version 3 of the format.
    if data[:8] == b"A2R3\xff\n\r\n":
        return ImageFormatGuess(
            DiskFormat(
                RAW_FLUX_FORMAT.label,
                RAW_FLUX_FORMAT.description,
                "",
                ".a2r",
                RAW_FLUX_FORMAT.cylinders,
                RAW_FLUX_FORMAT.heads,
                0,
                True,
                True,
            ),
            "content",
            "AppleSauce A2R raw-flux image; no conversion will be applied",
        )
    return None


def _content_guess(data: bytes, size: int, extension: str) -> ImageFormatGuess | None:
    """Identify an image from what is in it."""

    def named(name: str, method: str, explanation: str) -> ImageFormatGuess | None:
        disk_format = _find_format(name)
        if disk_format is None:
            return None
        return ImageFormatGuess(disk_format, method, explanation)

    if raw := _raw_flux_guess(data, extension):
        return raw
    if hfe_format := _hfe_format(data[:512], size):
        return ImageFormatGuess(
            hfe_format,
            "content",
            f"{hfe_format.label} header: {hfe_format.cylinders} cylinders, "
            f"{hfe_format.heads} {'head' if hfe_format.heads == 1 else 'heads'}; "
            "encoded tracks will be written directly",
        )
    if container := _container_format(data, extension):
        return ImageFormatGuess(
            container,
            "content",
            f"{container.label} signature; tracks will be written as stored",
        )
    if (
        data[:3] == b"DOS"
        and size in _SIZE_ONLY
        and (
            guess := named(
                _SIZE_ONLY[size],
                "content",
                f"AmigaDOS signature and {size // 1024} KB image size",
            )
        )
    ):
        return guess
    if (adfs := _adfs_format(data, size) or _adfs_large_format(data, size)) and (
        guess := named(adfs[0], "content", adfs[1])
    ):
        return guess
    if (
        (commodore := _commodore_format(data, size))
        and commodore[1] == "content"
        and (guess := named(*commodore))
    ):
        return guess
    if (apple := _apple2_format(data, size)) and (
        guess := named(apple[0], "content", apple[1])
    ):
        return guess
    if fat := _fat_format(data, size, extension):
        return ImageFormatGuess(fat[0], "content", fat[1])
    if (dfs := _dfs_format(data, size, extension)) and (
        guess := named(dfs[0], "content", dfs[1])
    ):
        return guess
    return None


def _size_guess(data: bytes, size: int, extension: str) -> ImageFormatGuess | None:
    """Fall back on a size that only one format uses.

    An extension that names another format with the same size wins, since a
    size alone is weaker than a size and a name that agree.
    """
    if extension in _EXTENSION_DEFAULTS or size in _EXTENSION_SIZES.get(extension, {}):
        return None
    commodore = _commodore_format(data, size)
    name, explanation = (
        (commodore[0], commodore[2])
        if commodore is not None
        else (_SIZE_ONLY.get(size), f"Amiga image size of {size // 1024} KB")
    )
    if name and (disk_format := _find_format(name)):
        return ImageFormatGuess(
            disk_format, "size", f"{explanation}; no signature was found"
        )
    return None


def _extension_guess(size: int, extension: str) -> ImageFormatGuess:
    if (name := _EXTENSION_SIZES.get(extension, {}).get(size)) and (
        disk_format := _find_format(name)
    ):
        return ImageFormatGuess(
            disk_format,
            "extension",
            f"Guessed from {extension} extension and {size // 1024} KB image size",
        )
    if extension == ".adf":
        return ImageFormatGuess(
            None,
            "unknown",
            f"A {size // 1024} KB .adf image is neither a standard Amiga disk "
            "nor a recognised Acorn ADFS disc.",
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
    if extension in _EXTENSION_LIMITS and size > _EXTENSION_LIMITS[extension]:
        return ImageFormatGuess(
            None,
            "unknown",
            f"The image is {size:,} bytes, which is too large for the "
            f"{extension} extension, and its contents were not recognised.",
        )
    name = _EXTENSION_DEFAULTS.get(extension)
    if extension in {".ssd", ".dsd"} and size > _EXTENSION_LIMITS[extension] // 2:
        name = f"{name}80"
    if name and (disk_format := _find_format(name)):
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


def detect_image_format(path: Path) -> ImageFormatGuess:
    """Inspect image content, falling back to its size and then its extension."""
    try:
        size = path.stat().st_size
        with path.open("rb") as image:
            data = image.read(_READ_LIMIT if size <= _READ_LIMIT else 4096)
    except OSError as error:
        return ImageFormatGuess(
            None, "error", f"The image could not be opened: {error}"
        )
    if size == 0:
        return ImageFormatGuess(None, "unknown", "The image file is empty.")
    extension = path.suffix.lower()
    guess = (
        _content_guess(data, size, extension)
        or _size_guess(data, size, extension)
        or _extension_guess(size, extension)
    )
    if (
        guess.disk_format is not None
        and guess.method == "content"
        and extension in GW_SUFFIXES
        and extension != guess.disk_format.suffix.lower()
        and extension in _EXTENSION_DEFAULTS
    ):
        guess = ImageFormatGuess(
            guess.disk_format,
            guess.method,
            f"{guess.explanation}. The {extension} extension suggests a "
            "different format; the contents were used.",
        )
    return guess
