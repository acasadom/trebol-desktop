# trebol-desktop

A native window for Trebol apps, with no browser and no bundled engine. The
window holds the system's own webview (WKWebView on macOS, WebView2 on
Windows, WebKitGTK on Linux) through [webview/webview](https://github.com/webview/webview);
Trebol runs inside it as the same JavaScript runtime the web uses. The host is
written in Zig and does three things: opens the window, serves the app's files
on a private loopback address, and carries calls and events between the app
and the host. Python embeds it as an extension module, so the window lives
inside the Python process and the app's data crosses as function calls, never
over the network.

Status: prototype. The smoke check passes on macOS (arm64), Linux (arm64 and
x86_64, WebKitGTK 4.1) and Windows (x86_64, WebView2). Windows on arm64 builds
but has not run. CI runs the check on Linux and Windows.

## Build

    tools/sync-runtime.sh          # copies trebol.js and fonts from ../trebol
    make build                     # zig-out/bin/trebol-desktop
    make python                    # zig-out/python/_native.abi3.so (.pyd on Windows)

Each is about 1.5 MB with Trebol and its fonts inside. The Python module uses
the limited API of Python 3.10 (abi3): one build serves every later version.
`make python PYTHON=python3.12` picks the Python whose headers it builds
against; on Windows it also links that Python's `python3.lib`.

On Linux the build needs the GTK 3 and WebKitGTK 4.1 development packages
(`libgtk-3-dev libwebkit2gtk-4.1-dev` on Debian and Ubuntu). Windows builds
from any machine, since Zig cross-compiles and the WebView2 header is in
`vendor/webview2`:

    zig build -Dtarget=x86_64-windows-gnu -Doptimize=ReleaseSmall --prefix zig-out-windows

It gives `trebol-desktop.exe`, about 1.7 MB. It needs the WebView2 runtime,
which Windows 10 and 11 already have. The Python module for Windows needs a
Windows Python's `libs` folder (`-Dpython-libs=...`), so it is built on Windows.

## A Trebol app

A folder with `app.trb`:

    zig-out/bin/trebol-desktop examples/hello "Hello"

The app talks to remote servers with Trebol's own http and websocket words,
as it does in a browser.

## Host functions in Python

```python
from trebol_desktop import App      # python/trebol_desktop/, on the native module

app = App("examples/hello", title="Hello")

@app.expose
def greet(name, times):
    return " ".join([f"Hello, {name}!"] * int(times))

app.run()
```

In the app:

```
host: import %desktop.js
reply: host/call "greet" ["Ada" 2]
```

Values convert in Zig, with no JSON step in Python: None, bool, int, float,
str, list, tuple and dict (str keys) go both ways; anything else is a
`TypeError`. A Python exception is a Trebol error, its traceback printed on
stderr. Calls run on the window's thread holding the GIL, so a slow one
freezes the window; while the window is up the GIL is free, and other Python
threads run.

A slow function goes to a thread of its own with `thread=True`. The window
stays free while it works, and the app waits for its answer as for any other:

```python
@app.expose(thread=True)
def report(year):
    return build_the_report(year)    # seconds of work; the window still answers
```

Each call gets a new daemon thread, so calls to it may finish in any order.
Without `thread=True` calls run one after another on the window's thread,
which suits quick functions that touch shared state.

## Events from Python

Any Python thread can send the app an event:

```python
app.emit("time", time.strftime("%H:%M:%S"))   # False once the window is gone
```

The app waits for events with `host/next`, which gives each as a map; a
task waiting on it sleeps, with no polling:

```
spawn [
    forever [
        event: host/next
        if event/name = "time" [clock/text: event/data]
    ]
]
```

Events sent before the page is up wait in the host, and events the app has not
asked for yet wait in the page, in order; none is lost. With several tasks
waiting, each event goes to one of them. `app.eval(js)` runs JavaScript in the
page, also from any thread. `examples/hello` shows a clock ticking in a Python
thread.

## Check

    make smoke

Fills the hello form from an injected script and waits for the answer from
Python on screen; then checks an event sent before the window opened and one
sent from a thread, values both ways, the errors a call ends in (their
tracebacks on stderr are expected), and that a slow call in a thread leaves
the window free: a quick call and an event finish before it. `TREBOL_DESKTOP_NATIVE` points it at
another build of the module.

    tools/linux/check.sh

Builds the host and the module for Linux and runs the same check in a Docker container with
WebKitGTK and a virtual display, so a Mac or Windows machine can check Linux.

## Debugging

`TREBOL_DEBUG=1` turns on the webview's developer tools. Errors in the page
are printed on the host's stderr as `[app] ...`.
