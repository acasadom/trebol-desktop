// Show a Trebol app in a native window and answer its calls from Node.js.
//
//   import { App } from 'trebol-desktop';
//
//   const app = new App('examples/hello', { title: 'Hello' });
//   app.expose('greet', (name, times) => Array(Number(times)).fill(`Hello, ${name}!`).join(' '));
//   await app.run();
//
// The window is the system's webview, in a child process: the trebol-desktop
// executable run with --stdio (src/stdio.zig), one JSON object per line each
// way. Node and the window cannot share a process, as each needs the main
// thread for its own event loop. Nothing goes over the network.

import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { binary } from './lib/binary.js';
import { Bridge } from './lib/bridge.js';

export { Socket } from './lib/bridge.js';

/** A JS name as a Trebol word: greetAll and greet_all are greet-all. */
const word = name => name.replace(/_/g, '-').replace(/([a-z0-9])([A-Z])/g, '$1-$2').toLowerCase();

export class App {
  #path; #options; #functions = new Map(); #scripts = [];
  #child = null; #bridge = null; #url = null; #running = null; #closed = false;

  /**
   * path is the app's folder (holding app.trb) or a .pack made from it.
   *
   * options:
   *   title, width, height   the window's (960 by 680 unless said)
   *   debug                  the webview's developer tools
   *   fetch(request)         answers the page's requests to its own origin
   *                          with a standard Response, in this process: no
   *                          port is opened. A GET for a file of the app is
   *                          the file; any other request comes here. Takes
   *                          the fetch of Hono, itty-router and the like.
   *   websocket(socket)      takes the page's WebSockets to its own origin (Socket)
   *   server                 the address (http:// or https://) of a remote
   *                          server the page's requests go to instead
   */
  constructor(path, options = {}) {
    const { fetch, websocket, server } = options;
    if (server !== undefined && (fetch || websocket)) throw new TypeError('an app has a fetch handler or a remote server, not both');
    if (server !== undefined && (typeof server !== 'string' || !/^https?:\/\//.test(server))) {
      throw new TypeError('server takes an http:// or https:// address');
    }
    for (const [k, v] of Object.entries({ fetch, websocket })) {
      if (v !== undefined && typeof v !== 'function') throw new TypeError(`${k} must be a function`);
    }
    for (const k of ['width', 'height']) {
      const v = options[k];
      if (v !== undefined && !(Number.isInteger(v) && v >= 100 && v <= 16384)) throw new TypeError(`${k} is a size in pixels, 100 to 16384`);
    }
    this.#path = String(path);
    this.#options = options;
  }

  /**
   * Makes fn callable from the app as host/call "name" [args]. With fn alone,
   * the name is fn's own as a Trebol word (greetAll is greet-all). fn may be
   * async; what it gives goes back as JSON, and what it throws becomes a
   * Trebol error. Calls may end in any order.
   */
  expose(name, fn) {
    if (typeof name === 'function') [name, fn] = [word(name.name), name];
    if (typeof fn !== 'function' || !name) throw new TypeError('expose takes a name and a function, or a named function');
    this.#functions.set(name, fn);
    return fn;
  }

  /** Runs js in every page the window loads, before the page's scripts. Before run(). */
  init(js) {
    if (this.#running) throw new Error('init comes before run');
    this.#scripts.push(String(js));
  }

  /** The app's origin once the window is open (trebol://<name>/, or
   * https://<name>.trebol/ on Windows); null before. */
  get url() { return this.#url; }

  /** Shows the window. The promise ends when it closes, and fails when the
   * app cannot be opened. */
  run() {
    if (this.#running) return this.#running;
    const { title, width, height, debug, fetch, websocket, server } = this.#options;
    const args = [this.#path];
    if (title) args.push(String(title));
    args.push('--stdio');
    if (width) args.push('--width', String(width));
    if (height) args.push('--height', String(height));
    if (server) args.push('--server', server);
    const env = { ...process.env };
    if (debug) env.TREBOL_DEBUG = '1';
    else delete env.TREBOL_DEBUG;
    this.#running = new Promise((resolve, reject) => {
      const child = spawn(binary(), args, { env, stdio: ['pipe', 'pipe', 'inherit'], windowsHide: false });
      this.#child = child;
      child.stdin.on('error', () => {}); // the window went away first
      child.on('error', e => { this.#closed = true; reject(e); });
      let ready = false;
      const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
      lines.on('line', line => {
        let m;
        try { m = JSON.parse(line); } catch { return; }
        if (!ready && m.ready !== undefined) {
          ready = true;
          this.#url = m.ready;
          for (const js of this.#scripts) this.#send({ init: js });
          if (fetch || websocket) {
            this.#bridge = new Bridge(m.ready, { fetch, websocket },
              (id, status, value) => this.#answer(id, status, value),
              (name, data) => this.emit(name, data));
            this.#send({ fetch: true });
          }
          this.#send({ run: true });
        } else if (m.call !== undefined) {
          this.#call(m.call, m.request[0], m.request[1] || []);
        }
      });
      child.on('close', code => {
        this.#closed = true;
        this.#bridge?.close();
        if (code === 0) resolve();
        else reject(new Error(ready
          ? `trebol-desktop ended with code ${code}`
          : `trebol-desktop cannot open ${this.#path} (code ${code})`));
      });
    });
    return this.#running;
  }

  /** Sends the app an event, which it gets from host/next. False when the window is not open. */
  emit(name, data = null) {
    return this.#send({ emit: String(name), data: JSON.stringify(data ?? null) });
  }

  /** Runs js in the page. False when the window is not open. */
  eval(js) {
    return this.#send({ eval: String(js) });
  }

  /** Closes the window; run()'s promise then ends. */
  quit() {
    this.#send({ quit: true });
  }

  #send(message) {
    if (!this.#child || this.#closed || !this.#url) return false;
    this.#child.stdin.write(JSON.stringify(message) + '\n');
    return true;
  }

  #answer(id, status, value) {
    let json;
    try {
      json = JSON.stringify(value === undefined ? null : value);
    } catch (e) {
      [status, json] = [1, JSON.stringify(`the answer is not JSON: ${e.message}`)];
    }
    this.#send({ answer: id, status, json });
  }

  async #call(id, name, args) {
    if (this.#bridge?.handle(id, name, args)) return;
    const fn = this.#functions.get(name);
    if (!fn) return this.#answer(id, 1, `no host function named ${name}`);
    try {
      this.#answer(id, 0, await fn(...args));
    } catch (e) {
      this.#answer(id, 1, String(e && e.message !== undefined ? e.message : e));
    }
  }
}
