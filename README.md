# Duplicate Finder 2.0

**Find exact duplicate photos and videos. Review every copy. Keep the one you want.**

Duplicate Finder compares media across folders, even when filenames differ. Preview the media, compare dates and locations in one place, and decide which copies to keep before consolidating the rest. Everything stays on your computer.

[Download for Mac (Apple silicon)](https://github.com/cozats/duplicate-finder/releases/download/v2.0.0/Duplicate-Finder-2.0.0-arm64.dmg) · [Release notes](https://github.com/cozats/duplicate-finder/releases/tag/v2.0.0) · [Website](https://cozats.github.io/duplicate-finder/)

![Duplicate Finder 2.0 reviewing duplicate photos in light mode, with a large preview, copy locations and modification dates](docs/screenshots/review-light.png)

## Features

- **Exact matching.** SHA-256 compares the file contents, not filenames. Photos and videos are supported.
- **Visual review.** Preview images at full resolution, play supported videos and compare locations and modification dates.
- **You decide what moves.** Select a keeper for each group, skip groups or choose the oldest copy across all groups, then review and confirm the move.
- **Local by design.** No account, cloud service or telemetry. Files are scanned and moved locally.
- **A redesigned interface.** Light, dark and system appearance, keyboard navigation, photo and video filters, and a compact layout.
- **Self-contained Mac app.** Apple silicon installer with a native window and bundled runtime. No additional tools required to run it.

## Screenshots

| Light appearance | Dark appearance |
| --- | --- |
| ![Setup screen with folder drop zone in light mode](docs/screenshots/setup-light.png) | ![Setup screen with folder drop zone in dark mode](docs/screenshots/setup-dark.png) |

| Review and consolidation | Video preview |
| --- | --- |
| ![Review and keeper selection in dark mode](docs/screenshots/review-dark.png) | ![Video file preview and duplicate review in dark mode](docs/screenshots/video-dark.png) |

[See the compact review layout](docs/screenshots/review-compact.png). All screenshots were captured from the actual packaged app, using generated demonstration media.

## Install on a Mac

**Apple silicon (arm64), macOS 13 or later.** The app bundles its own runtime, web interface, icons and fonts. There is no separate Python, Node.js, Homebrew or ffmpeg installation.

1. [Download the installer](https://github.com/cozats/duplicate-finder/releases/download/v2.0.0/Duplicate-Finder-2.0.0-arm64.dmg) and open `Duplicate-Finder-2.0.0-arm64.dmg`.
2. Drag **Duplicate Finder** onto **Applications** in the disk image.
3. Eject the image and launch **Duplicate Finder** from Applications.

The installer is ad hoc signed. It has no Developer ID signature or Apple notarization. Gatekeeper may block a downloaded copy. Only if you trust the source, follow [Apple’s guidance for opening an app from an unidentified developer](https://support.apple.com/en-us/102445). Leave system security protections enabled.

## Review a library

1. Choose or drop one or more folders. **Enter paths** accepts one absolute path per line. Include the drive or volume. Choose real directories with read permission. Avoid application-managed photo libraries and files another program is changing.
2. **Scan for duplicates** reads the contents of supported files, including subfolders. **Stop scan** cancels without moving anything. The app reports unreadable items separately.
3. Each group shares a SHA-256 digest. The large preview shows the selected copy. Compare locations and modification dates below it. Use the eye for a full preview of any copy, or reveal the file in your file manager.
4. The oldest modification time wins by default, with the path breaking ties. Change the radio selection to keep a different copy. **Skip group** leaves every copy alone. **Undo skip** restores the choice. **Keep oldest in all** resets every group, including those skipped or filtered out, after confirmation.
5. Check the totals. Filters affect the view only. **Consolidate** shows how many files will go to each destination. Only the final **Move** button authorizes relocation. Leave drives connected until the report appears.

**Potential savings** is the combined size of the selected extra copies. Moving them within a volume does not release disk space. Duplicate Finder places them in `_duplicates_trash` inside each top-level scan folder, separate from the system Trash. Expand the report to see each old and new path. To undo a move, return that file to its original location in your file manager. The report and review choices last only for this session.

### Keyboard

| Shortcut | Action |
| --- | --- |
| ⌘ Enter or Ctrl Enter | Add typed paths or start the scan |
| ← / → | Previous or next group, or compare copies in the full preview |
| ↑ / ↓ | Navigate the focused group list or change the focused keeper selection |
| Home / End | First or last group in the focused list |
| Space or Enter | Open the focused preview button |
| Esc | Close a dialog or preview |
| ⌘ / or Ctrl / | Show shortcuts |

Switch between light, dark and system appearance in the header. The app remembers an explicit preference.

### Formats and safeguards

- Photos include JPG, JPEG, PNG, GIF, HEIC and WebP. Videos include MP4, MOV, M4V, AVI and MKV. Preview and playback depend on the platform’s codecs. The Mac app uses ImageIO for HEIC thumbnails and AVFoundation for video posters. The development server can use an optional `ffmpeg` on PATH for video posters. Scanning works without a decoder.
- Scans use 8 MiB SHA-256 reads. Different names can match. Edits and recompressed files usually differ. Hard links count once. The scanner avoids overlapping roots, symlinks, junctions and `_duplicates_trash` directories.
- Only members of a completed scan can move. The app rechecks identity, timestamps and contents before moving a group. It rechecks the keeper and source before each exclusive rename. Existing names receive a numeric suffix. Same-volume renames preserve the file and modification time, including creation time on the tested Mac.
- Changed groups and unsupported moves are reported. Files that would require crossing volumes or overwriting another file stay put. Operations are per file, so a failed move can leave a partially completed batch. Inspect the report before rescanning. Choose each external volume’s folder directly.
- The Mac app runs an AppKit window with a nonpersistent WKWebView. A bundled Python process serves the built React files and API on a private, random loopback address. Each launch has its own session. Closing the window or quitting stops the local service. There is no cloud service, telemetry, database or Vite server in the app.

## Develop on macOS, Linux or Windows

The development workflow is verified on macOS; Linux and Windows support is intended but was not tested as part of the 2.0 release verification.

Use Python 3.12 and Node.js 22 or 24 with npm. From the checkout, Bash users can run the following command.

```bash
PYTHON=python3.12 ./start.sh
```

The launcher prepares `backend/.venv` and the frontend dependencies, starts both loopback servers and opens the local URL. Set `DF_NO_OPEN=1` to skip opening a browser. It prefers ports 8000 and 5173 and selects available alternatives if needed. Press Ctrl+C to stop both servers. Browser mode accepts absolute paths on the machine running the backend.

For manual setup, start the backend in one terminal. On Windows use `py -3.12 -m venv .venv` and substitute `.venv\Scripts\python.exe` for `.venv/bin/python`.

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

Start the frontend from the checkout in a second terminal and open the URL Vite prints. It forwards same-origin `/api` requests to loopback. If you choose another backend port, set `DF_BACKEND_PORT` to match before starting Vite.

```bash
cd frontend
npm ci
npm run dev
```

Run the backend tests from `backend`. They create their own disposable files. Use `npm run build` from `frontend` to check the web build.

```bash
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
```

## Build the arm64 installer

Use an Apple silicon Mac with Apple Command Line Tools, Node.js and npm. The build uses a project-local CPython 3.12.15 via `uv` when available. Alternatively set `PYTHON` to a compatible arm64 CPython 3.12 executable before the first build. Its deployment target and all native dependencies must support macOS 13. The verifier checks this.

```bash
./macos/build.sh
```

The script uses sibling `../Tmp` for caches, the packaging environment and a fresh staging directory. It builds static Vite assets, compiles the native bridge, creates an ad hoc signed PyInstaller app and packages a drag-to-Applications DMG. It mounts the image read-only without opening Finder and tests the actual executable before copying the verified image into `../Deliverables`. It never installs the app, uses a signing identity or uploads the image.

Existing releases are protected from overwrite. Use `./macos/build.sh --app-only` for a separate app build. To package another image, pass the resulting app path and a new output filename to `./macos/dmg.sh`. To verify an existing image, run the following command from the checkout.

```bash
../Tmp/package/bin/python macos/verify.py ../Deliverables/Duplicate-Finder-2.0.0-arm64.dmg
```

## Verification

The 2.0 build was verified on an Apple silicon Mac: 50 backend tests passed, 14 packaged browser workflow scenarios passed, the actual native WebKit bridge was exercised, and the installer and bundled binaries were checked. Accessibility checks reported no violations in 11 tested states; this is not a full accessibility certification.

## License

MIT. Bundled dependency notices are in `Duplicate Finder.app/Contents/Resources/Third-Party Notices.txt`.
