// The page's network answered in this process, with no port and no socket:
// the window's shim (python/trebol_desktop/shim.js) sends each fetch,
// XMLHttpRequest and WebSocket aimed at the app's own origin as host calls,
// and this turns them into a standard Request for the `fetch` handler and a
// Socket for the `websocket` handler. The protocol is the one the Python
// bridge (asgi.py) speaks:
//
//   call  __asgi [{id, method, path, query, headers, body (base64)}]
//         answered with {status, headers} as soon as the response starts;
//         its body follows as events __asgi {id, data (base64), end, error?}
//   call  __asgi-cancel [id]          the page dropped the request
//   call  __ws-open [{id, path, query, protocols, headers}]
//         answered with {accepted: true, protocol} or {accepted: false, code}
//   call  __ws-send [id, data, binary]   __ws-close [id, code, reason]
//         events __ws {id, type: "message", data, binary} | {id, type: "close", code, reason}

import { EventEmitter } from 'node:events';
import { Cookies } from './cookies.js';

const b64 = bytes => Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength).toString('base64');

export class Bridge {
  #cookies = new Cookies();
  #open = new Map();         // request id -> its AbortController
  #sockets = new Map();      // websocket id -> Socket
  // Each call from the page runs on a thread of its own in the window's
  // process, so a cancel or a close may come before the request or socket it ends.
  #earlyCancel = new Set();  // request ids
  #earlyClose = new Map();   // websocket id -> close code

  /** origin: the app's, with its final '/'. answer(callId, status, value)
   * ends a call; emit(name, data) sends the page an event. */
  constructor(origin, { fetch, websocket }, answer, emit) {
    this.origin = origin.replace(/\/$/, '');
    this.fetch = fetch;
    this.websocket = websocket;
    this.answer = answer;
    this.emit = emit;
  }

  /** Handles a call that belongs to the bridge; false for any other. */
  handle(callId, name, args) {
    switch (name) {
      case '__asgi': this.#request(callId, args[0]); return true;
      case '__asgi-cancel': this.#cancel(args[0]); this.answer(callId, 0, null); return true;
      case '__ws-open': this.#wsOpen(callId, args[0]); return true;
      case '__ws-send': this.#sockets.get(args[0])?._heard(args[1], args[2]); this.answer(callId, 0, null); return true;
      case '__ws-close': this.#wsClose(args[0], args[1], args[2]); this.answer(callId, 0, null); return true;
      default: return false;
    }
  }

  /** The window closed: requests still running are aborted, sockets closed (1001). */
  close() {
    for (const ctl of this.#open.values()) ctl.abort();
    for (const s of this.#sockets.values()) s._gone(1001, '');
  }

  // -- requests -------------------------------------------------------------

  #cancel(rid) {
    const ctl = this.#open.get(rid);
    if (ctl) ctl.abort();
    else this.#earlyCancel.add(rid);
  }

  async #request(callId, req) {
    const rid = req.id, ctl = new AbortController();
    this.#open.set(rid, ctl);
    if (this.#earlyCancel.delete(rid)) ctl.abort();
    let started = false;
    try {
      const headers = new Headers();
      for (const [k, v] of req.headers) {
        try { headers.append(k, v); } catch {} // a name or value Headers refuses
      }
      const cookie = this.#cookies.header(req.path);
      if (cookie && !headers.has('cookie')) headers.set('cookie', cookie);
      const plain = req.method === 'GET' || req.method === 'HEAD';
      const request = new Request(this.origin + req.path + (req.query ? '?' + req.query : ''), {
        method: req.method, headers, signal: ctl.signal,
        body: plain ? undefined : Buffer.from(req.body || '', 'base64'),
      });
      if (!this.fetch) throw new NotFound();
      const res = await this.fetch(request);
      if (!(res instanceof Response)) throw new TypeError('the fetch handler must give a Response');
      const out = [];
      for (const [k, v] of res.headers) {
        if (k === 'set-cookie') this.#cookies.store(v);
        else out.push([k, v]);
      }
      started = true;
      this.answer(callId, 0, { status: res.status, headers: out });
      if (res.body) {
        const reader = res.body.getReader();
        const stop = () => reader.cancel().catch(() => {});
        ctl.signal.addEventListener('abort', stop, { once: true });
        for (;;) {
          const { done, value } = await reader.read();
          if (done || ctl.signal.aborted) break;
          if (value?.byteLength) this.emit('__asgi', { id: rid, data: b64(value), end: false });
        }
        ctl.signal.removeEventListener('abort', stop);
      }
      this.emit('__asgi', { id: rid, data: '', end: true });
    } catch (e) {
      const status = e instanceof NotFound ? 404 : 500;
      if (status === 500 && !ctl.signal.aborted) console.error(e);
      if (!started) {
        this.answer(callId, 0, { status, headers: [['content-type', 'text/plain']] });
        const text = status === 404 ? 'Not Found' : 'Internal Server Error';
        this.emit('__asgi', { id: rid, data: Buffer.from(text).toString('base64'), end: true });
      } else {
        this.emit('__asgi', { id: rid, data: '', end: true, error: true });
      }
    } finally {
      this.#open.delete(rid);
    }
  }

  // -- websockets -----------------------------------------------------------

  #wsOpen(callId, req) {
    const sid = req.id;
    const headers = new Headers();
    for (const [k, v] of req.headers) {
      try { headers.append(k, v); } catch {}
    }
    const cookie = this.#cookies.header(req.path);
    if (cookie && !headers.has('cookie')) headers.set('cookie', cookie);
    const url = this.origin + req.path + (req.query ? '?' + req.query : '');
    const socket = new Socket(this, callId, sid, url, req, headers);
    if (!this.websocket) return socket.close(1006);
    this.#sockets.set(sid, socket);
    if (this.#earlyClose.has(sid)) {
      const code = this.#earlyClose.get(sid);
      this.#earlyClose.delete(sid);
      return socket._gone(code, '');
    }
    const fail = e => {
      console.error(e);
      socket.close(1011);
    };
    try {
      const r = this.websocket(socket);
      if (r && typeof r.then === 'function') r.then(undefined, fail);
    } catch (e) {
      fail(e);
    }
  }

  #wsClose(sid, code, reason) {
    const s = this.#sockets.get(sid);
    if (s) s._gone(code, reason || '');
    else this.#earlyClose.set(sid, code);
  }

  _forget(sid) { this.#sockets.delete(sid); }
}

class NotFound extends Error {}

/** One WebSocket the page opened to the app's own origin. Call accept() to
 * take it (or close() to refuse it); then send() and close(), and listen to
 * 'message' (a string, or a Uint8Array for binary) and 'close' (code, reason). */
export class Socket extends EventEmitter {
  #bridge; #callId; #state = 'connecting';

  constructor(bridge, callId, id, url, req, headers) {
    super();
    this.#bridge = bridge;
    this.#callId = callId;
    this.id = id;
    this.url = url;
    this.path = req.path;
    this.query = req.query;
    this.protocols = req.protocols || [];
    this.headers = headers;
    this.protocol = '';
  }

  /** 'connecting', 'open' or 'closed'. */
  get state() { return this.#state; }

  /** Takes the socket; protocol is one of this.protocols, or none. */
  accept(protocol = '') {
    if (this.#state !== 'connecting') return;
    this.#state = 'open';
    this.protocol = protocol;
    this.#bridge.answer(this.#callId, 0, { accepted: true, protocol });
  }

  /** Sends the page a message: a string is text, bytes are binary. */
  send(data) {
    if (this.#state !== 'open') return false;
    if (typeof data === 'string') {
      this.#bridge.emit('__ws', { id: this.id, type: 'message', data, binary: false });
    } else {
      const bytes = ArrayBuffer.isView(data) ? data : new Uint8Array(data);
      this.#bridge.emit('__ws', { id: this.id, type: 'message', data: b64(bytes), binary: true });
    }
    return true;
  }

  /** Closes the socket; before accept() it refuses it. */
  close(code = 1000, reason = '') {
    if (this.#state === 'closed') return;
    const was = this.#state;
    this.#state = 'closed';
    this.#bridge._forget(this.id);
    if (was === 'connecting') this.#bridge.answer(this.#callId, 0, { accepted: false, code: code === 1000 ? 1006 : code });
    else this.#bridge.emit('__ws', { id: this.id, type: 'close', code, reason });
  }

  _heard(data, binary) {
    if (this.#state !== 'open') return;
    this.emit('message', binary ? new Uint8Array(Buffer.from(data, 'base64')) : data);
  }

  /** The page closed it, or the window went away. */
  _gone(code, reason) {
    if (this.#state === 'closed') return;
    const was = this.#state;
    this.#state = 'closed';
    this.#bridge._forget(this.id);
    if (was === 'connecting') this.#bridge.answer(this.#callId, 0, { accepted: false, code: 1006 });
    this.emit('close', code, reason);
  }
}
