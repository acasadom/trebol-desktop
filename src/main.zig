//! trebol-desktop: shows a Trebol app in a native window.
//!
//!   trebol-desktop <app-folder> [title]
//!
//! The folder holds app.trb and whatever it loads. With TREBOL_DEBUG set, the
//! webview's developer tools are on.

const std = @import("std");
const host = @import("host.zig");

pub fn main(init: std.process.Init) !u8 {
    const args = try init.minimal.args.toSlice(init.arena.allocator());
    if (args.len < 2) {
        std.debug.print("usage: trebol-desktop <app-folder> [title]\n", .{});
        return 2;
    }
    const title: [:0]const u8 = if (args.len > 2) args[2] else "Trebol";
    const debug: c_int = if (init.environ_map.get("TREBOL_DEBUG") != null) 1 else 0;
    const h = host.trebol_desktop_open_z(args[1], title, debug) orelse {
        std.debug.print("trebol-desktop: cannot open {s}\n", .{args[1]});
        return 1;
    };
    _ = host.trebol_desktop_run(h);
    host.trebol_desktop_close(h);
    return 0;
}
