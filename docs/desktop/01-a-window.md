# 1. A window of its own

The first two tutorials ran **Cog & Chain**, the bicycle repair shop, in a browser tab. This one gives it a
window of its own: no browser, no address bar, an icon in the dock. **Trebol Desktop** is that window. It
holds the webview your system already has (WKWebView on macOS, WebView2 on Windows, WebKitGTK on Linux), so
it brings no browser engine with it, and Trebol runs inside it as the same JavaScript the web uses.

The window is opened from Python:

```bash
pip install trebol-desktop
```

Put the shop's `app.trb` in a folder, `cog-and-chain/`, and open it:

```python
from trebol_desktop import App

App("cog-and-chain", title="Cog & Chain").run()
```

`run()` returns when the window closes. `width` and `height` set its size (960 by 680 if you give none), and
`debug=True` turns on the webview's developer tools. Node.js opens it the same way, with the `trebol-desktop`
package on npm ([chapter 6](06-node.md)).

## Where the app lives

The window shows the app at `trebol://cog-and-chain/` on macOS and Linux, and at
`https://cog-and-chain.trebol/` on Windows (WebView2 lets a host answer only for http and https; no DNS knows
the name, since the host answers before any network). The name is the folder's name in lower case, with `-`
for anything but letters and digits: `My Notes` is `my-notes`.

No port is opened. Nothing outside the window can reach the app's files.

The origin is the same on every run, so what the app keeps in the page (`localStorage`, IndexedDB, the widths
of the table's columns) is there the next time, also what it stored just before the window closed. Two apps
with different names keep apart, and the same app opened twice shares its storage, as two tabs of one site do.
Renaming the folder moves the app to a new, empty origin.

The page is a secure context (`crypto.subtle` works). It talks to remote servers as any page does: they see
its origin and must allow it with CORS. Being secure, it may not fetch plain `http://` from other machines,
but `https://` and `http://` to this machine (`localhost`, `127.0.0.1`) work.

## Saving files

Trebol's `download` works in the window: the system asks where the file goes (a save panel on macOS, a dialog
on Linux, WebView2's own on Windows). Two downloads started in the same instant lose the first one, a WebKit
limit; one per click is fine.

## When something fails

Start the program with `TREBOL_DEBUG=1`. The developer tools open, the app's origin is printed on stderr, and
the page's errors come out there as `[app] ...`.

## What you need

- Python 3.10 or newer. One wheel serves every Python from 3.10 on.
- macOS 11 or newer, Windows 10 or 11 (WebView2 is already there), or Linux with glibc 2.35 or newer and GTK 3
  with WebKitGTK 4.1 installed (`libwebkit2gtk-4.1-0` on Debian and Ubuntu).
