# 2. One file

A folder and a Python script is fine for you. To give the shop to someone else, make it **one file**.

The `trebol-desktop` program does that. Each [release](https://github.com/acasadom/trebol-desktop/releases/latest)
has it for every system, as an archive with the program, about 1.6 MB with Trebol and its fonts inside. It can
also be built from the repository (`make build`, which needs [Zig](https://ziglang.org/)) into
`zig-out/bin/trebol-desktop`. Opened on a folder, it shows the app; `pack` makes the folder one file.

```bash
trebol-desktop cog-and-chain "Cog & Chain"                          # just show it
trebol-desktop pack cog-and-chain "Cog & Chain.app" "Cog & Chain"   # a macOS application
trebol-desktop pack cog-and-chain cog-and-chain "Cog & Chain"       # one executable
trebol-desktop pack cog-and-chain cog-and-chain.pack "Cog & Chain"  # the app alone
```

What `pack` makes depends on the output's name:

- **`Name.app`** is a macOS bundle: the program in `Contents/MacOS`, the app in `Contents/Resources/app.pack`.
  It opens from the Finder and can be signed (`codesign -s ...`) and notarized like any Mac app.
- **Any other name** is a copy of the program with the app at its end: one file that shows the app, whatever its
  arguments. This is the way on Linux and Windows (`cog-and-chain.exe` there). On macOS it runs, but it cannot
  be signed, because `codesign` refuses a file with bytes after the program: make a `.app` there.
- **`name.pack`** is the app alone. `trebol-desktop cog-and-chain.pack` opens it, and so does
  `App("cog-and-chain.pack")` in Python, which then needs no folder next to it.

The last argument is the window's title, and the bundle's name. Without it the window says "Trebol". Hidden
files and folders (`.git`, `.DS_Store`) stay out of the pack. A symbolic link goes in as the file or folder it
leads to, as the app sees it from the folder. A link to nothing stays out, and one that leads back to a folder it
is in stops the pack with an error. When showing an app, `--width` and `--height` give
the window's size in pixels (960 by 680 unless said).

To make a Windows app on a Mac, pack with the Windows build of the program:

```bash
trebol-desktop pack cog-and-chain cog-and-chain.exe "Cog & Chain" --from zig-out-windows/bin/trebol-desktop.exe
```

Packing again from a packed executable replaces its app; it never stacks two.
