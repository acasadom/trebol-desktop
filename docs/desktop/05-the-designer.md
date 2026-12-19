# 5. The designer, as a program

The third tutorial of Trebol's documentation, [Design with the mouse](../designer/01-the-window.md), draws
Cog & Chain's screens with **the designer**. Trebol Desktop gives it a window of its own, with nothing to run
in a terminal but one command:

```bash
pip install trebol-designer
trebol-designer cog-and-chain
```

`trebol-designer` is a second package that depends on `trebol-desktop`. It is pure Python, so one wheel serves
every system. It opens the folder you name, and the designer reads and writes its `.trb` files the way the
tutorial shows: the text of the file is the truth, and the designer keeps the design nowhere else.

The designer reads and writes through three requests of its own, answered inside the same process as in the
previous page: no port is open, and only the designer's page may ask. A save names the version it read, so a
file changed outside meanwhile is never overwritten.

From Node.js the designer opens in the same window, answered by the Node.js package of
[chapter 6](06-node.md), which comes with the designer:

```bash
npx trebol-designer --window cog-and-chain
```

With neither Python nor Node.js, the designer is also one executable per system, built in Zig on Trebol
Desktop's host as [chapter 7](07-zig.md) shows. Download it from the designer's
[latest release](https://github.com/acasadom/trebol-designer/releases/latest) and run
`trebol-designer cog-and-chain`.

All of them come from the designer's own repository, <https://github.com/acasadom/trebol-designer>.
