#!/bin/sh
# Packs one platform's executable into the archive a release ships.
#   tools/package.sh <version> <platform> <executable> <out dir>
# The archive holds the executable, examples/, README.md and LICENSE. A
# Windows or macOS platform makes a .zip, the rest a .tar.gz. Platforms are
# named as Node names them (darwin-arm64, linux-x64, win32-x64...).
set -e
version=$1 platform=$2 exe=$3 dest=$4
here=$(cd "$(dirname "$0")/.." && pwd)
name=trebol-desktop-$version-$platform
stage=$(mktemp -d)/$name
mkdir -p "$stage" "$dest"
cp "$exe" "$stage/"
chmod +x "$stage/$(basename "$exe")"
cp -R "$here/examples" "$stage/examples"
cp "$here/README.md" "$here/LICENSE" "$stage/"
dest=$(cd "$dest" && pwd)
case $platform in
  win32*|darwin*) (cd "$(dirname "$stage")" && python3 -m zipfile -c "$dest/$name.zip" "$name") ;;
  *) tar -czf "$dest/$name.tar.gz" -C "$(dirname "$stage")" "$name" ;;
esac
