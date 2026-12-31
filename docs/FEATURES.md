# Features

This document describes the functionality in version 0.5.0.

## Complete workflows

- Startup detection of the Greaseweazle host tools and connected hardware
- Local device detection remains available when the optional online firmware
  release check is unavailable or rate limited
- Offline image work when physical hardware is unavailable
- Drive A or B selection and reconnection monitoring
- Read and Browse with format choice or automatic detection of every format Greaseweazle supports (signature-checked formats first)
- Extract Disk to Image with native sector, HxC HFE, or preservation-grade SCP
  containers
- Live track, cylinder, head, sector, retry, and verification progress
- Safe cancellation and subprocess cleanup
- Write Image to Disk with content inspection and explicit format confirmation
- Write options for verify retries, pre-erase and shorter Acorn ADFS sector gaps
- Images identified by content under any extension; oversized images refused
- Blank media creation for creatable Greaseweazle formats
- Ready-to-use Atari FAT12 and AmigaDOS OFS blank filesystems
- Dual-pane browser, read-only by default with a read/write switch that edits
  FAT12, AmigaDOS, DFS, ADFS, Commodore 1541, Color Disk BASIC, and OS-9
  images, writes the edited image to disk, or writes each change live; multiple selection, drag and drop, clipboard,
  conflict handling, local file operations, and GNOME Files integration
- Image inspection, conversion, comparison, SHA-256, and local cataloguing
- Zipped disk images accepted by Open, Inspect, Compare, and Write, with a
  choice of image when the zip holds several, and catalogued by the Image
  Library
- HxC HFE v1/v3 inspection, automatic filesystem browsing, direct writing,
  capture, conversion, and blank-image output using the bundled Greaseweazle
  codecs
- Track health maps and selective retry for fixed-sector ADF and ST images
- RPM, USB bandwidth, and confirmed cleaning-disk operations
- Session diagnostics and optional JSON capture reports
- Illustrated in-app user and technical guide
- Native Ubuntu 26.04, Ubuntu 24.04 and Linux Mint 22 amd64 release packages, plus a universal
  Python wheel for developers
- Check for Application Updates in the About window, which compares the running
  version with the latest GitHub release, downloads the package built for the
  installed system, verifies it against the release's `SHA256SUMS`, installs it
  with apt, and offers a restart. No update is installed while a disk operation
  is running.

## Filesystem coverage in progress

Browseable filesystems are AmigaDOS OFS/FFS, FAT12 in ST/IMG/IMA images, Acorn
DFS and ADFS S/M/L, Commodore 1541 DOS, Tandy Color Disk BASIC, and OS-9 RBF.
HFE, SCP, and A2R containers are automatically decoded to a temporary compatible
sector image when they contain one of these filesystems. Greaseweazle can read many more
low-level formats than this list. Unsupported filesystems remain extractable as
images and are never shown as empty directories.

See [Format and filesystem support](FORMAT_SUPPORT.md) for details.

## Planned work

- Additional bounded filesystem readers, with corrupt-image fixtures
- Transactional image editing with undo and explicit Save Image
- Optional catalogue notes and thumbnails
- Explicit selection when multiple Greaseweazle USB devices are attached
- Native packages for additional Linux distribution families
