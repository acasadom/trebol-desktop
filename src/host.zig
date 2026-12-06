//! The desktop host: a native window with the system's webview (WKWebView,
//! WebView2, WebKitGTK through webview/webview) showing a Trebol app served
//! by server.zig. Trebol itself runs as JavaScript inside the webview; the
//! host only opens the window, serves the files and carries calls.
//!
//! The same C ABI serves the executable (main.zig) and any program that loads
//! the host as a shared library, such as Python with ctypes:
//!
//!   h = trebol_desktop_open("app", "Title", 900, 640, 0)
//!   trebol_desktop_bind(h, callback, arg)   // optional: answers host/call
//!   trebol_desktop_run(h)                   // until the window closes
//!   trebol_desktop_close(h)
//!
//! A host/call from the app reaches the callback as (id, request, arg), the
//! request being the JSON text ["name", [args...]]. The callback answers with
//! trebol_desktop_return(h, id, status, json): status 0 resolves the call
//! with the JSON value, anything else makes it a Trebol error.

const std = @import("std");
const server = @import("server.zig");
const wv = @import("webview.zig");
const builtin = @import("builtin");
const macos = @import("macos.zig");

const gpa = std.heap.smp_allocator;

pub const Callback = *const fn (id: [*:0]const u8, request: [*:0]const u8, arg: ?*anyopaque) callconv(.c) void;

pub const Host = struct {
    threaded: std.Io.Threaded,
    server: *server.Server,
    view: wv.Handle,
};

pub export fn trebol_desktop_open(app_path: [*:0]const u8, title: [*:0]const u8, width: c_int, height: c_int, debug: c_int) ?*Host {
    const h = gpa.create(Host) catch return null;
    h.threaded = std.Io.Threaded.init(gpa, .{});
    h.server = server.start(h.threaded.io(), gpa, std.mem.span(app_path)) catch {
        h.threaded.deinit();
        gpa.destroy(h);
        return null;
    };
    h.view = wv.webview_create(debug, null) orelse {
        h.threaded.deinit();
        gpa.destroy(h);
        return null;
    };
    _ = wv.webview_bind(h.view, "__trebol_log", log, h);
    _ = wv.webview_init(h.view, log_js);
    _ = wv.webview_set_title(h.view, title);
    _ = wv.webview_set_size(h.view, width, height, wv.hint_none);
    return h;
}

/// The page's errors and console.error lines go to the host's stderr: a
/// window has no console of its own to read them in.
const log_js =
    \\(() => {
    \\  window.__trebol_desktop = true;
    \\  const send = (...a) => { try { window.__trebol_log(a.map(String).join(' ')); } catch {} };
    \\  const error = console.error.bind(console);
    \\  console.error = (...a) => { send(...a); error(...a); };
    \\  addEventListener('error', e => send('error:', e.message, e.filename + ':' + e.lineno));
    \\  addEventListener('unhandledrejection', e => send('unhandled:', e.reason && (e.reason.stack || e.reason)));
    \\})();
;

fn log(id: [*:0]const u8, request: [*:0]const u8, arg: ?*anyopaque) callconv(.c) void {
    const h: *Host = @ptrCast(@alignCast(arg.?));
    std.debug.print("[app] {s}\n", .{request});
    _ = wv.webview_return(h.view, id, 0, "");
}

pub export fn trebol_desktop_bind(h: *Host, callback: Callback, arg: ?*anyopaque) c_int {
    return wv.webview_bind(h.view, "__trebol_host", callback, arg);
}

pub export fn trebol_desktop_return(h: *Host, id: [*:0]const u8, status: c_int, json: [*:0]const u8) c_int {
    return wv.webview_return(h.view, id, status, json);
}

/// Runs js in every page the window loads, before the page's own scripts.
pub export fn trebol_desktop_init(h: *Host, js: [*:0]const u8) c_int {
    return wv.webview_init(h.view, js);
}

pub export fn trebol_desktop_eval(h: *Host, js: [*:0]const u8) c_int {
    return wv.webview_eval(h.view, js);
}

/// Shows the app and runs the window's event loop until it closes.
pub export fn trebol_desktop_run(h: *Host) c_int {
    _ = wv.webview_navigate(h.view, h.server.url.ptr);
    if (builtin.os.tag == .macos) _ = wv.webview_dispatch(h.view, activate, null);
    return wv.webview_run(h.view);
}

fn activate(_: wv.Handle, _: ?*anyopaque) callconv(.c) void {
    macos.activate();
}

pub export fn trebol_desktop_terminate(h: *Host) c_int {
    return wv.webview_terminate(h.view);
}

pub export fn trebol_desktop_url(h: *Host) [*:0]const u8 {
    return h.server.url.ptr;
}

/// Destroys the window. The server's thread lives until the process ends.
pub export fn trebol_desktop_close(h: *Host) void {
    _ = wv.webview_destroy(h.view);
}

pub fn trebol_desktop_open_z(app_path: [:0]const u8, title: [:0]const u8, debug: c_int) ?*Host {
    return trebol_desktop_open(app_path.ptr, title.ptr, 960, 680, debug);
}
