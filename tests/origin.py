"""Checks the app's origin, with no hands:

    python3 tests/origin.py

The window shows the app at an origin of its own (trebol://hello/ on macOS
and Linux, https://hello.trebol/ on Windows) that the host answers with no
server. The page must be a secure context, fetch app.trb byte for byte, get
a 404 for a missing file, and find in localStorage what the previous run
stored: the origin is the same every run. A copy of the app under another
name must not see it: two apps opened from one program keep apart. Each run
is a process of its own (tests/probe.py). Exits 0 when all pass, 1 otherwise.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HELLO = os.path.join(ROOT, "examples", "hello")
checks = []


def check(what, ok, got=""):
    checks.append(ok)
    print("PASS" if ok else "FAIL", what, "" if ok else repr(got))


def probe(app, value):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "probe.py"), app, value],
                       capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout)
    except ValueError:
        print(r.stderr, file=sys.stderr)
        return {}


def origin(name):
    return f"https://{name}.trebol" if sys.platform == "win32" else f"trebol://{name}"


with open(os.path.join(HELLO, "app.trb"), "rb") as f:
    want = f.read().decode("utf-8")
first, second = str(uuid.uuid4()), str(uuid.uuid4())
a = probe(HELLO, first)
check("the origin is the app's own", a.get("origin") == origin("hello"), a.get("origin"))
check("the page is a secure context", a.get("secure") is True and a.get("subtle") is True, a)
check("app.trb comes byte for byte", a.get("app_status") == 200 and a.get("app") == want, a.get("app_status"))
check("a missing file is a 404", a.get("missing") == 404, a.get("missing"))
b = probe(HELLO, second)
check("localStorage outlives the run", b.get("stored") == first, b)

out = tempfile.mkdtemp(prefix="trebol-origin-")
try:
    other = os.path.join(out, "Other App")
    shutil.copytree(HELLO, other)
    c = probe(other, "x")
    check("another app has another origin", c.get("origin") == origin("other-app"), c.get("origin"))
    check("another app does not see the first one's storage", c.get("stored") in (None, "x"), c)
finally:
    shutil.rmtree(out, ignore_errors=True)
sys.exit(0 if all(checks) else 1)
