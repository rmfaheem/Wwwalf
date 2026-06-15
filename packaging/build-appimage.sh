#!/usr/bin/env bash
#
# Build a self-contained Wwwalf AppImage using python-appimage.
#
# Requirements: uv, python-appimage (`uv tool install python-appimage`).
# Output: dist/Wwwalf-<arch>.AppImage
#
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
PYVER="${WWWALF_PYTHON_VERSION:-3.13}"

cd "$ROOT"

echo ">> Building wheel"
rm -rf dist build
uv build --wheel
WHEEL="$(ls "$ROOT"/dist/wwwalf-*.whl)"
echo ">> Wheel: $WHEEL"

echo ">> Assembling AppImage metadata"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/Wwwalf"
mkdir -p "$APPDIR"
cp "$HERE/Wwwalf.desktop" "$APPDIR/"
cp "$HERE/wwwalf.svg"     "$APPDIR/"
cp "$HERE/entrypoint.sh"  "$APPDIR/"
# The wheel pulls in PySide6 and evtx as transitive dependencies from PyPI.
printf '%s\n' "$WHEEL" > "$APPDIR/requirements.txt"

echo ">> Running python-appimage (Python $PYVER)"
python-appimage build app -p "$PYVER" "$APPDIR"

mkdir -p "$ROOT/dist"
mv -f "$ROOT"/Wwwalf-*.AppImage "$ROOT/dist/"
echo ">> Done: $(ls "$ROOT"/dist/Wwwalf-*.AppImage)"
