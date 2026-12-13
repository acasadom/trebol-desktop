// The app's own cookie jar, as python/trebol_desktop/asgi.py keeps it: what
// the handler sets the page never sees (as with HttpOnly cookies), and it goes
// back on every later request whose path it covers.

export class Cookies {
  #jar = new Map(); // "name\0path" -> [name, path, value]

  /** Takes one Set-Cookie header. */
  store(header) {
    const [first, ...attrs] = header.split(';').map(p => p.trim());
    const eq = first.indexOf('=');
    if (eq < 0) return;
    const name = first.slice(0, eq), value = first.slice(eq + 1);
    let path = '/', gone = false;
    for (const attr of attrs) {
      const at = attr.indexOf('=');
      const key = (at < 0 ? attr : attr.slice(0, at)).toLowerCase();
      const val = at < 0 ? '' : attr.slice(at + 1);
      if (key === 'path' && val) path = val;
      else if (key === 'max-age' && /^-?\d+$/.test(val)) gone ||= Number(val) <= 0;
      else if (key === 'expires' && !gone && val) {
        const when = Date.parse(val);
        gone = !Number.isNaN(when) && when <= Date.now();
      }
    }
    const key = name + '\0' + path;
    if (gone) this.#jar.delete(key);
    else this.#jar.set(key, [name, path, value]);
  }

  /** The Cookie header for a request to path ('' when none applies). */
  header(path) {
    return [...this.#jar.values()]
      .filter(([, p]) => path === p || path.startsWith(p.endsWith('/') ? p : p + '/'))
      .sort((a, b) => b[1].length - a[1].length)
      .map(([n, , v]) => `${n}=${v}`)
      .join('; ');
  }
}
