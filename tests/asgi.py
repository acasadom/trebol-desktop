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

seen = {"lifespan": [], "disconnected": threading.Event(), "ports": 0}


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
  await run('other-origin', async () => { try { await fetch('https://invalid.invalid/'); return 'no error'; } catch { return 'failed'; } });
  window.__trebol_host('report', [r]);
}, 300));
"""

folder = tempfile.mkdtemp()
APP = 'Trebol [title: "asgi"]\nview [text "asgi"]\n'
with open(os.path.join(folder, "app.trb"), "w") as f:
    f.write(APP)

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
check("lifespan started and stopped", seen["lifespan"] == ["lifespan.startup", "lifespan.shutdown"], seen["lifespan"])
sys.stdout.flush()
os._exit(0 if all(checks) and checks else 1)
