"""Checks `trebol-desktop pack` end to end, with no hands:

    python3 tests/packed.py [path/to/trebol-desktop]

Packs examples/hello into each kind of output (a .pack file, a single
executable, and a .app bundle on macOS). Each output's app is opened through
Python (tests/probe.py): its files must be the folder's, byte for byte, at
the origin named after the output, and a missing file must be a 404. Each
executable is then started with TREBOL_DEBUG: it must print the same origin
and keep its window up. Also checks that packing from a packed executable
gives the same file (the old pack is dropped, not stacked), that --from
takes another executable, and that a folder with no app.trb is refused.
Exits 0 when all pass, 1 otherwise. The windows open for a moment (Linux
needs a display).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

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


def probed(app):
    """The answer of tests/probe.py on app (a .pack, or a file with a pack at its end)."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "probe.py"), app, "packed"],
                       capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout)
    except ValueError:
        print(r.stderr, file=sys.stderr)
        return {}


def started(command):
    """Starts command with TREBOL_DEBUG and returns the origin it prints, or
    None when it prints none or ends within two seconds."""
    env = dict(os.environ, TREBOL_DEBUG="1")
    p = subprocess.Popen(command, stderr=subprocess.PIPE, text=True, env=env)
    try:
        url = None
        for line in p.stderr:
            if line.startswith(("trebol://", "https://")):
                url = line.strip()
                break
        try:
            p.wait(2)
            return None
        except subprocess.TimeoutExpired:
            return url
    finally:
        p.kill()
        p.wait()


ORIGIN = "https://hello.trebol" if sys.platform == "win32" else "trebol://hello"


with open(os.path.join(HELLO, "app.trb"), "rb") as f:
    want = f.read().decode("utf-8")
out = tempfile.mkdtemp(prefix="trebol-packed-")
try:
    single = os.path.join(out, "hello" + EXE)
    packed = os.path.join(out, "hello.pack")
    # (what, the output, the file its app is in, the command that shows it)
    outputs = [("single executable", single, single, [single, "ignored-argument"]),
               (".pack file", packed, packed, [exe, packed])]
    if sys.platform == "darwin":
        bundle = os.path.join(out, "Hello.app")
        outputs.append((".app bundle", bundle, os.path.join(bundle, "Contents", "Resources", "app.pack"),
                        [os.path.join(bundle, "Contents", "MacOS", "Hello")]))
    for what, path, app, command in outputs:
        r = pack(HELLO, path, "Hello")
        check(f"pack makes a {what}", r.returncode == 0 and os.path.exists(path), r.stderr)
        a = probed(app)
        check(f"the {what} holds the app's files", a.get("app_status") == 200 and a.get("app") == want,
              a.get("app_status"))
        check(f"the {what} answers 404 for a missing file", a.get("missing") == 404, a.get("missing"))
        check(f"the {what} is at the app's origin", a.get("origin") == ORIGIN, a.get("origin"))
        url = started(command)
        check(f"the {what} starts at the app's origin", url == ORIGIN + "/", url)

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
