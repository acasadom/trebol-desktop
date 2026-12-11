// The page's network, answered by the Python program (an ASGI app) with no
// socket: fetch, XMLHttpRequest and WebSocket aimed at the app's own origin
// go through the host bridge to `App(..., asgi=app)`. Files of the app still
// come from the app itself (a GET whose file exists is that file); every
// other request, and every non-GET, goes to the ASGI app. Other origins are
// left to the browser.
(() => {
  if (window.__trebol_shim) return;
  window.__trebol_shim = true;
  const host = (name, args) => window.__trebol_host(name, args);
  const origFetch = window.fetch.bind(window);
  const streams = new Map();
  let ids = 0, listening = false;

  const toB64 = bytes => {
    let s = '';
    for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  };
  const fromB64 = text => {
    const s = atob(text), out = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) out[i] = s.charCodeAt(i);
    return out;
  };
  window.__trebol_b64 = { encode: toB64, decode: fromB64 };

  const listen = () => {
    if (listening) return;
    listening = true;
    window.__trebol_on('__asgi', e => {
      const s = streams.get(e.id);
      if (!s) return;
      if (e.data) s.controller.enqueue(fromB64(e.data));
      if (e.end) {
        streams.delete(e.id);
        if (e.error) s.controller.error(new TypeError('network error')); else s.controller.close();
      }
    });
  };

  const aborted = () => new DOMException('The operation was aborted.', 'AbortError');
  const noBody = status => status === 204 || status === 205 || status === 304 || (status >= 100 && status < 200);

  // One request to the ASGI app. Gives a Response whose body is read as the app sends it.
  async function viaAsgi(req, bytes) {
    listen();
    if (req.signal.aborted) throw aborted();
    const id = ++ids, url = new URL(req.url);
    let controller;
    const body = new ReadableStream({
      start: c => { controller = c; },
      cancel: () => { streams.delete(id); host('__asgi-cancel', [id]).catch(() => {}); },
    });
    streams.set(id, { controller });
    const headers = [['host', location.host]];
    req.headers.forEach((v, k) => headers.push([k, v]));
    const onAbort = () => {
      if (!streams.delete(id)) return;
      host('__asgi-cancel', [id]).catch(() => {});
      try { controller.error(aborted()); } catch {}
    };
    req.signal.addEventListener('abort', onAbort, { once: true });
    let head;
    try {
      head = await host('__asgi', [{
        id, method: req.method, path: url.pathname, query: url.search.slice(1), headers,
        body: bytes && bytes.length ? toB64(bytes) : '',
      }]);
    } catch (e) {
      streams.delete(id);
      throw new TypeError('network error: ' + (e && e.message || e));
    }
    if (req.signal.aborted) throw aborted();
    const res = new Response(noBody(head.status) || req.method === 'HEAD' ? null : body, {
      status: head.status, headers: new Headers(head.headers),
    });
    Object.defineProperty(res, 'url', { value: req.url });
    return res;
  }

  window.fetch = async function (input, init) {
    const req = new Request(input, init);
    if (new URL(req.url).origin !== location.origin) return origFetch(req);
    const get = req.method === 'GET' || req.method === 'HEAD';
    if (get) {
      const file = await origFetch(req.clone());
      if (file.status !== 404) return file;
    }
    const bytes = get ? null : new Uint8Array(await req.clone().arrayBuffer());
    const res = await viaAsgi(req, bytes);
    const where = res.headers.get('location');
    if (req.redirect === 'follow' && where && [301, 302, 303, 307, 308].includes(res.status)) {
      const next = new URL(where, req.url).href;
      const plain = res.status === 303 || ((res.status === 301 || res.status === 302) && !get);
      return window.fetch(plain
        ? new Request(next, { method: 'GET', headers: req.headers, signal: req.signal })
        : new Request(next, req));
    }
    return res;
  };
})();
