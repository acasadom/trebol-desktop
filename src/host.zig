//! The desktop host: a native window with the system's webview (WKWebView,
//! WebView2, WebKitGTK through webview/webview) showing a Trebol app served
//! by server.zig. Trebol itself runs as JavaScript inside the webview; the
//! host only opens the window, serves the files and carries calls.
//!
//! The same C ABI serves the executable (main.zig) and any program that loads
//! the host as a library, such as the Python module (python/native):
//!
//!   h = trebol_desktop_open("app", "Title", 900, 640, 0)  // a folder or a pack
//!   trebol_desktop_bind(h, callback, arg)   // optional: answers host/call
//!   trebol_desktop_run(h)                   // until the window closes
//!   trebol_desktop_close(h)
//!
//! A host/call from the app reaches the callback as (id, request, arg), the
//! request being the JSON text ["name", [args...]]. The callback answers with
//! trebol_desktop_return(h, id, status, json): status 0 resolves the call
//! with the JSON value, anything else makes it a Trebol error. The callback
//! may also keep the id and answer later, from any thread, with
//! trebol_desktop_answer: a slow call then leaves the window free.
//!
//! The other way, trebol_desktop_emit(h, name, data) sends the app an event
//! from any thread; the app waits for it with host/next. Events sent before
//! the page is up wait in the host, and events the app has not asked for yet
//! wait in the page, so none is lost.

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
    /// Guards the fields below, which threads that post scripts share with
    /// the window's thread.
    lock: std.Io.Mutex = .init,
    /// False once the window's loop has ended: scripts posted then are dropped.
    open: bool = true,
    /// True once a page has its event queue (the init script has run).
    ready: bool = false,
    /// Scripts posted before the page was ready, in order.
    backlog: std.ArrayList([:0]u8) = .empty,

    fn io(h: *Host) std.Io {
        return h.threaded.io();
    }
};

pub export fn trebol_desktop_open(app_path: [*:0]const u8, title: [*:0]const u8, width: c_int, height: c_int, debug: c_int) ?*Host {
    const h = gpa.create(Host) catch return null;
    h.* = .{ .threaded = std.Io.Threaded.init(gpa, .{}), .server = undefined, .view = undefined };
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
    _ = wv.webview_bind(h.view, "__trebol_ready", ready, h);
    _ = wv.webview_init(h.view, init_js);
    _ = wv.webview_set_title(h.view, windowTitle(h, title));
    _ = wv.webview_set_size(h.view, width, height, wv.hint_none);
    return h;
}

/// The title asked for; when that is "", the one the app's pack carries, or "Trebol".
fn windowTitle(h: *Host, title: [*:0]const u8) [*:0]const u8 {
    if (title[0] != 0) return title;
    const carried = server.title(h.server);
    if (carried.len == 0) return "Trebol";
    return (gpa.dupeSentinel(u8, carried, 0) catch return "Trebol").ptr;
}

/// Runs first in every page. The page's errors and console.error lines go to
/// the host's stderr: a window has no console of its own to read them in.
/// Events from the host queue here until the app asks for them with
/// host/next (desktop.js); each goes to one waiting call, in order.
const init_js =
    \\(() => {
    \\  window.__trebol_desktop = true;
    \\  const queue = [], waiting = [];
    \\  window.__trebol_event = (name, data) => {
    \\    const e = { name, data }, w = waiting.shift();
    \\    if (w) w(e); else queue.push(e);
    \\  };
    \\  window.__trebol_next = () =>
    \\    queue.length ? Promise.resolve(queue.shift()) : new Promise(ok => waiting.push(ok));
    \\  window.__trebol_ready();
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

/// The page's event queue is up: the scripts posted before run now.
fn ready(id: [*:0]const u8, _: [*:0]const u8, arg: ?*anyopaque) callconv(.c) void {
    const h: *Host = @ptrCast(@alignCast(arg.?));
    _ = wv.webview_return(h.view, id, 0, "");
    h.lock.lockUncancelable(h.io());
    defer h.lock.unlock(h.io());
    h.ready = true;
    for (h.backlog.items) |js| {
        _ = wv.webview_eval(h.view, js);
        gpa.free(js);
    }
    h.backlog.clearAndFree(gpa);
}

/// Runs js in the page, from any thread: on the window's thread, as soon as
/// the page is ready. Returns 0, or 1 when the window is gone, 2 out of memory.
pub export fn trebol_desktop_post(h: *Host, js: [*:0]const u8) c_int {
    const copy = gpa.dupeSentinel(u8, std.mem.span(js), 0) catch return 2;
    return post(h, copy);
}

/// Sends the app an event, from any thread: host/next gives it to the app as
/// #(name: .. data: ..). `name` and `data` are JSON texts. Returns as post.
pub export fn trebol_desktop_emit(h: *Host, name: [*:0]const u8, data: [*:0]const u8) c_int {
    const js = std.fmt.allocPrintSentinel(gpa, "window.__trebol_event({s},{s})", .{ name, data }, 0) catch return 2;
    return post(h, js);
}

const Posted = struct { host: *Host, js: [:0]u8 };

/// Takes js (allocated in gpa).
fn post(h: *Host, js: [:0]u8) c_int {
    h.lock.lockUncancelable(h.io());
    defer h.lock.unlock(h.io());
    if (!h.open) {
        gpa.free(js);
        return 1;
    }
    if (!h.ready) {
        h.backlog.append(gpa, js) catch {
            gpa.free(js);
            return 2;
        };
        return 0;
    }
    const p = gpa.create(Posted) catch {
        gpa.free(js);
        return 2;
    };
    p.* = .{ .host = h, .js = js };
    _ = wv.webview_dispatch(h.view, runPosted, p);
    return 0;
}

fn runPosted(_: wv.Handle, arg: ?*anyopaque) callconv(.c) void {
    const p: *Posted = @ptrCast(@alignCast(arg.?));
    const h = p.host;
    h.lock.lockUncancelable(h.io());
    if (h.open) _ = wv.webview_eval(h.view, p.js);
    h.lock.unlock(h.io());
    gpa.free(p.js);
    gpa.destroy(p);
}

pub export fn trebol_desktop_bind(h: *Host, callback: Callback, arg: ?*anyopaque) c_int {
    return wv.webview_bind(h.view, "__trebol_host", callback, arg);
}

pub export fn trebol_desktop_return(h: *Host, id: [*:0]const u8, status: c_int, json: [*:0]const u8) c_int {
    return wv.webview_return(h.view, id, status, json);
}

/// Answers a host/call as trebol_desktop_return does, from any thread: the
/// answer is copied and given to the page on the window's thread. Returns 0,
/// 1 when the window is gone (the answer is dropped), 2 out of memory.
pub export fn trebol_desktop_answer(h: *Host, id: [*:0]const u8, status: c_int, json: [*:0]const u8) c_int {
    const a = gpa.create(Answer) catch return 2;
    a.* = .{ .host = h, .status = status, .id = undefined, .json = undefined };
    a.id = gpa.dupeSentinel(u8, std.mem.span(id), 0) catch {
        gpa.destroy(a);
        return 2;
    };
    a.json = gpa.dupeSentinel(u8, std.mem.span(json), 0) catch {
        gpa.free(a.id);
        gpa.destroy(a);
        return 2;
    };
    h.lock.lockUncancelable(h.io());
    defer h.lock.unlock(h.io());
    if (!h.open) {
        a.free();
        return 1;
    }
    _ = wv.webview_dispatch(h.view, runAnswer, a);
    return 0;
}

const Answer = struct {
    host: *Host,
    id: [:0]u8,
    status: c_int,
    json: [:0]u8,

    fn free(a: *Answer) void {
        gpa.free(a.id);
        gpa.free(a.json);
        gpa.destroy(a);
    }
};

fn runAnswer(_: wv.Handle, arg: ?*anyopaque) callconv(.c) void {
    const a: *Answer = @ptrCast(@alignCast(arg.?));
    const h = a.host;
    h.lock.lockUncancelable(h.io());
    if (h.open) _ = wv.webview_return(h.view, a.id, a.status, a.json);
    h.lock.unlock(h.io());
    a.free();
}

/// Runs js in every page the window loads, before the page's own scripts.
pub export fn trebol_desktop_init(h: *Host, js: [*:0]const u8) c_int {
    return wv.webview_init(h.view, js);
}

/// Runs js in the page now; only from the window's thread (post is for any).
pub export fn trebol_desktop_eval(h: *Host, js: [*:0]const u8) c_int {
    return wv.webview_eval(h.view, js);
}

/// Shows the app and runs the window's event loop until it closes.
pub export fn trebol_desktop_run(h: *Host) c_int {
    _ = wv.webview_navigate(h.view, h.server.url.ptr);
    if (builtin.os.tag == .macos) _ = wv.webview_dispatch(h.view, activate, null);
    const result = wv.webview_run(h.view);
    h.lock.lockUncancelable(h.io());
    defer h.lock.unlock(h.io());
    h.open = false;
    for (h.backlog.items) |js| gpa.free(js);
    h.backlog.clearAndFree(gpa);
    return result;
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

/// Destroys the window. The server's thread, and the Host (scripts posted
/// late may still point at it), live until the process ends.
pub export fn trebol_desktop_close(h: *Host) void {
    h.lock.lockUncancelable(h.io());
    h.open = false;
    h.lock.unlock(h.io());
    _ = wv.webview_destroy(h.view);
}
