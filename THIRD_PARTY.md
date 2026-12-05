# THIRD_PARTY — vendored third-party components

Wing Bridge is distributed with three third-party binary components: the USBPcap
installer (Windows) and the libusb library for macOS, both vendored in
`src/vendor/`, plus the libusb DLL for Windows (`src/libusb-1.0.dll`). None of
them is a downloader: each is a fixed file tracked in the repository.

## USBPcap 1.5.4.0 (Windows only)

**USB capture component, temporary.** Installed by Wing Bridge for the time it
takes to read the wing's firmware once, while grandMA2 onPC sends it
(`src/wing_firmware_capture.py`), then **uninstalled automatically** — unless it
was already present on the machine beforehand (in which case Wing Bridge doesn't
touch what isn't its own). See `docs/WINDOWS.md`, section « Capture du firmware
intégrée (USBPcap) », for the details of the mechanism and the proof that the machine
stays clean after use.

- Source: https://github.com/desowin/usbpcap (author: Tomasz Mon)
- Vendored version: `1.5.4.0`, sha256 in `src/vendor/usbpcap/README.md`
- Licenses (dual-licensed component, **not a single license**):
  - **USBPcapDriver** (the kernel driver) — **GPLv2**,
    `src/vendor/usbpcap/LICENSE-USBPcapDriver-GPLv2.txt`
  - **USBPcapCMD** (the command-line tool) — **BSD 2-Clause**,
    `src/vendor/usbpcap/LICENSE-USBPcapCMD-BSD-2-Clause.txt`
- Redistribution: the official installer is embedded **unmodified**, exactly as
  published on the GitHub release page cited above. The complete source code of
  the vendored version remains available at that same address (tag `1.5.4.0`),
  satisfying the source availability the GPLv2 requires for the driver part.

## libusb (macOS dylib and Windows DLL)

libusb is the generic USB library `pyusb` uses to talk to the wing. It is
redistributed in **two binaries**, one per platform:

| Binary | Platform | What it is |
|---|---|---|
| `src/vendor/libusb-1.0.0.dylib` | macOS | Universal build (Intel + Apple Silicon, macOS 11 minimum), compiled from the official libusb source tarball by `src/build_libusb_universal.sh` (script default: libusb **1.0.29**; the version string is not stored in the binary, so this is the version the script requests, not something read back from the file). |
| `src/libusb-1.0.dll` | Windows x64 | Prebuilt libusb DLL (WinUSB backend). Its file metadata reports version **1.0.30.12037**; the embedded build path shows it was produced by the `libusb-package` project, from libusb sources. |

- Project: https://libusb.info — **source code**: https://github.com/libusb/libusb
  (tarballs and tags per release; the macOS dylib corresponds to tag `v1.0.29`
  as built by the script above).
- License: **GNU LGPL 2.1 or later** (libusb is LGPL-2.1-or-later). The full
  license text, as published by the libusb project, is shipped with the app in
  `src/vendor/licences/libusb-LGPL-2.1.txt` (embedded at `licences/` in the
  distributed application and in the release zips).
- Replacing the library: in both cases libusb is a **separate dynamic library
  file**, not linked statically into Wing Bridge's executable. PyInstaller
  places it next to the engine inside the application (`_internal/` of the
  engine folder), so a user can replace it with another (modified or newer)
  build of libusb of the same name. On macOS the application is ad-hoc signed,
  so after replacing the file it must be re-signed locally
  (`codesign --force --deep -s - "Wing Bridge.app"`).
- Wing Bridge does not modify libusb: the macOS dylib is built from the
  unmodified upstream sources by the script (the build is only stripped of
  debug info and re-signed ad hoc), and the Windows DLL is used as published
  by its builder.

## Runtime dependencies (pip)

Not vendored: installed in the Python environment (`~/wing-env`), frozen into the
executable at build time by PyInstaller. These are the only ones actually
imported by the production code (verified by `grep`-ing the `import` statements
over `src/`).

| Package | Tested version | License | Role |
|---|---|---|---|
| **pyusb** | 1.3.1 | BSD 3-Clause | USB access to the wing (`usb.core`, `usb.util`). Relies on libusb (macOS) or WinUSB (Windows). |
| **python-osc** | 1.10.2 | The Unlicense (public domain) | OSC dialogue with grandMA3 (`pythonosc.udp_client`, `pythonosc.osc_packet`): sending keys/faders/wheels, receiving console feedback. |
| **pyobjc** (`pyobjc-core` + `Cocoa`, `Quartz`, `ApplicationServices` frameworks) | 12.2.1 | MIT | Console-mode keyboard helper under macOS (`wing_keyboard_macos.py`): synthesising keyboard events and the Accessibility API. Separate build (`build_app.sh`). |

`websocket-client` / `websockets` may appear in the venv as transitive
dependencies: **neither is imported** by Wing Bridge.

### PyInstaller — build tool (not embedded as a library)

**PyInstaller** 6.21.0 freezes the app into a standalone executable. It is under
**GNU GPL-2.0 (or later) with an explicit “Bootloader” exception**:

> “In addition to the permissions in the GNU General Public License, the
> authors give you unlimited permission to link or embed compiled bootloader
> and related files into combinations with other programs, and to distribute
> those combinations without any restriction coming from the use of those
> files.”
> — `pyinstaller-*/licenses/COPYING.txt`, *Bootloader Exception* section

Consequence: the PyInstaller bootloader embedded in `Wing Bridge.app` **does not
contaminate** the produced executable — it is **not** forced under GPL by the
mere fact of having been packaged with PyInstaller. (Wing Bridge is under
GPL-3.0 by the author's own choice, see `LICENSE` — not by any PyInstaller
obligation.) The *run-time hooks* PyInstaller embeds are themselves under
Apache-2.0.
