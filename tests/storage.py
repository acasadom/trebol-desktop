"""Checks that what a page stores just before the window closes is kept:

    python3 tests/storage.py

Runs examples/hello 20 times, each run a process of its own. Each page reads
what the previous run stored in localStorage, stores a new value and asks the
window to close at once. Every run must find the previous run's value: the
host waits for the browser to write the page's storage before the window is
gone. Exits 0 when all pass, 1 otherwise.
"""

import json
import os
import subprocess
import sys
import threading
import uuid

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
HELLO = os.path.join(ROOT, "examples", "hello")
RUNS = 20

PAGE = r"""
addEventListener('load', () => {
  const before = localStorage.getItem('trebol-storage');
  localStorage.setItem('trebol-storage', VALUE);
  window.__trebol_host('stored', [before]);
});
"""


def one_run(value):
    """The child: opens the window, prints what the page found, exits at once."""
    sys.path.insert(0, os.path.join(ROOT, "python"))
    from trebol_desktop import App

    app = App(HELLO)
    app.init(PAGE.replace("VALUE", json.dumps(value)))
    answer = {}

    @app.expose
    def stored(before):
        answer["before"] = before
        app.quit()

    threading.Timer(20, app.quit).start()
    app.run()
    print(json.dumps(answer), flush=True)
    os._exit(0 if answer else 1)


def run(value):
    r = subprocess.run([sys.executable, os.path.abspath(__file__), value],
                       capture_output=True, text=True, timeout=60)
    try:
        return json.loads(r.stdout)
    except ValueError:
        print(r.stderr, file=sys.stderr)
        return {}


if len(sys.argv) == 2:
    one_run(sys.argv[1])

previous, lost = str(uuid.uuid4()), []
run(previous)
for i in range(RUNS):
    value = str(uuid.uuid4())
    got = run(value)
    if got.get("before") != previous:
        lost.append((i + 1, got))
    previous = value
ok = not lost
print("PASS" if ok else "FAIL", f"a value stored as the window closes is there the next run ({RUNS} runs)",
      "" if ok else f"lost in runs {lost!r}")
sys.exit(0 if ok else 1)
