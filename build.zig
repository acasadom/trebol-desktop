const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});
    const assets = b.createModule(.{ .root_source_file = b.path("assets.zig") });

    const exe = b.addExecutable(.{ .name = "trebol-desktop", .root_module = hostModule(b, "src/main.zig", target, optimize, assets) });
    b.installArtifact(exe);

    const lib = b.addLibrary(.{ .name = "trebol_desktop", .linkage = .dynamic, .root_module = hostModule(b, "src/host.zig", target, optimize, assets) });
    b.installArtifact(lib);
}

fn hostModule(b: *std.Build, root: []const u8, target: std.Build.ResolvedTarget, optimize: std.builtin.OptimizeMode, assets: *std.Build.Module) *std.Build.Module {
    const m = b.createModule(.{
        .root_source_file = b.path(root),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
        .link_libcpp = true,
        .imports = &.{.{ .name = "assets", .module = assets }},
    });
    m.addIncludePath(b.path("vendor/webview/core/include"));
    m.addCSourceFile(.{ .file = b.path("vendor/webview/core/src/webview.cc"), .flags = &.{ "-std=c++14", "-DWEBVIEW_STATIC" } });
    switch (target.result.os.tag) {
        .macos => {
            m.linkFramework("WebKit", .{});
            m.linkSystemLibrary("objc", .{});
        },
        .linux => {
            m.linkSystemLibrary("gtk+-3.0", .{});
            m.linkSystemLibrary("webkit2gtk-4.1", .{});
        },
        .windows => {
            m.addIncludePath(b.path("vendor/webview2/include"));
            m.addIncludePath(b.path("vendor/webview/compatibility/mingw/include"));
            m.linkSystemLibrary("advapi32", .{});
            m.linkSystemLibrary("ole32", .{});
            m.linkSystemLibrary("shell32", .{});
            m.linkSystemLibrary("shlwapi", .{});
            m.linkSystemLibrary("user32", .{});
            m.linkSystemLibrary("version", .{});
        },
        else => {},
    }
    return m;
}
