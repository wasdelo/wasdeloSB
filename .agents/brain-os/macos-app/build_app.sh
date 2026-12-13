#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BRAIN_OS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DEFAULT_ICON="$BRAIN_OS_DIR/static/logo-w-brain.png"
ICON_PATH="$DEFAULT_ICON"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --icon)
      ICON_PATH="${2:-}"
      shift 2
      ;;
    *)
      echo "Uso: $(basename "$0") [--icon <path>]" >&2
      exit 2
      ;;
  esac
done

if [[ ! -f "$ICON_PATH" ]]; then
  echo "Icona non trovata: $ICON_PATH" >&2
  exit 1
fi

BUILD_DIR="$SCRIPT_DIR/build"
APP_BUNDLE="$BUILD_DIR/wasdelo brain OS.app"
CONTENTS_DIR="$APP_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RES_DIR="$CONTENTS_DIR/Resources"
ICONSET_DIR="$BUILD_DIR/AppIcon.iconset"
MAKE_ICON_BIN="$BUILD_DIR/make_icon"

rm -rf "$APP_BUNDLE" "$ICONSET_DIR" "$MAKE_ICON_BIN"
mkdir -p "$MACOS_DIR" "$RES_DIR" "$ICONSET_DIR"

echo "1/4 Generazione icona AppIcon.icns..."
clang -O2 -fobjc-arc -framework Cocoa "$SCRIPT_DIR/make_icon.m" -o "$MAKE_ICON_BIN"
"$MAKE_ICON_BIN" "$ICON_PATH" "$ICONSET_DIR"

PYTHON_BIN="$HOME/.local/bin/python3"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="python3"
"$PYTHON_BIN" - "$ICONSET_DIR" "$RES_DIR/AppIcon.icns" <<'PYEOF'
import pathlib, struct, sys

iconset_dir = pathlib.Path(sys.argv[1])
out_icns = pathlib.Path(sys.argv[2])
mapping = [
    ("icp4", "icon_16x16.png"),
    ("ic11", "icon_16x16@2x.png"),
    ("icp5", "icon_32x32.png"),
    ("ic12", "icon_32x32@2x.png"),
    ("ic07", "icon_128x128.png"),
    ("ic13", "icon_128x128@2x.png"),
    ("ic08", "icon_256x256.png"),
    ("ic14", "icon_256x256@2x.png"),
    ("ic09", "icon_512x512.png"),
    ("ic10", "icon_512x512@2x.png"),
]
chunks = bytearray()
for ostype, filename in mapping:
    data = (iconset_dir / filename).read_bytes()
    chunks.extend(ostype.encode("ascii"))
    chunks.extend(struct.pack(">I", 8 + len(data)))
    chunks.extend(data)
out_icns.write_bytes(b"icns" + struct.pack(">I", 8 + len(chunks)) + bytes(chunks))
PYEOF

echo "2/4 Compilazione binario nativo..."
clang -O2 -fobjc-arc \
  -target arm64-apple-macosx14.0 \
  -framework Cocoa \
  -framework WebKit \
  -framework AVFoundation \
  "$SCRIPT_DIR/main.m" \
  -o "$MACOS_DIR/wasdelo-brain-os"

echo "3/4 Configurazione Info.plist..."
cp "$SCRIPT_DIR/Info.plist" "$CONTENTS_DIR/Info.plist"
chmod +x "$MACOS_DIR/wasdelo-brain-os"

echo "4/4 Firma ad-hoc bundle..."
codesign --force --deep --sign - "$APP_BUNDLE"

echo "Build completata: $APP_BUNDLE"
