#!/bin/bash
# Build outside the checkout. Nothing is installed, uploaded or Developer ID signed.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PARENT="$(dirname "$ROOT")"
WORK="$PARENT/Tmp"
mkdir -p "$WORK/home" "$PARENT/Deliverables"
export HOME="$WORK/home" TMPDIR="$WORK/" TMP="$WORK" TEMP="$WORK"
export XDG_CACHE_HOME="$WORK/cache" XDG_CONFIG_HOME="$WORK/config" XDG_DATA_HOME="$WORK/data"
export UV_CACHE_DIR="$WORK/uv-cache" UV_PYTHON_INSTALL_DIR="$WORK/runtime"
export npm_config_cache="$WORK/npm-cache" PIP_CACHE_DIR="$WORK/pip-cache"
export CLANG_MODULE_CACHE_PATH="$WORK/clang" PYINSTALLER_CONFIG_DIR="$WORK/pyinstaller"
export PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export DF_STAGE
DF_STAGE="$(mktemp -d "$WORK/mac.XXXXXXXX")"
echo "Build folder: $DF_STAGE"

if [[ "$(uname -sm)" != "Darwin arm64" ]]; then
    echo "An Apple silicon Mac is required for this build." >&2
    exit 1
fi

if [[ ! -x "$WORK/package/bin/python" ]]; then
    if [[ -z "${PYTHON:-}" ]] && command -v uv >/dev/null; then
        uv python install 3.12.15 --no-bin --no-config
        uv venv --managed-python --python 3.12.15 --no-config "$WORK/package"
    else
        "${PYTHON:-python3.12}" -I -m venv "$WORK/package"
    fi
fi
PY="$WORK/package/bin/python"
"$PY" -c 'import sys; assert sys.version_info[:2] == (3,12), "Use CPython 3.12 for a reproducible build"'
if "$PY" -m pip --version >/dev/null 2>&1; then
    "$PY" -m pip install --only-binary=:all: --index-url https://pypi.org/simple -r "$ROOT/macos/requirements.txt"
else
    uv pip install --no-config --python "$PY" --only-binary=:all: \
        --default-index https://pypi.org/simple -r "$ROOT/macos/requirements.txt"
fi

cd "$ROOT/frontend"
npm ci --no-audit --no-fund --ignore-scripts --registry=https://registry.npmjs.org/
npm run build -- --mode desktop
cd "$ROOT"

DEV="$(/usr/bin/xcode-select -p)"
if [[ -x "$DEV/usr/bin/clang" && -d "$DEV/SDKs/MacOSX.sdk" ]]; then
    CC="$DEV/usr/bin/clang"
    SDK="$DEV/SDKs/MacOSX.sdk"
else
    CC="$(xcrun --find clang)"
    SDK="$(xcrun --sdk macosx --show-sdk-path)"
fi
"$CC" -arch arm64 -mmacosx-version-min=13.0 -isysroot "$SDK" -O2 -Wall -fobjc-arc \
    -dynamiclib -install_name @rpath/FinderKit.dylib \
    -framework AppKit -framework WebKit -framework ImageIO -framework AVFoundation \
    -framework CoreMedia -framework UniformTypeIdentifiers -framework CoreGraphics \
    macos/FinderKit.m -o "$DF_STAGE/FinderKit.dylib"
"$PY" macos/assets.py
/usr/bin/iconutil -c icns "$DF_STAGE/DuplicateFinder.iconset" -o "$DF_STAGE/DuplicateFinder.icns"
"$PY" -m PyInstaller --distpath "$DF_STAGE/dist" --workpath "$DF_STAGE/build" macos/Finder.spec
APP="$DF_STAGE/dist/Duplicate Finder.app"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$APP"
/usr/bin/plutil -lint "$APP/Contents/Info.plist"
echo "Built: $APP"
if [[ "${1:-}" != "--app-only" ]]; then
    NAME="Duplicate-Finder-2.0.0-arm64.dmg"
    OUTPUT="$PARENT/Deliverables/$NAME"
    if [[ -e "$OUTPUT" || -L "$OUTPUT" ]]; then
        echo "A release with this name exists. Use --app-only to build a separate copy." >&2
        exit 1
    fi
    "$ROOT/macos/dmg.sh" "$APP" "$DF_STAGE/$NAME"
    "$PY" macos/verify.py "$DF_STAGE/$NAME"
    /bin/cp -n "$DF_STAGE/$NAME" "$OUTPUT"
    /usr/bin/cmp "$DF_STAGE/$NAME" "$OUTPUT"
    echo "Verified: $OUTPUT"
fi
