#!/bin/sh
# Copies the Trebol browser runtime (trebol.js and its fonts) from a Trebol
# checkout into runtime/, where the host embeds it.
#   tools/sync-runtime.sh [path-to-trebol]   (default: ../trebol)
set -e
here=$(cd "$(dirname "$0")/.." && pwd)
trebol=${1:-$here/../trebol}
(cd "$trebol" && npm run --silent build >/dev/null)
rm -rf "$here/runtime"
mkdir -p "$here/runtime"
cp "$trebol/dist/trebol.js" "$here/runtime/"
cp -R "$trebol/dist/fonts" "$here/runtime/"
echo "runtime synced from $trebol"
