#!/bin/bash
# Keep the signed app intact, create a standard drag-to-Applications disk image.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PARENT="$(dirname "$ROOT")"
WORK="$PARENT/Tmp"
export TMPDIR="$WORK/" HOME="$WORK/home" PYTHONDONTWRITEBYTECODE=1
APP="${1:?Pass the built Duplicate Finder.app path}"
OUT="${2:-$PARENT/Deliverables/Duplicate-Finder-2.0.0-arm64.dmg}"
if [[ -e "$OUT" || -L "$OUT" ]]; then
    echo "Output already exists. Choose a new DMG name." >&2
    exit 1
fi
/usr/bin/codesign --verify --strict --deep "$APP"
IMAGE="$(mktemp -d "$WORK/dmg.XXXXXXXX")"
/usr/bin/ditto "$APP" "$IMAGE/Duplicate Finder.app"
ln -s /Applications "$IMAGE/Applications"
"$WORK/package/bin/python" "$ROOT/macos/layout.py" "$IMAGE"
/usr/bin/hdiutil create -quiet -volname "Duplicate Finder" -fs HFS+ -format UDZO \
    -imagekey zlib-level=9 -srcfolder "$IMAGE" "$OUT"
/usr/bin/hdiutil verify "$OUT"
/usr/bin/shasum -a 256 "$OUT"
