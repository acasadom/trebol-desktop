// Where the trebol-desktop executable is. The window cannot live in the Node
// process (its event loop and the window's both want the main thread), so
// this package runs the executable as a child and talks to it (lib/link.js).

import { createRequire } from 'node:module';
import { existsSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const exe = process.platform === 'win32' ? 'trebol-desktop.exe' : 'trebol-desktop';

/** The executable's path: TREBOL_DESKTOP_BIN, else the build for this
 * platform (the optional package @trebol-desktop/<platform>-<arch>), else
 * that of a source checkout (zig-out/bin, from `make build`). */
export function binary() {
  const named = process.env.TREBOL_DESKTOP_BIN;
  if (named) return named;
  const platform = `${process.platform}-${process.arch}`;
  try {
    const require = createRequire(import.meta.url);
    const pkg = require.resolve(`@trebol-desktop/${platform}/package.json`);
    const path = join(dirname(pkg), 'bin', exe);
    if (existsSync(path)) return path;
  } catch {}
  const checkout = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'zig-out', 'bin', exe);
  if (existsSync(checkout)) return checkout;
  throw new Error(
    `trebol-desktop has no build for ${platform}: the package @trebol-desktop/${platform} is missing ` +
    '(was it installed with --no-optional?), or set TREBOL_DESKTOP_BIN to an executable');
}
