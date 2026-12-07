"""Show a Trebol app in a native window and answer its calls from Python.

    from trebol_desktop import App

    app = App("examples/hello", title="Hello")

    @app.expose
    def greet(name, times):
        return " ".join([f"Hello, {name}!"] * int(times))

    app.run()

The window is the system's webview, driven by the trebol_desktop shared
library (zig build). In the app, `host: import %desktop.js` and
`host/call "greet" ["Ada" 2]` reach `greet`; the result crosses as JSON, an
exception becomes a Trebol error. Callbacks run on the window's thread, so a
slow one freezes the window until it returns.
"""

import ctypes
import json
import os
import sys
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
_NAMES = {"darwin": "libtrebol_desktop.dylib", "win32": "trebol_desktop.dll"}


def _load(path=None):
    if path is None:
        path = os.environ.get("TREBOL_DESKTOP_LIBRARY")
    if path is None:
        name = _NAMES.get(sys.platform, "libtrebol_desktop.so")
        folder = "bin" if sys.platform == "win32" else "lib"
        path = os.path.join(_HERE, "..", "zig-out", folder, name)
    lib = ctypes.CDLL(path)
    lib.trebol_desktop_open.restype = ctypes.c_void_p
    lib.trebol_desktop_open.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    lib.trebol_desktop_bind.argtypes = [ctypes.c_void_p, _CALLBACK, ctypes.c_void_p]
    lib.trebol_desktop_return.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p]
    lib.trebol_desktop_init.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.trebol_desktop_eval.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.trebol_desktop_run.argtypes = [ctypes.c_void_p]
    lib.trebol_desktop_terminate.argtypes = [ctypes.c_void_p]
    lib.trebol_desktop_close.argtypes = [ctypes.c_void_p]
    lib.trebol_desktop_url.restype = ctypes.c_char_p
    lib.trebol_desktop_url.argtypes = [ctypes.c_void_p]
    return lib


_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p)


class App:
    def __init__(self, folder, title="Trebol", width=960, height=680, debug=False, library=None):
        self._lib = _load(library)
        self._functions = {}
        self._handle = self._lib.trebol_desktop_open(
            os.fsencode(folder), title.encode(), width, height, int(debug))
        if not self._handle:
            raise RuntimeError(f"cannot open the app in {folder}")
        self._callback = _CALLBACK(self._dispatch)  # kept alive with the app
        self._lib.trebol_desktop_bind(self._handle, self._callback, None)

    def expose(self, fn=None, *, name=None):
        """Makes fn callable from the app as host/call "name" [args]."""
        def register(f):
            self._functions[name or f.__name__.replace("_", "-")] = f
            return f
        return register(fn) if fn is not None else register

    @property
    def url(self):
        """The loopback address the window shows (for debugging)."""
        return self._lib.trebol_desktop_url(self._handle).decode()

    def run(self):
        """Shows the window; returns when it closes."""
        self._lib.trebol_desktop_run(self._handle)
        self._lib.trebol_desktop_close(self._handle)

    def init(self, js):
        """Runs js in every page the window loads, before the page's scripts."""
        self._lib.trebol_desktop_init(self._handle, js.encode())

    def eval(self, js):
        """Runs js in the page now (from the window's thread)."""
        self._lib.trebol_desktop_eval(self._handle, js.encode())

    def quit(self):
        self._lib.trebol_desktop_terminate(self._handle)

    def _dispatch(self, call_id, request, _arg):
        try:
            name, args = json.loads(request)
            fn = self._functions.get(name)
            if fn is None:
                raise LookupError(f"no host function named {name}")
            status, result = 0, json.dumps(fn(*args))
        except Exception as e:  # the app sees it as an error
            traceback.print_exc()
            status, result = 1, json.dumps(f"{type(e).__name__}: {e}")
        self._lib.trebol_desktop_return(self._handle, call_id, status, result.encode())
