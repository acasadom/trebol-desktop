//! A tiny HTTP server on 127.0.0.1 that feeds the webview.
//!
//! Trebol loads app.trb with fetch, imports JavaScript modules and fonts by
//! URL, so the page needs an http origin: file:// blocks all of that. The
//! server listens on a free port of the loopback interface only, and every
//! path starts with a random token, so other pages in other browsers cannot
//! guess the address and read the app.
//!
//!   /<token>/            the page that boots Trebol (embedded)
//!   /<token>/trebol.js   the runtime, its fonts, desktop.js (embedded)
//!   /<token>/<path>      anything else, read from the app's folder
//!
//! One connection at a time, closed after each answer: the page asks for a
//! handful of local files, so a thread per connection buys nothing.

const std = @import("std");
const assets = @import("assets");
const Io = std.Io;

pub const Server = struct {
    io: Io,
    gpa: std.mem.Allocator,
    app: Io.Dir,
    listener: Io.net.Server,
    token: [32]u8,
    /// http://127.0.0.1:<port>/<token>/ , zero-terminated for the webview
    url: [:0]u8,
    thread: std.Thread,
};

pub fn start(io: Io, gpa: std.mem.Allocator, app_path: []const u8) !*Server {
    const s = try gpa.create(Server);
    errdefer gpa.destroy(s);
    s.io = io;
    s.gpa = gpa;
    s.app = try Io.Dir.cwd().openDir(io, app_path, .{});
    errdefer s.app.close(io);
    const loopback = try Io.net.IpAddress.parseIp4("127.0.0.1", 0);
    s.listener = try loopback.listen(io, .{});
    errdefer s.listener.deinit(io);
    var raw: [16]u8 = undefined;
    io.random(&raw);
    const hex = std.fmt.bytesToHex(raw, .lower);
    @memcpy(&s.token, &hex);
    s.url = try std.fmt.allocPrintSentinel(gpa, "http://127.0.0.1:{d}/{s}/", .{ s.listener.socket.address.getPort(), s.token }, 0);
    s.thread = try std.Thread.spawn(.{}, loop, .{s});
    s.thread.detach();
    return s;
}

fn loop(s: *Server) void {
    while (true) {
        const stream = s.listener.accept(s.io) catch |e| switch (e) {
            error.SocketNotListening => return,
            else => continue,
        };
        serve(s, stream) catch {};
        stream.close(s.io);
    }
}

fn serve(s: *Server, stream: Io.net.Stream) !void {
    var in_buf: [8192]u8 = undefined;
    var out_buf: [8192]u8 = undefined;
    var reader = stream.reader(s.io, &in_buf);
    var writer = stream.writer(s.io, &out_buf);
    var http = std.http.Server.init(&reader.interface, &writer.interface);
    var req = try http.receiveHead();
    const target = req.head.target;
    const path = relative(s, target) orelse return notFound(&req);
    if (req.head.method != .GET and req.head.method != .HEAD) return notFound(&req);
    const name = if (path.len == 0) "index.html" else path;
    if (assets.find(name)) |body| return send(&req, body, name);
    if (!safe(name)) return notFound(&req);
    const body = s.app.readFileAlloc(s.io, name, s.gpa, .limited(64 << 20)) catch return notFound(&req);
    defer s.gpa.free(body);
    try send(&req, body, name);
}

/// The path after /<token>/, without the query, or null when the token is wrong.
fn relative(s: *Server, target: []const u8) ?[]const u8 {
    const t = target[0 .. std.mem.findScalar(u8, target, '?') orelse target.len];
    if (t.len < s.token.len + 2 or t[0] != '/') return null;
    if (!std.mem.eql(u8, t[1 .. 1 + s.token.len], &s.token) or t[1 + s.token.len] != '/') return null;
    return t[s.token.len + 2 ..];
}

/// No way out of the app's folder: no absolute paths, no "..", no backslashes.
fn safe(path: []const u8) bool {
    if (path.len == 0 or path[0] == '/' or std.mem.findScalar(u8, path, '\\') != null) return false;
    var parts = std.mem.splitScalar(u8, path, '/');
    while (parts.next()) |p| if (std.mem.eql(u8, p, "..") or p.len == 0) return false;
    return true;
}

fn send(req: *std.http.Server.Request, body: []const u8, name: []const u8) !void {
    try req.respond(body, .{
        .keep_alive = false,
        .extra_headers = &.{
            .{ .name = "content-type", .value = contentType(name) },
            .{ .name = "cache-control", .value = "no-store" },
        },
    });
}

fn notFound(req: *std.http.Server.Request) !void {
    try req.respond("not found", .{ .status = .not_found, .keep_alive = false });
}

fn contentType(name: []const u8) []const u8 {
    const ext = std.fs.path.extension(name);
    const table = [_]struct { []const u8, []const u8 }{
        .{ ".html", "text/html; charset=utf-8" },
        .{ ".js", "text/javascript; charset=utf-8" },
        .{ ".mjs", "text/javascript; charset=utf-8" },
        .{ ".css", "text/css; charset=utf-8" },
        .{ ".json", "application/json" },
        .{ ".svg", "image/svg+xml" },
        .{ ".png", "image/png" },
        .{ ".jpg", "image/jpeg" },
        .{ ".woff2", "font/woff2" },
    };
    for (table) |row| if (std.ascii.eqlIgnoreCase(ext, row[0])) return row[1];
    return "text/plain; charset=utf-8";
}
