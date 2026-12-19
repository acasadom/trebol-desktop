#!/usr/bin/env python3
"""Build the trebol-desktop wheel from a built native module.

    python3 tools/build_wheel.py --native zig-out/python/_native.abi3.so \
        --plat macosx_11_0_arm64 --out dist

The module uses Python's limited API, so one wheel per platform serves every
Python from 3.10 on (tag cp310-abi3-<plat>). No build backend is needed: a
wheel is a zip with the package and a few metadata files.
"""

import argparse
import base64
import hashlib
import os
import zipfile

NAME = "trebol_desktop"
# one version for the wheel, the npm packages and the release (VERSION at the root)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "VERSION"), encoding="utf-8") as f:
    VERSION = f.read().strip()
SUMMARY = "Trebol Desktop: show a Trebol app in a native window (the system's webview) and answer its calls from Python."
KEYWORDS = "trebol,rebol,desktop,gui,ui,webview,native window,dialect,asgi"
# no licence classifier: License-Expression says it, and the two are not given together
CLASSIFIERS = (
    "Development Status :: 3 - Alpha",
    "Environment :: MacOS X",
    "Environment :: Win32 (MS Windows)",
    "Environment :: X11 Applications",
    "Intended Audience :: Developers",
    "Operating System :: MacOS",
    "Operating System :: Microsoft :: Windows",
    "Operating System :: POSIX :: Linux",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3 :: Only",
    "Topic :: Software Development :: Libraries",
    "Topic :: Software Development :: User Interfaces",
)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PACKAGE = os.path.join(ROOT, "python", "trebol_desktop")
LICENSES = (
    ("LICENSE", "LICENSE"),
    ("vendor/webview/LICENSE", "LICENSE-webview"),
    ("vendor/webview2/LICENSE.txt", "LICENSE-webview2"),
    ("runtime/fonts/OFL.txt", "LICENSE-inter"),
)
PLATFORMS = (
    "macosx_11_0_arm64",
    "macosx_11_0_x86_64",
    "manylinux_2_35_x86_64",
    "manylinux_2_35_aarch64",
    "win_amd64",
    "win_arm64",
)


def host_platform():
    import platform
    import sys

    machine = platform.machine().lower()
    if sys.platform == "darwin":
        return "macosx_11_0_arm64" if machine == "arm64" else "macosx_11_0_x86_64"
    if sys.platform == "win32":
        return "win_arm64" if machine in ("arm64", "aarch64") else "win_amd64"
    return "manylinux_2_35_" + ("aarch64" if machine in ("aarch64", "arm64") else "x86_64")


def digest(data):
    raw = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--native", required=True, help="the built _native.abi3.so / _native.pyd")
    ap.add_argument("--plat", default=None, help="one of: " + ", ".join(PLATFORMS) + " (default: this machine)")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    args = ap.parse_args()
    plat = args.plat or host_platform()
    if plat not in PLATFORMS:
        ap.error("unknown platform " + plat)
    if not os.path.isfile(args.native):
        ap.error("no such native module: " + args.native)
    native_name = "_native.pyd" if plat.startswith("win") else "_native.abi3.so"

    files = {}  # path inside the wheel -> bytes
    for name in sorted(os.listdir(PACKAGE)):
        path = os.path.join(PACKAGE, name)
        if name.endswith((".py", ".js")) and os.path.isfile(path):
            with open(path, "rb") as f:
                files[NAME + "/" + name] = f.read()
    with open(args.native, "rb") as f:
        files[NAME + "/" + native_name] = f.read()

    dist_info = f"{NAME}-{VERSION}.dist-info"
    # the licence of the package and of what is compiled into the native module: the webview library, the WebView2
    # header and the Inter typeface of the Trebol runtime
    for src, name in LICENSES:
        with open(os.path.join(ROOT, src), "rb") as f:
            files[f"{dist_info}/licenses/{name}"] = f.read()
    # the page of the package on PyPI: Python only, not the repository's README, which tells all the bindings
    with open(os.path.join(ROOT, "python", "README.md"), encoding="utf-8") as f:
        readme = f.read()
    files[dist_info + "/METADATA"] = (
        "Metadata-Version: 2.4\n"
        f"Name: trebol-desktop\nVersion: {VERSION}\nSummary: {SUMMARY}\n"
        "License-Expression: Apache-2.0 AND MIT AND BSD-3-Clause AND OFL-1.1\nRequires-Python: >=3.10\n"
        + "".join(f"License-File: {name}\n" for _, name in LICENSES)
        + f"Keywords: {KEYWORDS}\n"
        + "".join(f"Classifier: {c}\n" for c in CLASSIFIERS) +
        "Project-URL: Documentation, https://trebol-lang.com/docs/desktop/01-a-window.html\n"
        "Project-URL: Homepage, https://trebol-lang.com/\n"
        "Project-URL: Source, https://github.com/acasadom/trebol-desktop\n"
        "Description-Content-Type: text/markdown\n\n" + readme
    ).encode()
    tag = f"cp310-abi3-{plat}"
    files[dist_info + "/WHEEL"] = (
        f"Wheel-Version: 1.0\nGenerator: tools/build_wheel.py\nRoot-Is-Purelib: false\nTag: {tag}\n"
    ).encode()
    record = "".join(f"{p},{digest(d)},{len(d)}\n" for p, d in files.items())
    record += f"{dist_info}/RECORD,,\n"
    files[dist_info + "/RECORD"] = record.encode()

    os.makedirs(args.out, exist_ok=True)
    out = os.path.join(args.out, f"{NAME}-{VERSION}-{tag}.whl")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in files.items():
            info = zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0))
            info.external_attr = (0o755 if path.endswith(".so") else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
    print(out)


if __name__ == "__main__":
    main()
