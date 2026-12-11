"""Checks that the page's requests are answered by an ASGI app in this process:

    python3 tests/asgi.py

A hand-written ASGI app (no framework) answers fetch calls of the page to its
own origin: a GET with a query, a POST body byte for byte, the cookie the
server sets (the page never sees it, the next request carries it), a response
that streams, an error in the app (a 500, the page still works), an abort in
the middle of a stream (the app is told), a redirect, and a file of the app
that still comes as a file. No port is open. Exits 0 when all pass, 1 otherwise.
"""

import json
import os
import sys
import tempfile
import threading

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from trebol_desktop import App  # noqa: E402

seen = {"lifespan": [], "disconnected": threading.Event(), "ws-gone": threading.Event(), "ports": 0}


async def asgi(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            m = await receive()
            seen["lifespan"].append(m["type"])
            await send({"type": m["type"] + ".complete"})
            if m["type"] == "lifespan.shutdown":
                return
    path = scope["path"]
    headers = dict(scope["headers"])
    if scope["type"] == "websocket":
        await receive()  # websocket.connect
        if path == "/ws/refuse":
            await send({"type": "websocket.close", "code": 4403})
            return
        await send({"type": "websocket.accept", "subprotocol": scope["subprotocols"][0] if scope["subprotocols"] else None})
        await send({"type": "websocket.send", "text": "hello " + scope["query_string"].decode() + " " + headers.get(b"cookie", b"nocookie").decode()})
        while True:
            m = await receive()
            if m["type"] == "websocket.disconnect":
                seen["ws-disconnect"] = m.get("code")
                seen["ws-gone"].set()
                return
            if m.get("bytes") is not None:
                await send({"type": "websocket.send", "bytes": m["bytes"][::-1]})
            elif m["text"] == "bye":
                await send({"type": "websocket.close", "code": 4001})
                return
            else:
                await send({"type": "websocket.send", "text": m["text"].upper()})

    async def body():
        out = b""
        while True:
            m = await receive()
            out += m.get("body", b"")
            if not m.get("more_body"):
                return out

    async def reply(status, data, extra=(), kind=b"text/plain"):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", kind), *extra]})
        await send({"type": "http.response.body", "body": data})

    if path == "/api/echo":
        data = await body()
        info = {"method": scope["method"], "query": scope["query_string"].decode(), "len": len(data),
                "hex": data.hex(), "type": headers.get(b"content-type", b"").decode(),
                "host": headers.get(b"host", b"").decode()}
        await reply(200, json.dumps(info).encode(), kind=b"application/json")
    elif path == "/api/login":
        await reply(200, b"ok", [(b"set-cookie", b"sid=abc123; Path=/; HttpOnly"), (b"set-cookie", b"theme=dark; Path=/")])
    elif path == "/api/who":
        await reply(200, headers.get(b"cookie", b"none"))
    elif path == "/api/logout":
        await reply(200, b"bye", [(b"set-cookie", b"sid=; Path=/; Max-Age=0")])
    elif path == "/api/stream":
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        for n in range(3):
            await send({"type": "http.response.body", "body": f"data: {n}\n\n".encode(), "more_body": True})
        await send({"type": "http.response.body", "body": b"", "more_body": False})
    elif path == "/api/forever":
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        await send({"type": "http.response.body", "body": b"data: first\n\n", "more_body": True})
        while (await receive())["type"] != "http.disconnect":
            pass
        seen["disconnected"].set()
    elif path == "/api/pic.svg":
        await reply(200, b'<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20"><rect width="30" height="20"/></svg>', kind=b"image/svg+xml")
    elif path == "/api/boom":
        raise ValueError("on purpose")
    elif path == "/api/old":
        await reply(302, b"", [(b"location", b"/api/echo?moved=1")])
    else:
        await reply(404, b"no such route")


PAGE = r"""
addEventListener('load', () => setTimeout(async () => {
  const r = {};
  const text = async res => [res.status, await res.text()];
  const run = async (name, fn) => { try { r[name] = await fn(); } catch (e) { r[name] = 'ERR ' + e; } };
  await run('get', async () => (await fetch('/api/echo?a=1&b=two')).json());
  await run('post', async () => (await fetch('/api/echo', { method: 'POST', body: new Uint8Array([0, 255, 16, 128]),
                                    headers: { 'content-type': 'application/octet-stream' } })).json());
  await run('json', async () => (await fetch('/api/echo', { method: 'POST', body: JSON.stringify({ x: 'é' }),
                                    headers: { 'content-type': 'application/json' } })).json());
  await run('cookie0', async () => text(await fetch('/api/who')));
  await run('login', async () => text(await fetch('/api/login')));
  await run('cookie1', async () => text(await fetch('/api/who')));
  r.visible = document.cookie;
  await run('logout', async () => text(await fetch('/api/logout')));
  await run('cookie2', async () => text(await fetch('/api/who')));
  await run('stream', async () => {
    const res = await fetch('/api/stream');
    const got = [], reader = res.body.getReader(), dec = new TextDecoder();
    for (;;) { const { done, value } = await reader.read(); if (done) break; got.push(dec.decode(value)); }
    return [res.status, res.headers.get('content-type'), got.join('')];
  });
  await run('abort', async () => {
    const ctl = new AbortController();
    const res = await fetch('/api/forever', { signal: ctl.signal });
    const reader = res.body.getReader();
    const first = new TextDecoder().decode((await reader.read()).value);
    ctl.abort();
    let end;
    try { await reader.read(); end = 'read ended'; } catch (e) { end = e.name; }
    return [first, end];
  });
  await run('boom', async () => text(await fetch('/api/boom')));
  await run('after-boom', async () => text(await fetch('/api/who')));
  await run('redirect', async () => (await fetch('/api/old')).json());
  await run('missing', async () => text(await fetch('/nothing')));
  await run('file', async () => text(await fetch('/app.trb')));
  const xhr = (method, url, body, type, headers = {}) => new Promise(resolve => {
    const x = new XMLHttpRequest(), log = [];
    x.open(method, url);
    for (const k in headers) x.setRequestHeader(k, headers[k]);
    x.withCredentials = true;
    x.responseType = type;
    x.upload.onprogress = e => log.push('up ' + e.loaded + '/' + e.total);
    x.onprogress = e => log.push('down');
    x.onload = () => resolve({ status: x.status, ct: x.getResponseHeader('content-type'), log,
      body: type === 'arraybuffer' ? [...new Uint8Array(x.response)].map(b => b.toString(16)).join('') : x.response,
      all: x.getAllResponseHeaders().toLowerCase().includes('content-type: application/json') });
    x.onerror = () => resolve('error');
    x.onabort = () => resolve('abort');
    x.send(body);
  });
  await run('xhr-get', () => xhr('GET', '/api/echo?q=1', null, 'json'));
  await run('xhr-post', () => xhr('POST', '/api/echo', new Uint8Array([1, 2, 3]), 'arraybuffer', { 'content-type': 'application/octet-stream' }));
  await run('xhr-file', () => xhr('GET', '/app.trb', null, 'text'));
  await run('xhr-abort', () => new Promise(resolve => {
    const x = new XMLHttpRequest();
    x.open('GET', '/api/forever');
    x.onprogress = () => x.abort();
    x.onabort = () => resolve('abort');
    x.onerror = () => resolve('error');
    x.send();
  }));
  await run('xhr-other', () => new Promise(resolve => {
    const x = new XMLHttpRequest();
    x.open('GET', 'https://invalid.invalid/');
    x.onload = () => resolve('loaded');
    x.onerror = () => resolve('error');
    x.send();
  }));
  const socket = (path, protocols) => new Promise(resolve => {
    const w = new WebSocket('ws://' + location.host + path, protocols), log = [];
    w.binaryType = 'arraybuffer';
    w.onerror = () => log.push('error');
    w.onclose = e => { log.push('close ' + e.code); resolve(log); };
    w.onopen = () => {
      log.push('open ' + w.protocol);
      w.send('abc');
      w.send(new Uint8Array([1, 2, 3]));
      w.send('bye');
    };
    w.onmessage = e => log.push(typeof e.data === 'string' ? e.data : 'bin ' + [...new Uint8Array(e.data)].join());
  });
  await run('ws-talk', () => socket('/ws/echo?x=1', ['chat']));
  await run('ws-refused', () => socket('/ws/refuse'));
  await run('ws-client-close', () => new Promise(resolve => {
    const w = new WebSocket('ws://' + location.host + '/ws/echo');
    const log = [];
    w.onmessage = () => w.close(3001);
    w.onclose = e => resolve([w.readyState, e.code]);
  }));
  await run('picture', async () => {
    const find = () => {
      const all = [];
      const walk = root => root.querySelectorAll('*').forEach(e => { all.push(e); if (e.shadowRoot) walk(e.shadowRoot); });
      walk(document);
      return all.filter(e => e.tagName === 'IMG');
    };
    for (let i = 0; i < 100; i++) {
      const imgs = find();
      if (imgs.length === 2 && imgs[0].src.startsWith('blob:') && imgs[0].naturalWidth > 0) {
        return [imgs[0].naturalWidth, imgs[1].getAttribute('src')];
      }
      await new Promise(r => setTimeout(r, 100));
    }
    return find().map(i => i.getAttribute('src'));
  });
  await run('other-origin', async () => { try { await fetch('https://invalid.invalid/'); return 'no error'; } catch { return 'failed'; } });
  window.__trebol_host('report', [r]);
}, 300));
"""

folder = tempfile.mkdtemp()
APP = 'Trebol [title: "asgi"]\nview [text "asgi" image %api/pic.svg "a picture" 30x20 image %logo.svg "a file" 30x20]\n'
with open(os.path.join(folder, "app.trb"), "w", newline="") as f:
    f.write(APP)
with open(os.path.join(folder, "logo.svg"), "w") as f:
    f.write('<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20"/>')

app = App(folder, asgi=asgi)
app.init(PAGE)
host = app.url.split("//", 1)[1].rstrip("/")
answer = {}


@app.expose
def report(r):
    answer.update(r)
    app.quit()


threading.Timer(40, app.quit).start()
app.run()

checks = []


def check(what, ok, got=""):
    checks.append(ok)
    print("PASS" if ok else "FAIL", what, "" if ok else repr(got))


r = answer
get = r.get("get", {})
check("GET carries the query and the page's host", isinstance(get, dict) and get.get("method") == "GET"
      and get.get("query") == "a=1&b=two" and get.get("host") == host, get)
check("a POST body arrives byte for byte", r.get("post", {}).get("hex") == "00ff1080"
      and r["post"].get("type") == "application/octet-stream", r.get("post"))
check("a JSON body arrives in UTF-8", r.get("json", {}).get("len") == len('{"x":"é"}'.encode()), r.get("json"))
check("no cookie at first", r.get("cookie0") == [200, "none"], r.get("cookie0"))
check("the cookies the server sets go back", r.get("cookie1") == [200, "sid=abc123; theme=dark"]
      or r.get("cookie1") == [200, "theme=dark; sid=abc123"], r.get("cookie1"))
check("the page does not see the cookies", r.get("visible") == "", r.get("visible"))
check("Max-Age=0 deletes a cookie", r.get("cookie2") == [200, "theme=dark"], r.get("cookie2"))
check("a streaming response arrives whole", r.get("stream") == [200, "text/event-stream", "data: 0\n\ndata: 1\n\ndata: 2\n\n"], r.get("stream"))
check("an abort ends the read in the page", r.get("abort") == ["data: first\n\n", "AbortError"], r.get("abort"))
check("an abort tells the app", seen["disconnected"].wait(5))
check("an error in the app is a 500", r.get("boom") == [500, "Internal Server Error"], r.get("boom"))
check("the app still answers after an error", r.get("after-boom", [0])[0] == 200, r.get("after-boom"))
check("a redirect is followed", r.get("redirect", {}).get("query") == "moved=1", r.get("redirect"))
check("an unknown route is the app's 404", r.get("missing") == [404, "no such route"], r.get("missing"))
check("a file of the app is still the file", r.get("file") == [200, APP], r.get("file"))
check("other origins are left alone", r.get("other-origin") == "failed", r.get("other-origin"))
check("XHR GET: json response, headers, progress", r.get("xhr-get", {}).get("status") == 200
      and r["xhr-get"].get("body", {}).get("query") == "q=1" and r["xhr-get"].get("all") is True
      and "down" in r["xhr-get"].get("log", []), r.get("xhr-get"))
check("XHR POST: body byte for byte, upload progress", r.get("xhr-post", {}).get("status") == 200
      and r["xhr-post"].get("log", [])[:1] == ["up 3/3"] and '"hex": "010203"'.encode().hex() in r["xhr-post"].get("body", ""), r.get("xhr-post"))
check("XHR reads a file of the app", r.get("xhr-file") is not None and r["xhr-file"].get("body") == APP, r.get("xhr-file"))
check("XHR abort", r.get("xhr-abort") == "abort", r.get("xhr-abort"))
check("XHR to another origin is the real one", r.get("xhr-other") == "error", r.get("xhr-other"))
check("a websocket talks both ways, text and binary, with subprotocol and cookies",
      r.get("ws-talk") == ["open chat", "hello x=1 theme=dark", "ABC", "bin 3,2,1", "close 4001"], r.get("ws-talk"))
check("a refused websocket is an error and a close", r.get("ws-refused") == ["error", "close 1006"] or r.get("ws-refused") == ["error", "close 4403"], r.get("ws-refused"))
check("the page closing a websocket tells the app", r.get("ws-client-close") == [3, 3001]
      and seen["ws-gone"].wait(5) and seen.get("ws-disconnect") == 3001, (r.get("ws-client-close"), seen.get("ws-disconnect")))
check("a picture from the API is shown from a blob; a file of the app stays as it is",
      r.get("picture") == [30, "logo.svg"], r.get("picture"))
check("lifespan started and stopped", seen["lifespan"] == ["lifespan.startup", "lifespan.shutdown"], seen["lifespan"])
sys.stdout.flush()
os._exit(0 if all(checks) and checks else 1)
