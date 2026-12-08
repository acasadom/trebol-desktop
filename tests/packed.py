"""Checks `trebol-desktop pack` end to end, with no hands:

    python3 tests/packed.py [path/to/trebol-desktop]

Packs examples/hello into each kind of output (a .pack file, a single
executable, and a .app bundle on macOS), starts each with TREBOL_DEBUG so it
prints the address its window shows, and fetches the app's files from that
address: they must be the folder's, byte for byte, and a missing file must
be a 404. Also checks that packing from a packed executable gives the same
file (the old pack is dropped, not stacked), that --from takes another
executable, and that a folder with no app.trb is refused. Exits 0 when all
pass, 1 otherwise. The windows open for a moment (Linux needs a display).
"""

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HELLO = os.path.join(ROOT, "examples", "hello")
EXE = ".exe" if sys.platform == "win32" else ""
exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "zig-out", "bin", "trebol-desktop" + EXE)
checks = []


def check(what, ok, got=""):
    checks.append(ok)
    print("PASS" if ok else "FAIL", what, "" if ok else repr(got))


def pack(*args, using=exe):
    return subprocess.run([using, "pack", *args], capture_output=True, text=True, timeout=60)


def served(command):
    """Starts command with TREBOL_DEBUG, reads the address it prints, and
    returns (app.trb as served, status of a missing file)."""
    env = dict(os.environ, TREBOL_DEBUG="1")
    p = subprocess.Popen(command, stderr=subprocess.PIPE, text=True, env=env)
    try:
        url = ""
        for line in p.stderr:
            if line.startswith("http://"):
                url = line.strip()
                break
        if not url:
            return None, None
        with urllib.request.urlopen(url + "app.trb", timeout=10) as r:
            body = r.read()
        try:
            urllib.request.urlopen(url + "no-such-file", timeout=10)
            missing = 200
        except urllib.error.HTTPError as e:
            missing = e.code
        return body, missing
    finally:
        p.kill()
        p.wait()


with open(os.path.join(HELLO, "app.trb"), "rb") as f:
    want = f.read()
out = tempfile.mkdtemp(prefix="trebol-packed-")
try:
    single = os.path.join(out, "hello" + EXE)
    packed = os.path.join(out, "hello.pack")
    outputs = [("single executable", single, [single, "ignored-argument"]),
               (".pack file", packed, [exe, packed])]
    if sys.platform == "darwin":
        bundle = os.path.join(out, "Hello.app")
        outputs.append((".app bundle", bundle, [os.path.join(bundle, "Contents", "MacOS", "Hello")]))
    for what, path, command in outputs:
        r = pack(HELLO, path, "Hello")
        check(f"pack makes a {what}", r.returncode == 0 and os.path.exists(path), r.stderr)
        body, missing = served(command)
        check(f"the {what} serves the app's files", body == want, body)
        check(f"the {what} answers 404 for a missing file", missing == 404, missing)

    again = os.path.join(out, "again" + EXE)
    r = pack(HELLO, again, "Hello", using=single)
    with open(single, "rb") as a, open(again, "rb") as b:
        check("packing from a packed executable drops its old pack", r.returncode == 0 and a.read() == b.read(), r.stderr)
    other = os.path.join(out, "other" + EXE)
    r = pack(HELLO, other, "Hello", "--from", exe)
    with open(single, "rb") as a, open(other, "rb") as b:
        check("--from takes another executable", r.returncode == 0 and a.read() == b.read(), r.stderr)
    r = pack(os.path.join(ROOT, "src"), os.path.join(out, "x.pack"))
    check("a folder with no app.trb is refused", r.returncode == 1 and "has no app.trb" in r.stderr, r.stderr)
finally:
    shutil.rmtree(out, ignore_errors=True)
sys.exit(0 if all(checks) else 1)
