# trebol-desktop

A native window for Trebol apps, with no browser and no bundled engine. The
window holds the system's own webview (WKWebView on macOS, WebView2 on
Windows, WebKitGTK on Linux) through [webview/webview](https://github.com/webview/webview);
Trebol runs inside it as the same JavaScript runtime the web uses. The host is
written in Zig and does three things: opens the window, serves the app's files
on a private loopback address, and carries calls between the app and the host.

Status: prototype. The smoke check passes on macOS (arm64), Linux (arm64 and
x86_64, WebKitGTK 4.1) and Windows (x86_64, WebView2). Windows on arm64 builds
but has not run. CI runs the check on Linux and Windows.

## Build

    tools/sync-runtime.sh          # copies trebol.js and fonts from ../trebol
    zig build -Doptimize=ReleaseSmall

This gives `zig-out/bin/trebol-desktop` and `zig-out/lib/libtrebol_desktop.dylib`
(`.so` on Linux, `.dll` on Windows), about 1.5 MB each with Trebol and its fonts inside.

On Linux the build needs the GTK 3 and WebKitGTK 4.1 development packages
(`libgtk-3-dev libwebkit2gtk-4.1-dev` on Debian and Ubuntu). Windows builds
from any machine, since Zig cross-compiles and the WebView2 header is in
`vendor/webview2`:

    zig build -Dtarget=x86_64-windows-gnu -Doptimize=ReleaseSmall --prefix zig-out-windows

It gives `trebol-desktop.exe` and `trebol_desktop.dll`, about 1.7 MB each. They
need the WebView2 runtime, which Windows 10 and 11 already have.

## A Trebol app

A folder with `app.trb`:

    zig-out/bin/trebol-desktop examples/hello "Hello"

The app talks to remote servers with Trebol's own http and websocket words,
as it does in a browser.

## Host functions in Python

```python
from trebol_desktop import App      # python/trebol_desktop.py, ctypes only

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

Arguments and results cross as JSON; a Python exception is a Trebol error.
Callbacks run on the window's thread, so a slow one freezes the window.

## Check

    python3 tests/smoke.py

Fills the hello form from an injected script and waits for the answer from
Python on screen. `TREBOL_DESKTOP_LIBRARY` points it at another build of the
library.

    tools/linux/check.sh

Builds the host for Linux and runs the same check in a Docker container with
WebKitGTK and a virtual display, so a Mac or Windows machine can check Linux.

## Debugging

`TREBOL_DEBUG=1` turns on the webview's developer tools. Errors in the page
are printed on the host's stderr as `[app] ...`.
