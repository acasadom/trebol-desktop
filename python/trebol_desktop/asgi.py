"""Runs an ASGI app in this process for the window's page: no port, no socket.

The page's shim (shim.js) sends each request as one host call; the app's
answer comes back as the call's value (status and headers, as soon as the app
sends them) and its body as `__asgi` events, chunk by chunk, so a streaming
response (server-sent events) reaches the page as it is written.
"""

import asyncio
import base64
import sys
import threading
import traceback


class Cookies:
    """The app's own cookie jar: what the server sets, the page never sees
    (as with HttpOnly cookies), and it goes back on every later request."""

    def __init__(self):
        self._jar = {}  # (name, path) -> value

    def store(self, header):
        first, *attrs = [p.strip() for p in header.split(";")]
        if "=" not in first:
            return
        name, value = first.split("=", 1)
        path, gone = "/", False
        for attr in attrs:
            key, _, val = attr.partition("=")
            key = key.lower()
            if key == "path" and val:
                path = val
            elif key == "max-age":
                try:
                    gone = gone or int(val) <= 0
                except ValueError:
                    pass
            elif key == "expires" and not gone:
                import email.utils
                import time
                when = email.utils.parsedate_to_datetime(val) if val else None
                gone = when is not None and when.timestamp() <= time.time()
        if gone:
            self._jar.pop((name, path), None)
        else:
            self._jar[(name, path)] = value

    def header(self, path):
        pairs = [(len(p), n, v) for (n, p), v in self._jar.items()
                 if path == p or path.startswith(p if p.endswith("/") else p + "/")]
        return "; ".join(f"{n}={v}" for _, n, v in sorted(pairs, reverse=True))


class Bridge:
    def __init__(self, asgi, name, answer, emit):
        self._asgi = asgi
        self._name = name
        self._answer = answer  # (call id, ok, value)
        self._emit = emit      # (event name, data)
        self._cookies = Cookies()
        self._open = {}        # request id -> its disconnect event
        # Each call from the page runs in a thread of its own, so a cancel or a
        # close may come before the request or socket it ends: these remember it.
        self._early_cancel = set()  # request ids
        self._early_close = {}      # websocket id -> close code
        self._socks = {}       # websocket id -> its inbox (asyncio.Queue)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._lifespan = None
        asyncio.run_coroutine_threadsafe(self._start_lifespan(), self._loop).result()

    # -- lifespan -----------------------------------------------------------

    async def _start_lifespan(self):
        self._events = asyncio.Queue()
        started = self._loop.create_future()
        self._stopped = self._loop.create_future()

        async def receive():
            return await self._events.get()

        async def send(message):
            kind = message["type"]
            if kind == "lifespan.startup.complete" and not started.done():
                started.set_result(True)
            elif kind == "lifespan.startup.failed" and not started.done():
                started.set_exception(RuntimeError(message.get("message", "startup failed")))
            elif kind == "lifespan.shutdown.complete" and not self._stopped.done():
                self._stopped.set_result(True)

        async def run():
            try:
                await self._asgi({"type": "lifespan", "asgi": {"version": "3.0", "spec_version": "2.0"}}, receive, send)
            except BaseException as e:
                # an app without lifespan support raises on it: that is allowed
                if not started.done():
                    started.set_result(False)
                elif not isinstance(e, asyncio.CancelledError):
                    traceback.print_exc()
            finally:
                if not self._stopped.done():
                    self._stopped.set_result(False)

        self._lifespan = self._loop.create_task(run())
        await self._events.put({"type": "lifespan.startup"})
        if not await started:
            self._lifespan = None

    def close(self):
        async def stop():
            if self._lifespan is not None:
                await self._events.put({"type": "lifespan.shutdown"})
                try:
                    await asyncio.wait_for(self._stopped, 5)
                except asyncio.TimeoutError:
                    pass
            for gone in self._open.values():
                gone.set()
            for inbox in self._socks.values():
                inbox.put_nowait({"type": "websocket.disconnect", "code": 1001})
        try:
            asyncio.run_coroutine_threadsafe(stop(), self._loop).result(10)
        except Exception:
            traceback.print_exc()
        self._loop.call_soon_threadsafe(self._loop.stop)

    # -- requests -----------------------------------------------------------

    def request(self, call_id, req):
        """Starts a request; the call is answered when the app starts its response."""
        asyncio.run_coroutine_threadsafe(self._http(call_id, req), self._loop)

    def cancel(self, rid):
        def go():
            gone = self._open.get(rid)
            if gone is not None:
                gone.set()
            else:
                self._early_cancel.add(rid)
        self._loop.call_soon_threadsafe(go)

    async def _http(self, call_id, req):
        rid = req["id"]
        gone = asyncio.Event()
        self._open[rid] = gone
        if rid in self._early_cancel:
            self._early_cancel.discard(rid)
            gone.set()
        body = base64.b64decode(req["body"]) if req.get("body") else b""
        headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in req["headers"]]
        cookie = self._cookies.header(req["path"])
        if cookie and not any(k == b"cookie" for k, _ in headers):
            headers.append((b"cookie", cookie.encode("latin-1")))
        host = next((v.decode("latin-1") for k, v in headers if k == b"host"), self._name)
        scope = {
            "type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
            "method": req["method"], "scheme": "https", "path": req["path"],
            "raw_path": req["path"].encode("latin-1", "replace"), "query_string": req["query"].encode("latin-1"),
            "root_path": "", "headers": headers, "client": ("127.0.0.1", 0), "server": (host, 443),
        }
        state = {"started": False, "done": False, "sent": False}

        async def receive():
            if not state["sent"]:
                state["sent"] = True
                return {"type": "http.request", "body": body, "more_body": False}
            await gone.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            kind = message["type"]
            if kind == "http.response.start":
                if state["started"]:
                    return
                state["started"] = True
                out = []
                for k, v in message.get("headers", []):
                    k, v = k.decode("latin-1"), v.decode("latin-1")
                    if k.lower() == "set-cookie":
                        self._cookies.store(v)
                    else:
                        out.append([k, v])
                self._answer(call_id, True, {"status": message["status"], "headers": out})
            elif kind == "http.response.body":
                if not state["started"] or state["done"]:
                    return
                data = message.get("body", b"")
                more = message.get("more_body", False)
                if data or not more:
                    self._emit("__asgi", {"id": rid, "data": base64.b64encode(data).decode("ascii") if data else "", "end": not more})
                if not more:
                    state["done"] = True

        try:
            await self._asgi(scope, receive, send)
        except BaseException as e:
            if not isinstance(e, asyncio.CancelledError):
                traceback.print_exc(file=sys.stderr)
            if not state["started"]:
                self._answer(call_id, True, {"status": 500, "headers": [["content-type", "text/plain"]]})
                self._emit("__asgi", {"id": rid, "data": base64.b64encode(b"Internal Server Error").decode("ascii"), "end": True})
            elif not state["done"]:
                state["done"] = True
                self._emit("__asgi", {"id": rid, "data": "", "end": True, "error": True})
        else:
            if not state["started"]:
                self._answer(call_id, True, {"status": 500, "headers": []})
                self._emit("__asgi", {"id": rid, "data": "", "end": True})
            elif not state["done"]:
                state["done"] = True
                self._emit("__asgi", {"id": rid, "data": "", "end": True})
        finally:
            self._open.pop(rid, None)
            gone.set()

    # -- websockets ---------------------------------------------------------

    def ws_open(self, call_id, req):
        """Starts a websocket; the call is answered when the app accepts or closes."""
        asyncio.run_coroutine_threadsafe(self._ws(call_id, req), self._loop)

    def ws_send(self, sid, data, binary):
        def go():
            inbox = self._socks.get(sid)
            if inbox is not None:
                inbox.put_nowait({"type": "websocket.receive", "bytes": base64.b64decode(data)} if binary
                                 else {"type": "websocket.receive", "text": data})
        self._loop.call_soon_threadsafe(go)

    def ws_close(self, sid, code):
        def go():
            inbox = self._socks.get(sid)
            if inbox is not None:
                inbox.put_nowait({"type": "websocket.disconnect", "code": code})
            else:
                self._early_close[sid] = code
        self._loop.call_soon_threadsafe(go)

    async def _ws(self, call_id, req):
        sid = req["id"]
        inbox = asyncio.Queue()
        self._socks[sid] = inbox
        inbox.put_nowait({"type": "websocket.connect"})
        if sid in self._early_close:
            inbox.put_nowait({"type": "websocket.disconnect", "code": self._early_close.pop(sid)})
        headers = [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in req["headers"]]
        cookie = self._cookies.header(req["path"])
        if cookie and not any(k == b"cookie" for k, _ in headers):
            headers.append((b"cookie", cookie.encode("latin-1")))
        host = next((v.decode("latin-1") for k, v in headers if k == b"host"), self._name)
        scope = {
            "type": "websocket", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
            "scheme": "wss", "path": req["path"], "raw_path": req["path"].encode("latin-1", "replace"),
            "query_string": req["query"].encode("latin-1"), "root_path": "", "headers": headers,
            "client": ("127.0.0.1", 0), "server": (host, 443), "subprotocols": list(req.get("protocols", [])),
        }
        state = {"answered": False, "closed": False}

        def answer(value):
            if not state["answered"]:
                state["answered"] = True
                self._answer(call_id, True, value)

        async def receive():
            return await inbox.get()

        async def send(message):
            kind = message["type"]
            if kind == "websocket.accept":
                for k, v in message.get("headers", []):
                    if k.decode("latin-1").lower() == "set-cookie":
                        self._cookies.store(v.decode("latin-1"))
                answer({"accepted": True, "protocol": message.get("subprotocol") or ""})
            elif kind == "websocket.close":
                if state["closed"]:
                    return
                state["closed"] = True
                code = message.get("code", 1000)
                if not state["answered"]:
                    answer({"accepted": False, "code": 1006 if code == 1000 else code})
                else:
                    self._emit("__ws", {"id": sid, "type": "close", "code": code, "reason": message.get("reason") or ""})
            elif kind == "websocket.send" and state["answered"] and not state["closed"]:
                if message.get("bytes") is not None:
                    data = base64.b64encode(message["bytes"]).decode("ascii")
                    self._emit("__ws", {"id": sid, "type": "message", "data": data, "binary": True})
                else:
                    self._emit("__ws", {"id": sid, "type": "message", "data": message.get("text") or "", "binary": False})

        try:
            await self._asgi(scope, receive, send)
        except BaseException as e:
            if not isinstance(e, asyncio.CancelledError):
                traceback.print_exc(file=sys.stderr)
            answer({"accepted": False, "code": 1011})
            if not state["closed"]:
                state["closed"] = True
                self._emit("__ws", {"id": sid, "type": "close", "code": 1011, "reason": ""})
        else:
            answer({"accepted": False, "code": 1006})
            if not state["closed"]:
                state["closed"] = True
                self._emit("__ws", {"id": sid, "type": "close", "code": 1000, "reason": ""})
        finally:
            self._socks.pop(sid, None)
