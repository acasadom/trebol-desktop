# 7. Zig: the window in your own program

Python and Node.js run the app beside a program written in them. A program written in Zig can go one step
further: take the window into itself and ship as a single executable, with nothing else to install. The
Trebol designer is built this way.

trebol-desktop is a Zig package. Add it to your `build.zig.zon`:

```bash
zig fetch --save git+https://github.com/acasadom/trebol-desktop
```

It needs Zig 0.17.0 or later.

## The three modules

The package gives three modules:

- `host`: the window, with the system's webview built in. Its functions are the C ABI of the native host:
  `trebol_desktop_open`, `bind`, `answer`, `emit`, `eval`, `init`, `run`, `terminate`, `close`.
- `assets`: the files the host serves, the Trebol runtime among them, and the shims. `fetch_shim` turns the
  page's `fetch`, `XMLHttpRequest` and `WebSocket` into host calls, as the `fetch` option of the Python and
  Node.js packages does.
- `pack`: writes and reads app packs, the single file an app travels in.

The runtime comes from you. Pass the folder that holds `trebol.js` and `fonts/`, usually the `dist/` of the
`trebol` npm package your app depends on:

```zig
const runtime = b.option(std.Build.LazyPath, "runtime", "Folder with trebol.js and fonts/") orelse
    b.path("node_modules/trebol/dist");
const desktop = b.dependency("trebol_desktop", .{
    .target = target,
    .optimize = optimize,
    .runtime = runtime,
});

const exe = b.addExecutable(.{
    .name = "cog-and-chain",
    .root_module = b.createModule(.{
        .root_source_file = b.path("src/main.zig"),
        .target = target,
        .optimize = optimize,
        .imports = &.{
            .{ .name = "host", .module = desktop.module("host") },
            .{ .name = "assets", .module = desktop.module("assets") },
        },
    }),
});
```

## Opening the shop

```zig
const host = @import("host");

pub fn main() !u8 {
    const h = host.trebol_desktop_open("cog-and-chain", "Cog & Chain", 960, 680, 0) orelse return 1;
    defer host.trebol_desktop_close(h);
    _ = host.trebol_desktop_bind(h, onCall, h);   // the last argument comes back to the callback
    _ = host.trebol_desktop_run(h);   // until the window closes
    return 0;
}
```

The first argument is the app's folder or a `.pack`. The designer opens itself: its own executable carries
its app as a pack at its end, so `trebol_desktop_open` finds it there.

## Answering calls

The app calls the program with `host/call`, as with Python and Node.js. Each call reaches the callback as an
id and the JSON text `["name", [args...]]`:

```zig
fn onCall(id: [*:0]const u8, request: [*:0]const u8, arg: ?*anyopaque) callconv(.c) void {
    const h: *host.Host = @ptrCast(@alignCast(arg.?));
    _ = request; // read it, work out the answer...
    _ = host.trebol_desktop_answer(h, id, 0, "{\"job\":\"tune-up\",\"total\":90}");
}
```

Every call runs on a thread of its own, never on the window's, so a slow answer never freezes the window, and
calls may end in any order. Status `0` resolves the call with the JSON value; anything else makes it a Trebol
error in the app. The callback may also keep the id and answer later, from any thread.

`trebol_desktop_emit(h, "\"stock\"", "{\"left\":3}")` sends the app an event from any thread (name and data
are JSON texts), and `trebol_desktop_terminate(h)` closes the window.

## Pages that fetch

An app that talks to a server with `api-get` and friends needs no server inside your program. Install the
fetch shim before `run` and answer its requests as host calls:

```zig
const assets = @import("assets");

_ = host.trebol_desktop_init(h, assets.fetch_shim);
```

Each request comes as the call `__asgi` with `{id, method, path, query, headers, body}` (the body in base64).
Answer it with `{status, headers}`, then send the body as `__asgi` events `{id, data, end}`. The designer's
`zig/src/bridge.zig` is a complete example.
