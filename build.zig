const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    macos_sdk = b.option([]const u8, "macos-sdk", "macOS SDK path, needed with an explicit macOS -Dtarget");
    const optimize = b.standardOptimizeOption(.{});
    const assets = b.createModule(.{ .root_source_file = b.path("assets.zig") });

    const exe = b.addExecutable(.{ .name = "trebol-desktop", .root_module = hostModule(b, "src/main.zig", target, optimize, assets) });
    b.installArtifact(exe);

    // `zig build test`: the unit tests of the parts that need no window.
    const test_step = b.step("test", "Run the unit tests");
    for ([_][]const u8{ "src/pack.zig", "src/files.zig" }) |root| {
        const m = b.createModule(.{ .root_source_file = b.path(root), .target = target, .optimize = optimize });
        m.addImport("assets", assets);
        test_step.dependOn(&b.addRunArtifact(b.addTest(.{ .root_module = m })).step);
    }

    // The Python extension module (python/native/module.zig), built against
    // the headers of a Python 3.10+ install: `zig build python
    // -Dpython-include=$(python3 -c "import sysconfig; print(sysconfig.get_paths()['include'])")`
    // (the Makefile's `python` target). It uses the limited API (abi3), so one
    // build serves every Python version.
    const python_libs = b.option([]const u8, "python-libs", "Directory with python3.lib (Windows only)");
    if (b.option([]const u8, "python-include", "Python.h directory, to build the Python extension module")) |include| {
        const native_module = b.createModule(.{
            .root_source_file = b.path("python/native/module.zig"),
            .target = target,
            .optimize = optimize,
            .link_libc = true,
            .imports = &.{.{ .name = "host", .module = hostModule(b, "src/host.zig", target, optimize, assets) }},
        });
        const python_api = b.addTranslateC(.{ .root_source_file = b.path("python/native/python.h"), .target = target, .optimize = optimize });
        python_api.addIncludePath(.{ .cwd_relative = include });
        if (macos_sdk) |sdk| python_api.addSystemIncludePath(.{ .cwd_relative = b.pathJoin(&.{ sdk, "usr/include" }) });
        native_module.addImport("python", python_api.createModule());
        const native = b.addLibrary(.{ .name = "_native", .root_module = native_module, .linkage = .dynamic });
        const is_windows = target.result.os.tag == .windows;
        if (is_windows) {
            // A Windows DLL cannot leave symbols undefined: link the stable-ABI
            // import library (python3.lib, in the `libs` folder of a Python install).
            const libs = python_libs orelse
                @panic("building the Python module for Windows needs -Dpython-libs=<python>/libs");
            native_module.addLibraryPath(.{ .cwd_relative = libs });
            native_module.linkSystemLibrary("python3", .{ .use_pkg_config = .no });
        } else {
            // Python's symbols come from the interpreter that loads the module.
            native.linker_allow_shlib_undefined = true;
        }
        const native_name = if (is_windows) "_native.pyd" else "_native.abi3.so";
        const install_native = b.addInstallFileWithDir(native.getEmittedBin(), .{ .custom = "python" }, native_name);
        b.step("python", "Build the Python extension module into zig-out/python").dependOn(&install_native.step);
    }
}

// Read once in build(); hostModule is called for each artifact.
var macos_sdk: ?[]const u8 = null;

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
    // The app's origin, answered by the host (src/scheme/scheme.h).
    m.addIncludePath(b.path("src/scheme"));
    switch (target.result.os.tag) {
        .macos => {
            m.addCSourceFile(.{ .file = b.path("src/scheme/macos.m"), .flags = &.{"-fno-objc-arc"} });
            m.addCSourceFile(.{ .file = b.path("src/scheme/downloads.m"), .flags = &.{"-fno-objc-arc"} });
        },
        .linux => {
            m.addCSourceFile(.{ .file = b.path("src/scheme/linux.c") });
            m.addCSourceFile(.{ .file = b.path("src/scheme/downloads.c") });
        },
        .windows => m.addCSourceFile(.{ .file = b.path("src/scheme/windows.cc"), .flags = &.{"-std=c++14"} }),
        else => {},
    }
    switch (target.result.os.tag) {
        .macos => {
            // With an explicit -Dtarget (an older macOS than the host's) zig
            // does not find the SDK by itself: -Dmacos-sdk=$(xcrun --show-sdk-path).
            if (macos_sdk) |sdk| {
                m.addSystemFrameworkPath(.{ .cwd_relative = b.pathJoin(&.{ sdk, "System/Library/Frameworks" }) });
                m.addLibraryPath(.{ .cwd_relative = b.pathJoin(&.{ sdk, "usr/lib" }) });
                m.addSystemIncludePath(.{ .cwd_relative = b.pathJoin(&.{ sdk, "usr/include" }) });
            }
            m.linkFramework("WebKit", .{});
            m.linkFramework("Foundation", .{});
            m.linkFramework("AppKit", .{});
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
