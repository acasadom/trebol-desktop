"""Show a Trebol app in a native window and answer its calls from Python.

    from trebol_desktop import App

    app = App("examples/hello", title="Hello")

    @app.expose
    def greet(name, times):
        return " ".join([f"Hello, {name}!"] * int(times))

    app.run()

The app is a folder holding app.trb and whatever it loads, or that folder
packed into one file (`trebol-desktop pack examples/hello hello.pack`); the
title defaults to the one given when packing, else "Trebol".

The window is the system's webview, inside this Python process: the native
module (`trebol_desktop._native`, built from python/native/ with `make
python`) opens it, and no network carries the app's data. In the app,
`host: import %desktop.js` and `host/call "greet" ["Ada" 2]` reach `greet`;
an exception becomes a Trebol error. Values convert as JSON would: None,
bool, int, float, str, list, tuple and dict (str keys).

Calls run on the window's thread, holding the GIL, so a slow one freezes the
window until it returns. A function exposed with thread=True runs in a thread
of its own instead, and the window stays free while it works; the app waits
for its answer as for any other:

    @app.expose(thread=True)
    def report(year):
        return build_the_report(year)  # seconds of work

Other Python threads run while the window is up, and any of them can send
the app an event:

    app.emit("tick", {"time": "12:00"})

which the app waits for with `host/next`, as #(name: "tick" data: #(time: "12:00")).
"""

import importlib.machinery
import importlib.util
import os
import sys
import threading

__all__ = ["App"]


def _load():
    try:
        from . import _native  # an installed package ships it next to this file

        return _native
    except ImportError as err:
        first = err
    # A source checkout: `make python` puts it in zig-out/python;
    # TREBOL_DESKTOP_NATIVE names another build.
    path = os.environ.get("TREBOL_DESKTOP_NATIVE")
    if path is None:
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
        name = "_native.pyd" if sys.platform == "win32" else "_native.abi3.so"
        path = os.path.join(root, "zig-out", "python", name)
    if not os.path.isfile(path):
        raise ImportError(
            "trebol_desktop's native module is missing: build it with `make python`"
        ) from first
    loader = importlib.machinery.ExtensionFileLoader("trebol_desktop._native", path)
    spec = importlib.util.spec_from_file_location("trebol_desktop._native", path, loader=loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


_native = _load()


class App:
    def __init__(self, path, title=None, width=960, height=680, debug=False, asgi=None, server=None):
        """path is the app's folder or a .pack file made from it.

        asgi is an ASGI app (FastAPI, Starlette, Django, or any callable of
        scope, receive and send) that answers the page's requests to its own
        origin, in this process: no port is opened. A GET for a file of the
        app is the file; any other request goes to the ASGI app. Flask and
        other WSGI apps go through a2wsgi.WSGIMiddleware first.

        server is the address (http:// or https://) of a remote server: the
        page's requests to its own origin go there, except for files of the
        app. The server must allow the app's origin (CORS). It cannot be
        given together with asgi."""
        if server is not None and asgi is not None:
            raise ValueError("an app has an asgi app or a remote server, not both")
        self._functions = {}
        self._bridge = None
        self._app = _native.open(os.fspath(path), title or "", width, height, bool(debug), self._call)
        if asgi is not None:
            self._asgi = asgi
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "shim.js"), encoding="utf-8") as f:
                self.init(f.read())
        if server is not None:
            if not isinstance(server, str) or not server.startswith(("http://", "https://")) \
                    or any(c <= " " or c in "\"\\<>\x7f" for c in server):
                raise ValueError("server takes an http:// or https:// address")
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.js"), encoding="utf-8") as f:
                self.init('window.__trebol_server = "%s";\n%s' % (server, f.read()))

    def expose(self, fn=None, *, name=None, thread=False):
        """Makes fn callable from the app as host/call "name" [args]
        (its Python name with - for _, unless name says otherwise).

        With thread=True each call runs fn in a new daemon thread, so a slow
        fn leaves the window free; without it fn runs on the window's thread,
        which suits quick functions and keeps calls in order."""
        def register(f):
            self._functions[name or f.__name__.replace("_", "-")] = (f, thread)
            return f
        return register(fn) if fn is not None else register

    @property
    def url(self):
        """The app's origin, which the window shows: trebol://<name>/, or
        https://<name>.trebol/ on Windows (for debugging)."""
        return _native.url(self._app)

    def run(self):
        """Shows the window; returns when it closes."""
        if getattr(self, "_asgi", None) is not None:
            from .asgi import Bridge
            self._bridge = Bridge(
                self._asgi, _native.url(self._app).split("//", 1)[1].rstrip("/"),
                lambda call, ok, value: _native.answer(self._app, call, ok, value),
                lambda name, data: _native.emit(self._app, name, data))
        try:
            _native.run(self._app)
        finally:
            if self._bridge is not None:
                self._bridge.close()
            _native.close(self._app)

    def emit(self, name, data=None):
        """Sends the app an event, from any thread; it gets it from host/next.
        False when the window is already gone."""
        return _native.emit(self._app, name, data)

    def init(self, js):
        """Runs js in every page the window loads, before the page's scripts."""
        _native.init(self._app, js)

    def eval(self, js):
        """Runs js in the page, from any thread. False when the window is gone."""
        return _native.post(self._app, js)

    def quit(self):
        """Closes the window (run returns), from any thread."""
        _native.quit(self._app)

    def _call(self, id, name, args):
        if name == "__asgi" and self._bridge is not None:
            self._bridge.request(id, args[0])
            return _native.pending
        if name == "__asgi-cancel" and self._bridge is not None:
            self._bridge.cancel(args[0])
            return None
        if name == "__ws-open" and self._bridge is not None:
            self._bridge.ws_open(id, args[0])
            return _native.pending
        if name == "__ws-send" and self._bridge is not None:
            self._bridge.ws_send(*args)
            return None
        if name == "__ws-close" and self._bridge is not None:
            self._bridge.ws_close(args[0], args[1])
            return None
        fn, threaded = self._functions.get(name, (None, False))
        if fn is None:
            raise LookupError(f"no host function named {name}")
        if not threaded:
            return fn(*args)
        threading.Thread(target=self._work, args=(id, fn, args), daemon=True).start()
        return _native.pending

    def _work(self, id, fn, args):
        try:
            value = fn(*args)
        except BaseException as e:  # the app gets it as a Trebol error
            _native.answer(self._app, id, False, e)
        else:
            _native.answer(self._app, id, True, value)
