#!/usr/bin/env node
// Makes the npm packages from the executables a build left:
//
//   node tools/npm_packages.mjs <executables dir> <out dir>
//
// The executables dir holds one folder per platform, named as Node names it
// (darwin-arm64, linux-x64, win32-x64...), each with trebol-desktop or
// trebol-desktop.exe. The out dir gets one package per platform,
// @trebol-desktop/<platform> (the executable in bin/, with os and cpu so npm
// installs only the one that fits), and trebol-desktop itself (node/), whose
// optionalDependencies name them all at the same version. The version is the
// one in VERSION; node/package.json must say the same. Every platform of
// node/package.json must be there.

import { cpSync, chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const [from, out] = process.argv.slice(2);
if (!from || !out) {
  console.error('usage: node tools/npm_packages.mjs <executables dir> <out dir>');
  process.exit(2);
}

const version = readFileSync(join(root, 'VERSION'), 'utf8').trim();
const main = JSON.parse(readFileSync(join(root, 'node', 'package.json'), 'utf8'));
if (main.version !== version) {
  console.error(`node/package.json says ${main.version}, VERSION says ${version}: make them the same`);
  process.exit(1);
}
const license = join(root, 'LICENSE');
rmSync(out, { recursive: true, force: true });

const platforms = Object.keys(main.optionalDependencies).map(name => name.split('/')[1]);
for (const platform of platforms) {
  const [os, cpu] = platform.split('-');
  const exe = os === 'win32' ? 'trebol-desktop.exe' : 'trebol-desktop';
  const built = join(from, platform, exe);
  if (!existsSync(built)) {
    console.error(`missing ${built}`);
    process.exit(1);
  }
  const dir = join(out, platform);
  mkdirSync(join(dir, 'bin'), { recursive: true });
  cpSync(built, join(dir, 'bin', exe));
  chmodSync(join(dir, 'bin', exe), 0o755);
  cpSync(license, join(dir, 'LICENSE'));
  const name = `@trebol-desktop/${platform}`;
  writeFileSync(join(dir, 'package.json'), JSON.stringify({
    name, version,
    description: `The trebol-desktop executable for ${platform}, used by the trebol-desktop package`,
    license: main.license,
    homepage: main.homepage,
    repository: main.repository,
    os: [os], cpu: [cpu],
    files: ['bin/', 'LICENSE'],
  }, null, 2) + '\n');
  writeFileSync(join(dir, 'README.md'),
    `# ${name}\n\nThe \`trebol-desktop\` executable for ${platform}. Install \`trebol-desktop\`, which picks it.\n`);
}

const dir = join(out, 'trebol-desktop');
for (const file of main.files) {
  const src = file === 'LICENSE' ? license : join(root, 'node', file);
  cpSync(src, join(dir, file), { recursive: true });
}
const pkg = { ...main, optionalDependencies: Object.fromEntries(Object.keys(main.optionalDependencies).map(n => [n, version])) };
delete pkg.scripts;
writeFileSync(join(dir, 'package.json'), JSON.stringify(pkg, null, 2) + '\n');
console.log(`version ${version}: ${platforms.length} platform packages and trebol-desktop in ${out}`);
