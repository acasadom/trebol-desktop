"""The hello app with its host functions written in Python, a slow one that
runs in a thread, and a clock ticking in a Python thread that sends the app
an event each second.

    make python && python3 examples/hello/hello.py
"""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from trebol_desktop import App  # noqa: E402

app = App(os.path.dirname(os.path.abspath(__file__)), title="Hello from Python",
          debug=bool(os.environ.get("TREBOL_DEBUG")))


@app.expose
def greet(name, times):
    return " ".join([f"Hello, {name}, from Python {sys.version.split()[0]}!"] * int(times))


@app.expose
def count(upto):
    """Slow on purpose: the clock keeps ticking meanwhile, as every call runs in a thread of its own."""
    for _ in range(int(upto)):
        time.sleep(1)
    return f"Python counted to {upto} in a thread; the window never froze."


def clock():
    while app.emit("time", time.strftime("%H:%M:%S")):
        time.sleep(1)


threading.Thread(target=clock, daemon=True).start()
if os.environ.get("TREBOL_DEBUG"):
    print(app.url, flush=True)

app.run()
