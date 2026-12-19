# trebol-desktop

A native window for [Trebol](https://trebol-lang.com/) apps, with no browser and no bundled engine. The window holds
the system's own webview (WKWebView on macOS, WebView2 on Windows, WebKitGTK on Linux); Python embeds the host as an
extension module, so the window lives inside the Python process and the app's data crosses as function calls, never
over the network. Node.js drives the same window as a child process, and a Zig program can build the window into
itself (`zig fetch --save git+https://github.com/acasadom/trebol-desktop`).

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window-light.png">
  <img alt="The hello example in a trebol-desktop window: a form and a button, drawn by the system's webview" src="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window.png">
</picture>

    pip install trebol-desktop
    npm install trebol-desktop

```python
from trebol_desktop import App

App("my-app", title="My app").run()    # a folder with an app.trb
```

```js
import { App } from 'trebol-desktop';

await new App('my-app', { title: 'My app' }).run();
```

## Documentation

The guide, with the story of a small bicycle repair shop, is at
**<https://trebol-lang.com/docs/desktop/01-a-window.html>**:

1. A window of its own: the app's origin, saving files, debugging.
2. One file: `trebol-desktop pack` makes an app a `.app`, a single executable or a `.pack`.
3. Python inside the shop: host functions, threads and events.
4. A server, or none: an ASGI app in the same process, or a remote server.
5. The designer, as a program: `pip install trebol-designer`.
6. Node.js inside the shop: the npm package, a fetch handler, WebSockets.
7. Zig: the window in your own program, one executable with nothing to install.

The pages are in `docs/desktop/` and the Trebol site builds them in.

## Build

    tools/sync-runtime.sh          # copies trebol.js and fonts from ../trebol
                                   # (CI uses the tag in TREBOL_VERSION)
    make build                     # zig-out/bin/trebol-desktop
    make python                    # zig-out/python/_native.abi3.so (.pyd on Windows)
    make wheel PYTHON=python3.12   # the wheels, into dist/

`make python PYTHON=python3.12` picks the Python whose headers the module builds against. On Linux the build needs
`libgtk-3-dev libwebkit2gtk-4.1-dev`. The wheels are built by `.github/workflows/wheels.yml` for Linux (x86_64,
arm64), Windows (x86_64, arm64) and macOS (arm64, x86_64), with the executable of each. A tag `v<VERSION>`
makes the GitHub release (`release.yml`: an archive per platform with the executable, notes from
`release-notes/<tag>.md`); `publish.yml` uploads the wheels to PyPI and `npm.yml` the Node.js packages, both by
hand. `VERSION` is the one version of all of them; `build.zig.zon` repeats it and the build refuses a difference.

## Check

    make test     # unit tests, no window
    make smoke    # opens the window on the hello example and checks it (Python and Node)
    tools/linux/check.sh    # the same checks for Linux, in Docker

`node/` is the npm package (`npm test` there opens a window; it finds `zig-out/bin` in a checkout).
The designer (`trebol-designer`, on npm and PyPI) lives in its own repository,
<https://github.com/acasadom/trebol-designer>.

## License

Apache-2.0, see `LICENSE`. The host compiles in code from other projects, each
under its own licence: [webview/webview](https://github.com/webview/webview)
(MIT, `vendor/webview/LICENSE`) and the WebView2 SDK header (BSD,
`vendor/webview2/LICENSE.txt`). The Trebol runtime it embeds is Apache-2.0.
