"""User-focused technical content for the in-application guide."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HelpSection:
    heading: str
    paragraphs: tuple[str, ...]
    steps: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HelpTopic:
    slug: str
    title: str
    summary: str
    screenshot: str
    screenshot_alt: str
    sections: tuple[HelpSection, ...]


HELP_TOPICS = (
    HelpTopic(
        "overview",
        "Getting Started",
        "Understand the workspace, menus, device state, and preservation rules.",
        "main-workspace.png",
        "Main Greaseweazle-GUI workspace with Open Image and Read Disk buttons",
        (
            HelpSection(
                "Workspace layout",
                (
                    "The main window is a container for every substantial task. File, Disk, Drive, and Help contain the complete command set. The centre of the window changes to show progress, a disk browser, technical results, or this guide.",
                    "Open Image and Read Disk remain on the start page because they are the two most common entry points. Use the Back button in the header to return to the start page from a result or browser.",
                ),
            ),
            HelpSection(
                "Preservation rules",
                (
                    "Reading and inspection never modify the source disk or image. The image browser starts read-only; editing is an explicit switch described under Disk and File Browser. Writing a physical disk is destructive and always requires format confirmation.",
                    "For original, protected, unknown, or irreplaceable media, use Extract Disk to Image with the Protected Software profile. This retains raw flux in SCP rather than forcing the disk into a sector format.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "device",
        "Device and Drive Selection",
        "Connect Greaseweazle, select drive A or B, and understand offline mode.",
        "main-workspace.png",
        "Connected Greaseweazle model, serial port, and selected drive",
        (
            HelpSection(
                "Connection state",
                (
                    "At startup the application runs gw info outside the GTK event loop. The start page shows the detected model and serial port. Physical disk commands stay disabled until both the host tools and hardware are available.",
                    "The application checks for removal and reconnection while it is idle on the start page. It does not poll during an active operation, which avoids competing for the USB device.",
                ),
                (
                    "Connect the Greaseweazle and externally powered floppy drive.",
                    "Open Drive and choose Drive A or Drive B to match the ribbon cable selection.",
                    "Choose Drive, Reconnect Device after changing hardware if automatic reconnection has not completed.",
                ),
            ),
            HelpSection(
                "Offline operation",
                (
                    "If no device is present, choose Use Images Offline. File operations such as Open Disk Image, Inspect or Convert Image, Image Library, and capture comparison remain available. Commands that require the drive are visibly disabled.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "read",
        "Read and Browse a Disk",
        "Identify a disk, read it once, and browse its directory.",
        "read-progress.png",
        "Read progress showing track, cylinder, head, sectors, and retry state",
        (
            HelpSection(
                "Choose how to identify the disk",
                (
                    "Choose Read Disk on the start page or Disk, Read and Browse Disk. If the exact format is known, choose it from the manufacturer-grouped list. Atari ST also provides a family-level choice that detects 360, 400, 440, 720, 800, or 880 KB geometry.",
                    "Automatic detection first reads cylinder zero and tests every format the installed Greaseweazle tools support. Formats with a verifiable signature (Atari ST, PC FAT, AmigaDOS, and Acorn ADFS S, M, or L) are tried first and normally identify the disk in a few seconds; the remaining formats are tried only when none of those matches. A recognised disk is then read directly into its normal sector image. If the probe is inconclusive, the application captures raw flux and tests supported formats without another physical read pass.",
                ),
                (
                    "Insert the disk and set its write-protect tab when possible.",
                    "Choose a capture profile. Normal is fastest, Difficult Media increases retries, and Archival reads more revolutions.",
                    "Choose Detect Automatically unless the exact low-level format is known.",
                    "Monitor track, cylinder, head, recovered sectors, and retry status in the progress page.",
                    "When directory validation succeeds, use the in-window dual-pane browser.",
                ),
            ),
            HelpSection(
                "Protected or damaged directories",
                (
                    "A valid track geometry does not prove that a commercial game has a normal filesystem. If FAT or directory validation detects a loop, overlap, invalid pointer, or impossible size, the application treats the disk as potentially protected or nonstandard and offers a raw SCP capture.",
                    "Do not interpret a failed directory listing as proof that the physical disk is bad. Review the track health report and preserve raw flux before trying recovery.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "extract",
        "Extract Disk to Image",
        "Create a permanent sector image or preservation-grade raw capture.",
        "capture-complete.png",
        "Completed capture result inside the main window",
        (
            HelpSection(
                "Image choice",
                (
                    "Disk, Extract Disk to Image saves the complete disk rather than opening the temporary browser image. Standard Amiga disks use ADF, Atari ST disks use ST, Acorn DFS uses SSD or DSD, and Commodore 1541 uses D64. Recognised formats can instead be saved as HxC HFE, while unusual media is retained as SCP.",
                    "If automatic detection already captured SCP, later format analysis uses that capture. The physical disk is not read again simply to create a derived sector image.",
                ),
                (
                    "Choose the format or automatic detection.",
                    "Select the destination after the format is known.",
                    "Leave Save Capture Report enabled to create an adjacent .capture.json file.",
                    "Wait for Capture Complete before removing the disk.",
                ),
            ),
            HelpSection(
                "Capture report",
                (
                    "The JSON sidecar records the image filename, byte size, SHA-256, UTC capture time, Greaseweazle format, geometry, capture profile, device model and port, per-track output, and diagnostic text. It is written atomically beside the image.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "browser",
        "Disk and File Browser",
        "Navigate the image and copy multiple files to the local filesystem.",
        "disk-browser.png",
        "Dual-pane disk browser with disk image on the left and local files on the right",
        (
            HelpSection(
                "Two-pane operation",
                (
                    "The left pane is the disk image and starts read-only. The right pane is the local filesystem. Both panes show their path at the top and support multiple selection, sorting, hidden-file control, keyboard navigation, context menus, and a traditional menu and toolbar.",
                    "The greater-than button copies selected disk items to the current local folder. The less-than button copies selected local items onto the disk and is available only while editing is switched on.",
                ),
                (
                    "Double-click a folder or press Enter to open it.",
                    "Use Backspace or Alt+Up to move to the parent folder.",
                    "Select one or more disk items and press the greater-than button, drag them to GNOME Files, or use Copy and Paste.",
                    "For naming conflicts choose Skip Existing, Keep Both, or Replace.",
                    "Open View, Disk Health to inspect track quality when physical read data is available.",
                ),
            ),
            HelpSection(
                "Editing a disk image",
                (
                    "The Read only label above the disk pane is a switch. Turn it on to make the disk pane read/write. Copy and Paste, the less-than button, New Folder, and Trash then act on the disk pane when it is the active pane. Editing works for FAT12 (Atari ST, PC), AmigaDOS OFS and FFS, Acorn DFS and ADFS S, M, and L, Commodore 1541 DOS, Tandy Color Disk BASIC, and OS-9 RBF images. Directory-cache and long-name AmigaDOS variants stay read-only, and the switch is greyed out with an explanation.",
                    "Changes are saved straight into the image file, and the first edit keeps a copy of the original beside it with a .bak suffix. FAT12 long names are stored as 8.3 names, and Acorn, Commodore, and OS-9 names are shortened to what their filesystems allow. Free space is checked before each copy.",
                    "Editing changes only the image. After the first edit a Write to Disk button appears in the toolbar; it asks for confirmation and then writes the whole edited image to the disk in the drive, verifying each track.",
                    "For a disk that was just read from the drive, a second switch, Write to disc as I edit, appears. With it on, every change is written to the physical disk immediately and only the tracks the change touched are rewritten. Keep the same disk in the drive; if a track write fails the switch turns itself off and Write to Disk remains available to write the whole image.",
                ),
                (
                    "Turn on the read/write switch above the disk pane.",
                    "Select local files and press the less-than button, or use Paste, New Folder, or Trash on the disk pane.",
                    "Use Write to Disk, or switch on Write to disc as I edit before editing, to put the changes on the physical disk.",
                ),
            ),
            HelpSection(
                "Supported filesystems",
                (
                    "Greaseweazle low-level format support and directory browsing are separate. The application can capture every format advertised by the installed host tools, but a normal file listing is possible only when the decoded image contains a filesystem understood by an installed reader.",
                    "The built-in bounded readers cover AmigaDOS OFS and FFS; Atari TOS, PC DOS, and compatible FAT12; Acorn DFS and ADFS S, M, and L; Commodore 1541 DOS; Tandy Color Disk BASIC; and Tandy or Dragon OS-9 RBF. Shared IMG files are identified from their filesystem structures. Other formats can still be captured, inspected, converted, hashed, and written without presenting an empty or invented directory.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "write",
        "Write an Image to Disk",
        "Detect the source image, confirm the format, write, and verify every track.",
        "write-progress.png",
        "Write and verification progress with cylinder, head, and retry status",
        (
            HelpSection(
                "Before writing",
                (
                    "Writing overwrites the floppy in the selected drive. The application inspects content first, then uses the image size, and the extension only as a last resort, because several formats share an extension and files are often misnamed. You must confirm the final Greaseweazle format from the complete manufacturer-grouped list. A format too small to hold the image cannot be chosen.",
                    "Verify retries per track sets how often a track is rewritten when it does not read back as written. Erase each track before writing helps on disks that held another format. Shorter sector gaps applies to Acorn ADFS S, M, and L, whose standard layout fails verification on some drives; it is on by default for those formats.",
                    "If a write fails, the message names the cylinder and head, the retries used, and the error Greaseweazle printed.",
                    "A zipped image can be chosen as the source. The disk image inside is unpacked to a private temporary folder and inspected exactly as if it had been chosen directly. If the zip holds several disk images, choose which one to write. The zip itself is never modified.",
                    "SCP and A2R are offered as raw flux with no sector conversion. HxC HFE v1 and v3 images are recognised from their headers and their encoded tracks are written directly. This preserves more track structure than forcing a sector decode, although HFE is not a multi-revolution preservation replacement for SCP or A2R.",
                ),
                (
                    "Choose Disk, Write Image to Disk and select the source image.",
                    "Check the detected explanation and select the exact target format.",
                    "Confirm only after inserting the destination disk and checking drive A or B.",
                    "Keep the device connected until Write Complete appears.",
                    "Open View Track Report to inspect verification retries or failures.",
                ),
            ),
            HelpSection(
                "Verification",
                (
                    "Greaseweazle verifies supported sector formats during writing. Green track sides completed normally, amber track sides needed retries, and red identifies the final track side associated with a failed operation. Raw flux writing may not provide sector-level verification.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "blank",
        "Create a Blank Image",
        "Build any creatable Greaseweazle media layout and initialise known filesystems.",
        "blank-image.png",
        "Completed blank Atari image with a ready-to-use FAT12 filesystem",
        (
            HelpSection(
                "Creating media",
                (
                    "Choose File, Create Blank Image. Formats come from the installed Greaseweazle version and are grouped by manufacturer. Detector-only or internally invalid definitions are omitted.",
                    "Atari ST formats can receive an Atari TOS FAT12 filesystem. Amiga DD and HD formats can receive AmigaDOS OFS. Enter a volume label and leave Create a ready-to-use filesystem selected. Other formats are created as valid media-level images and must be initialised on their target computer.",
                ),
                (
                    "Choose the exact machine and geometry.",
                    "Review whether filesystem creation is supported.",
                    "Enable Create as HxC HFE container when preparing media for an HxC-compatible floppy emulator.",
                    "Choose the destination filename. The correct suffix is supplied.",
                    "Wait for Image Created. The destination is atomically replaced only after successful creation.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "image-tools",
        "Inspect, Convert, and Compare",
        "Validate images without hardware and preserve the original file.",
        "image-inspector.png",
        "Image inspector showing detected format, geometry, filesystem, integrity, and SHA-256",
        (
            HelpSection(
                "Inspection",
                (
                    "File, Inspect or Convert Image calculates SHA-256 and reports the content-based format decision, geometry, byte size, filesystem, volume label, and structural integrity. Inspection is read-only and works without a Greaseweazle device.",
                    "Open Disk Image, Inspect or Convert Image, and Compare also accept a zipped image. The zip is recognised by its contents, the chosen disk image is unpacked to a private temporary folder, and the zip is never modified. When it holds several disk images, such as a multi-disk game, you choose one. Readme files, artwork, and hidden files inside it are ignored.",
                ),
            ),
            HelpSection(
                "Conversion",
                (
                    "Convert creates a new file through the installed Greaseweazle codecs. The source is not modified, and the destination is replaced atomically only after a successful conversion. Choose a format that is compatible with the information present in the source.",
                    "Enable HxC HFE output to create an emulator-ready .hfe container after selecting its machine format and geometry. Open image automatically decodes HFE, SCP, and A2R containers to a temporary sector image when their filesystem is supported. HFE images can also be inspected, catalogued, converted, and written directly. The separate HxCFE program is not required.",
                    "A sector image cannot represent arbitrary flux timing, weak bits, or some protection schemes. Keep the original SCP or A2R whenever converting raw media.",
                ),
            ),
            HelpSection(
                "Capture comparison",
                (
                    "Compare first checks SHA-256. Identical hashes mean byte-for-byte equality. For compatible ADF and ST geometry, differing data is then reported by cylinder and head. Raw captures with different timing cannot be reduced to a trustworthy sector-side comparison, so they are reported as different without a false track equivalence.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "health",
        "Track Health and Recovery",
        "Interpret the track map and retry only damaged fixed-sector tracks.",
        "track-health.png",
        "Cylinder and head health map using green, amber, and red markers",
        (
            HelpSection(
                "Map meaning",
                (
                    "Each row is a cylinder and each column is a head. Green means the final read recovered every expected sector without a reported retry. Amber means recovery succeeded after more than one attempt. Red means sectors were still missing or Greaseweazle gave up.",
                    "Hover a marker to see the original Greaseweazle track message. The summary counts damaged and recovered track sides rather than hiding them behind a single completion percentage.",
                ),
            ),
            HelpSection(
                "Selective retry",
                (
                    "For fixed-sector ADF and ST captures, Retry Damaged Tracks reads only red cylinder and head positions with difficult-media settings. Recovered track blocks are merged into a copy and the image is replaced atomically. Unexpected partial layouts or geometry mismatches leave the source unchanged.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "library",
        "Image Library",
        "Catalogue a local folder and find duplicate captures.",
        "image-library.png",
        "In-window image library listing formats, volume labels, and duplicate counts",
        (
            HelpSection(
                "Local catalogue",
                (
                    "File, Image Library recursively scans a folder for known floppy image suffixes. It records path, size, SHA-256, detected format, filesystem, and volume label for the current view. Files are inspected read-only and nothing is uploaded.",
                    "Disk images inside zip files are catalogued too and shown with the name of their zip. Only the zip's directory is read to find them, so readme files and artwork are never unpacked. Each image is unpacked on its own to a temporary folder, inspected, and deleted before the next. A zip that cannot be read is listed as unreadable and the scan continues.",
                    "Matching SHA-256 values are exact duplicates, including a zipped image and a loose copy of the same disk. Similar filenames or labels do not count as duplicates. Symbolic links are skipped and a safety limit prevents an unexpectedly large directory tree from consuming unbounded resources.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "maintenance",
        "Drive Maintenance",
        "Measure spindle speed, test USB bandwidth, and use a cleaning disk safely.",
        "drive-tools.png",
        "Drive maintenance result displayed inside the main application window",
        (
            HelpSection(
                "Spindle speed and bandwidth",
                (
                    "Drive, Measure Spindle Speed samples five revolutions on the selected drive. A nominal 300 RPM or 360 RPM mechanism should remain close to its rated speed. Large variation can indicate belt, motor, index, or media problems.",
                    "Test USB Bandwidth checks communication between the host and Greaseweazle. It does not read disk sectors. Retain the output in the Diagnostic Log when investigating unstable transfers.",
                ),
            ),
            HelpSection(
                "Head cleaning",
                (
                    "Clean Drive Heads runs the Greaseweazle zig-zag cleaning command. Use only a proper cleaning disk with the correct cleaning fluid and follow its manufacturer instructions. Never start this command with a data disk inserted. The confirmation is intentionally destructive in appearance because misuse can damage media.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "updates",
        "Updating Greaseweazle-GUI",
        "Check for a newer version from the About window and install it.",
        "app-update.png",
        "The About window after Check for Application Updates found a newer version",
        (
            HelpSection(
                "Checking for a newer version",
                (
                    "Choose Help, About Greaseweazle-GUI and press Check for Application Updates. The application asks GitHub for its latest release and compares it with the version shown above the button. It checks only when you press the button; nothing is sent when the application starts.",
                    "The answer shows under the button: that this is the newest version, or the newer version and the one you have. When GitHub cannot be reached or its answer cannot be read, it says Could not check for a newer version, with the reason, and never that this is the newest version.",
                ),
            ),
            HelpSection(
                "Installing it",
                (),
                (
                    "Press Update to, followed by the new version number. A question says which package will be installed and shows the release notes.",
                    "Press Download and Install. The package made for your system, such as Ubuntu 24.04 on amd64, is downloaded from GitHub and checked against the SHA256SUMS file published with it. A package that does not match is deleted and nothing is installed.",
                    "The system asks for your password, and apt installs the package over the old one. Disk images, capture reports and other files in your folders are not changed.",
                    "Press Restart Greaseweazle-GUI to start the new version. If the About window was closed while the update ran, a question offers the restart instead.",
                ),
            ),
            HelpSection(
                "While it runs",
                (
                    "Closing the About window does not stop a download, and reopening it shows how far it has got. Cancel stops the download. Installing waits for as long as the password prompt is open; once you answer it, apt runs to the end and cannot be cancelled.",
                    "An update is not installed while a disk is being read or written, or while any other operation with a Cancel operation button is running, because the package replaces the gw command that the operation uses. The application does not restart during an operation either. Wait until the operation has finished, then press the button again.",
                ),
            ),
            HelpSection(
                "When it cannot install",
                (
                    "Dismissing the password prompt installs nothing and leaves the update offered.",
                    "Without pkexec, or when the system does not allow the installation, the message gives a command to run in a terminal instead: sudo apt install followed by the downloaded package, which is kept in ~/.cache/greaseweazle-gui/updates.",
                    "A copy run from the source tree, or installed from the wheel, cannot update itself. The button then opens the release page; update the source tree, or install the package from the release page.",
                    "When the release has no package for your system, the message names your system and the button opens the release page, which lists the packages it has.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "troubleshooting",
        "Troubleshooting and Diagnostics",
        "Resolve startup, format, filesystem, read, and write failures.",
        "diagnostic-log.png",
        "Diagnostic log with copy, save, and clear controls",
        (
            HelpSection(
                "Startup and device problems",
                (
                    "If host tools are unavailable, verify that gw is on PATH by running gw info in a terminal. If the host tools work but the device is absent, check USB data cable, permissions, power, and whether another program owns the serial port.",
                    "The local Device block remains authoritative if gw identifies the hardware and a later online firmware-release check fails. Network outages or GitHub API rate limits are retained in diagnostics but do not disable local disk operations.",
                    "The source launcher removes inherited Snap and editor GTK module paths that can load incompatible libraries. The warning about an unknown gtk-modules key comes from the desktop GTK settings and does not prevent this application from running.",
                ),
            ),
            HelpSection(
                "Disk and filesystem problems",
                (
                    "Wrong geometry usually causes missing sectors on many tracks or an image size that does not match its format. A healthy track map with a directory error can instead indicate copy protection or a deliberately nonstandard filesystem. Preserve SCP before experimenting.",
                    "A looping allocation chain, recursive directory, overlapping extent, or invalid sector pointer is rejected to prevent corrupt metadata from causing an unbounded read or unsafe extraction.",
                ),
            ),
            HelpSection(
                "Check for Application Updates cannot check or install",
                (
                    "Could not check for a newer version, followed by a reason, means GitHub could not be reached or its answer could not be read: no network, or GitHub limiting requests from your address, which it does after 60 an hour without an account. Try again later. The update failed, followed by a reason, comes from the download or from apt, and gives the command to install the downloaded package in a terminal. Updating Greaseweazle-GUI has the details, and the Diagnostic Log keeps each message.",
                ),
            ),
            HelpSection(
                "Diagnostic log",
                (
                    "Help, Diagnostic Log shows command output and local filenames from failed operations. Copy or save it when requesting support. The log does not include the contents of files stored on the disk image. Clear removes only the in-memory session log.",
                ),
            ),
        ),
    ),
    HelpTopic(
        "reference",
        "Menu and Keyboard Reference",
        "Find every command and the browser shortcuts in one place.",
        "main-workspace.png",
        "Greaseweazle-GUI application menu in the window header",
        (
            HelpSection(
                "Application menus",
                (
                    "File contains Open Disk Image, Inspect or Convert Image, Image Library, Create Blank Image, and Quit. Disk contains Read and Browse Disk, Extract Disk to Image, and Write Image to Disk. Drive contains drive A or B, spindle speed, USB bandwidth, cleaning, and reconnection. Help contains this User Guide, the Diagnostic Log, and About, which shows the application version and project links and has Check for Application Updates.",
                ),
            ),
            HelpSection(
                "Browser shortcuts",
                (
                    "Ctrl+O opens the selected item. Ctrl+X, Ctrl+C, and Ctrl+V cut, copy, and paste in the active pane. Ctrl+A selects all. Delete moves selected local items to Trash. Backspace and Alt+Up open the parent folder. Enter opens the single selected item. Multiple selections are supported with the normal GTK Ctrl and Shift selection gestures.",
                ),
            ),
        ),
    ),
)
