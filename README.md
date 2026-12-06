# trebol-desktop

A native window for Trebol apps, with no browser and no bundled engine. The
window holds the system's own webview (WKWebView on macOS, WebView2 on
Windows, WebKitGTK on Linux) through [webview/webview](https://github.com/webview/webview);
Trebol runs inside it as the same JavaScript runtime the web uses. The host is
written in Zig and does three things: opens the window, serves the app's files
on a private loopback address, and carries calls between the app and the host.

Status: prototype. Checked on macOS only.

## Build

    tools/sync-runtime.sh          # copies trebol.js and fonts from ../trebol
    zig build -Doptimize=ReleaseSmall

This gives `zig-out/bin/trebol-desktop` and `zig-out/lib/libtrebol_desktop.dylib`
(`.so` on Linux, `.dll` on Windows), about 1.5 MB each with Trebol and its fonts inside.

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
Python on screen.

## Debugging

`TREBOL_DEBUG=1` turns on the webview's developer tools. Errors in the page
are printed on the host's stderr as `[app] ...`.
