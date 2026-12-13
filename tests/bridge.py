"""The ASGI bridge with no window: python3 tests/bridge.py

Every call from the page runs in a thread of its own, so a cancel can reach
the bridge before the request it cancels, and a websocket's close before its
open. Both must still end what they name. Exits 0 when all pass, 1 otherwise.
"""

import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
from trebol_desktop.asgi import Bridge  # noqa: E402

seen = {"http": threading.Event(), "ws": threading.Event()}


async def asgi(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            m = await receive()
            await send({"type": m["type"] + ".complete"})
            if m["type"] == "lifespan.shutdown":
                return
    if scope["type"] == "http":
        while (await receive())["type"] != "http.disconnect":
            pass
        seen["http"].set()
    if scope["type"] == "websocket":
        await receive()  # websocket.connect
        m = await receive()
        if m["type"] == "websocket.disconnect" and m["code"] == 3001:
            seen["ws"].set()


bridge = Bridge(asgi, "test", lambda *a: None, lambda *a: None)
bridge.cancel(1)
bridge.request("c1", {"id": 1, "method": "GET", "path": "/", "query": "", "headers": [], "body": ""})
bridge.ws_close(2, 3001)
bridge.ws_open("c2", {"id": 2, "path": "/ws", "query": "", "headers": [], "protocols": []})
failed = 0
for what, key in (("a cancel before its request ends the request", "http"),
                  ("a close before its websocket opens ends the websocket", "ws")):
    ok = seen[key].wait(5)
    failed += not ok
    print("PASS" if ok else "FAIL", what)
bridge.close()
sys.exit(1 if failed else 0)
