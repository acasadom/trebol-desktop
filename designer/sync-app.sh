#!/bin/sh
# Copies the designer's app (trebol-dev's app/ folder, without its tests and its
# demo marker api/) into trebol_designer/app, where the package ships it.
#   designer/sync-app.sh [path-to-trebol-dev]   (default: the pinned npm version)
set -e
here=$(cd "$(dirname "$0")" && pwd)
version=$(cat "$here/TREBOL_DEV_VERSION")
src=$1
if [ -z "$src" ]; then
  tmp=$(mktemp -d)
  (cd "$tmp" && npm pack --silent "trebol-dev@$version" >/dev/null && tar xzf trebol-dev-*.tgz)
  src=$tmp/package
fi
rm -rf "$here/trebol_designer/app"
mkdir -p "$here/trebol_designer/app"
(cd "$src/app" && find . -type f ! -name '*.test.trb' ! -path './api/*' ! -name '.*' | while read -r f; do
  mkdir -p "$here/trebol_designer/app/$(dirname "$f")"
  cp "$f" "$here/trebol_designer/app/$f"
done)
echo "designer app synced from $src ($(ls "$here/trebol_designer/app" | wc -l | tr -d ' ') files)"
