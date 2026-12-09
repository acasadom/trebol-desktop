#!/bin/sh
# Packs a build into the archive a release ships.
#   tools/package.sh <version> <platform> <zig-out dir> <out dir>
# The archive holds bin/ (the executable), python/trebol_desktop/ (the package
# with its native module) and examples/. A platform that starts with "windows"
# makes a .zip (python -m zipfile: Git Bash has no zip), "macos" a .zip, the rest a .tar.gz.
set -e
version=$1 platform=$2 out=$3 dest=$4
here=$(cd "$(dirname "$0")/.." && pwd)
name=trebol-desktop-$version-$platform
stage=$(mktemp -d)/$name
mkdir -p "$stage/bin" "$stage/python" "$dest"
cp "$out"/bin/trebol-desktop* "$stage/bin/"
cp -R "$here/python/trebol_desktop" "$stage/python/"
rm -rf "$stage/python/trebol_desktop/__pycache__"
cp "$out"/python/_native* "$stage/python/trebol_desktop/"
cp -R "$here/examples" "$stage/examples"
cp "$here/README.md" "$stage/"
dest=$(cd "$dest" && pwd)
case $platform in
  windows*) (cd "$(dirname "$stage")" && python -m zipfile -c "$dest/$name.zip" "$name") ;;
  macos*) (cd "$(dirname "$stage")" && zip -qr "$dest/$name.zip" "$name") ;;
  *) tar -czf "$dest/$name.tar.gz" -C "$(dirname "$stage")" "$name" ;;
esac
ls -l "$dest"
