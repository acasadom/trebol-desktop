# trebol-desktop

A native window for Trebol apps, with no browser and no bundled engine. The
window holds the system's own webview (WKWebView on macOS, WebView2 on
Windows, WebKitGTK on Linux) through [webview/webview](https://github.com/webview/webview);
Trebol runs inside it as the same JavaScript runtime the web uses. The host is
written in Zig and does three things: opens the window, gives the webview the
app's files itself, at an origin of the app's own (no server, no port), and
carries calls and events between the app and the host. Python embeds it as an extension module, so the window lives
inside the Python process and the app's data crosses as function calls, never
over the network.

Status: prototype. The smoke check passes on macOS (arm64), Linux (arm64 and
x86_64, WebKitGTK 4.1) and Windows (x86_64, WebView2). CI runs the check on Linux and Windows.

## Build

    tools/sync-runtime.sh          # copies trebol.js and fonts from ../trebol
                                   # (CI uses the tag in TREBOL_VERSION)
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

## The app's origin

The window shows the app at `trebol://<name>/` on macOS and Linux, and at
`https://<name>.trebol/` on Windows, where WebView2 lets a host answer only
for http and https (no DNS knows the name: the host answers before any
network). `<name>` is the app's file name without its extension, in lower
case with `-` for anything but letters and digits: `examples/hello`,
`hello.pack`, `hello.exe` and `Hello.app` are all `hello`, and `My Notes` is
`my-notes`.

The origin is the same every run, so what the app stores in the page
(`localStorage`, IndexedDB, Trebol's grid column widths) is there the next
time. Apps with other names keep apart, even when one Python program opens
them. The same app opened twice shares its storage, as two tabs of a site do.
Renaming the app's file moves it to a new, empty origin. The page is a secure
context (`crypto.subtle` works) and talks to remote servers as any page
does: they see its origin and must allow it (CORS). Being secure, it may not
fetch plain `http://` from other machines, as no https page may (mixed
content); `https://`, and `http://` to this machine (`localhost`,
`127.0.0.1`), work.

No port is opened: nothing outside the window can reach the app's files.

## One file

`pack` makes the folder one file. What it makes depends on the output's name:

    trebol-desktop pack examples/hello Hello.app "Hello"   # macOS application bundle
    trebol-desktop pack examples/hello hello "Hello"       # one executable (hello.exe on Windows)
    trebol-desktop pack examples/hello hello.pack "Hello"  # the app alone

- `Name.app` is a macOS bundle: the executable in `Contents/MacOS`, the app in
  `Contents/Resources/app.pack`. It opens from the Finder and can be signed
  (`codesign -s ...`) and notarized like any Mac app.
- Any other name is a copy of the executable with the app at its end: one file
  that shows the app, whatever its arguments. This is the way on Linux and
  Windows. On macOS it runs, but it cannot be signed (codesign refuses a file
  with bytes after the program), so make a `.app` there. On Windows, a file
  signed after packing should still work: the host looks for the app before the
  certificate table, as the PE format places it (not yet tried with a real
  certificate).
- `name.pack` is the app alone: `trebol-desktop hello.pack`, or
  `App("hello.pack")` in Python, which then needs no folder next to it.

The title is the window's title (and the bundle's name); without it the window
says "Trebol". Hidden files and folders (`.git`, `.DS_Store`) stay out of the
pack. `--from <executable>` packs with another build of trebol-desktop, such
as the Windows one, to make a Windows app on a Mac:

    trebol-desktop pack examples/hello hello.exe "Hello" --from zig-out-windows/bin/trebol-desktop.exe

Packing again from a packed executable replaces its app; it never stacks two.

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

The app listens with `host/on`, which registers a function for the events of
one name; it gets the event's data, and every handler of that name gets every
such event. `host/on` gives a number, and `host/off` with it stops the handler:

```
id: host/on "time" func [data] [clock/text: data]
host/off id
```

A task can also wait for events with `host/next`, which gives each as a map
(`#(name: .. data: ..)`); a task waiting on it sleeps, with no polling:

```
spawn [
    forever [
        event: host/next
        if event/name = "note" [note/text: event/data]
    ]
]
```

Events sent before the page is up wait in the host, and events nobody wants
yet wait in the page, in order; none is lost. An event waits until a handler
for its name registers (it gets the waiting ones first) or a `host/next` asks
for it. A name that has handlers goes to them and never to `host/next`; with
several tasks waiting in `host/next`, each event goes to one of them.
`app.eval(js)` runs JavaScript in the
page, also from any thread. `examples/hello` shows a clock ticking in a Python
thread (`host/on`) and a note (`host/next`).

## A Python server in the same process

    app = App("ui/", asgi=fastapi_app)

`asgi` is any ASGI app: FastAPI, Starlette, Django (ASGI), or a bare
`async def app(scope, receive, send)`. Flask and other WSGI apps go through
`a2wsgi.WSGIMiddleware` first. The page's requests to its own origin are
answered by that app, inside this process, with no port and no socket: nothing
else on the machine can reach the API. In the Trebol app nothing changes: a
`fetch /api/orders` is the same call as against a server.

- A GET for a file of the app is that file; any other request goes to the app.
- `fetch`, `XMLHttpRequest` (Trebol uses it when `progress` is given) and
  `WebSocket` are covered. Upload progress is reported once, when the body has
  been handed to the app. Streaming responses (server-sent events) arrive as the
  app writes them; aborting a request tells the app (`http.disconnect`).
- The app runs on an event loop of its own, in a thread; lifespan startup and
  shutdown run with the window.
- Cookies the server sets live in a jar of the app's own: the page never sees
  them (as with `HttpOnly`) and they go back on each later request.
- Other origins are left to the webview.
- Pictures, videos, posters, captions and backdrops from the app (`image %api/photo.png`) load too: Trebol
  hands each address to the shim, which shows an API answer from a `blob:` URL (kept until the window
  closes). A video from the API is downloaded whole before it plays, since the browser cannot ask the app for
  a byte range. Links (`link`) are navigation, not assets.

`tests/asgi.py` checks all of it against a hand-written ASGI app.

## A remote server

An app that talks to a server somewhere else runs as its client:

    trebol-desktop app/ --server https://api.example.com
    App("app/", server="https://api.example.com").run()

The page's requests to its own origin (`fetch`, `XMLHttpRequest`, `WebSocket`, and the addresses of pictures,
videos and backdrops) go to that address, with the path kept: `/api/x` is `https://api.example.com/api/x`
(a path in the address is put in front). A GET or HEAD for a file of the app is still the file. A packed app
takes `--server` too, and `asgi=` and `server=` cannot be given together.

The browser does the request, so the server must allow the app's origin (`trebol://<name>`, or
`https://<name>.trebol` on Windows) with CORS: `Access-Control-Allow-Origin` and, for a request with a header
such as `Authorization`, the preflight answer. Cookies of the server are not kept for an origin that is not the
server's (WebKit blocks them): authenticate with a header. An `XMLHttpRequest` GET of a file of the app that
was not fetched before goes to the server. `tests/server.py` checks all of it.

## Saving files

Trebol's `download` works in the window: the system asks where the file goes
(a save panel on macOS, a dialog on Linux; WebView2 uses its own on Windows,
which has not been tried). Two downloads started in the same instant lose the
first one (WebKit); one per click is fine. With `TREBOL_DOWNLOAD_DIR` set, a
download goes straight to that folder with the name the app gave, no panel:
that is what `tests/download.py` uses.

## The designer

`designer/` is a second Python package, `trebol-designer`: the visual
designer of Trebol (trebol-dev's app) in a native window, for the project in a
folder:

    pip install trebol-designer
    trebol-designer path/to/project

It is pure Python (one wheel for every system) and depends on
`trebol-desktop`. The designer reads and writes the project's `.trb` files
through three requests (`/api/files.json`, `/api/file`, `/api/package`) that
`designer/trebol_designer/files.py` answers as an ASGI app in the same
process (see "A Python server in the same process"): no port is open, and only
a page of the designer, which sends `X-Trebol-Dev: 1`, may ask. A save names
the version it read (`?base=`) and a file changed outside is not overwritten.

The designer's app is trebol-dev's `app/` folder at the version in
`designer/TREBOL_DEV_VERSION`; `designer/sync-app.sh [path-to-trebol-dev]`
copies it (without its tests and its demo marker) into the package before a
build. Checks: `designer/tests/test_files.py` (the file API) and
`designer/tests/window.py` (the real window on a small project).

## Wheels

`make wheel PYTHON=python3.12` (Python 3.10+, for its headers) builds the
native module and writes two wheels into `dist/`: `trebol_desktop-<v>-cp310-abi3-<platform>.whl`
(one per platform, any Python 3.10+, because the module uses the limited API)
and `trebol_designer-<v>-py3-none-any.whl` (pure Python, any system).
`tools/build_wheel.py --native <module> --plat <tag>` packs an already built
module for another platform (`macosx_11_0_arm64`, `macosx_10_13_x86_64`,
`manylinux_2_35_x86_64`, `manylinux_2_35_aarch64`, `win_amd64`, `win_arm64`); it needs no
build backend. Checked on macOS arm64: both wheels installed in a clean
venv open the designer window. CI (`wheels.yml`) builds the Linux (x86_64, arm64),
Windows (x86_64, arm64) and macOS (arm64, x86_64) wheels and does the same check on each. Linux wheels are built
on Ubuntu 22.04, so they ask for glibc 2.35 or newer, and a Linux system needs
GTK 3 and WebKitGTK 4.1 installed (`libwebkit2gtk-4.1-0`).

## Check

    make test     # unit tests, no window
    make smoke

Fills the hello form from an injected script and waits for the answer from
Python on screen; then checks an event sent before the window opened and one
sent from a thread, values both ways, the errors a call ends in (their
tracebacks on stderr are expected), and that a slow call in a thread leaves
the window free: a quick call and an event finish before it. It runs that
twice, on the folder and on the same app packed into a `.pack`. Then
`tests/origin.py`: the page is at the app's origin, is a secure context, gets
its files byte for byte and a 404 for a missing one, finds what the run before
stored in `localStorage`, and a copy of the app under another name does not.
Then `tests/server.py` (a remote server, see above). Last, `tests/packed.py`: each kind of `pack` output must hold the folder's
files byte for byte, at the origin named after it, and each executable must
start at that origin. `TREBOL_DESKTOP_NATIVE` points them at another build of
the module.

    tools/linux/check.sh

Builds the host and the module for Linux and runs the same checks in a Docker container with
WebKitGTK and a virtual display, so a Mac or Windows machine can check Linux.

## Debugging

`TREBOL_DEBUG=1` turns on the webview's developer tools and prints the
app's origin on stderr. Errors in the page
are printed on the host's stderr as `[app] ...`.

## License

Apache-2.0, see `LICENSE`. The host compiles in code from other projects, each
under its own licence: [webview/webview](https://github.com/webview/webview)
(MIT, `vendor/webview/LICENSE`) and the WebView2 SDK header (BSD,
`vendor/webview2/LICENSE.txt`). The Trebol runtime it embeds is Apache-2.0.
