#!/bin/sh
# Builds the host and the Python module for Linux and runs the unit tests, tests/smoke.py (on the
# folder and on a .pack), tests/origin.py, tests/download.py and tests/packed.py in a container with
# WebKitGTK and a virtual display, for the machine's own architecture.
# Needs Docker. Output in zig-out-linux/.
#   tools/linux/check.sh
set -e
here=$(cd "$(dirname "$0")/../.." && pwd)
tag=trebol-desktop-linux
docker build -q -t "$tag" "$here/tools/linux" >/dev/null
docker run --rm -v "$here":/src \
  -e ZIG_GLOBAL_CACHE_DIR=/tmp/zg -e ZIG_LOCAL_CACHE_DIR=/tmp/zc \
  -e TREBOL_DESKTOP_NATIVE=/src/zig-out-linux/python/_native.abi3.so \
  "$tag" bash -c '
    set -o pipefail
    include=$(python3 -c "import sysconfig; print(sysconfig.get_paths()[\"include\"])") &&
    zig build -Doptimize=ReleaseSmall --prefix /src/zig-out-linux &&
    zig build python -Doptimize=ReleaseSmall -Dpython-include="$include" --prefix /src/zig-out-linux &&
    ls -l /src/zig-out-linux/bin /src/zig-out-linux/python &&
    zig build test &&
    /src/zig-out-linux/bin/trebol-desktop pack examples/hello /src/zig-out-linux/hello.pack &&
    timeout 300 dbus-run-session -- xvfb-run -a -s "-screen 0 1280x800x24" sh -c "
      python3 tests/smoke.py &&
      TREBOL_SMOKE_APP=/src/zig-out-linux/hello.pack python3 tests/smoke.py &&
      python3 tests/origin.py &&
      python3 tests/download.py &&
      python3 tests/packed.py /src/zig-out-linux/bin/trebol-desktop" 2>&1 |
      grep -v -e "DRI3" -e "AT-SPI"'
