"""The hello app with its host functions written in Python.

    python3 examples/hello/hello.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from trebol_desktop import App  # noqa: E402

app = App(os.path.dirname(os.path.abspath(__file__)), title="Hello from Python",
          debug=bool(os.environ.get("TREBOL_DEBUG")))


@app.expose
def greet(name, times):
    return " ".join([f"Hello, {name}, from Python {sys.version.split()[0]}!"] * int(times))


if app.url and os.environ.get("TREBOL_DEBUG"):
    print(app.url, flush=True)

app.run()
