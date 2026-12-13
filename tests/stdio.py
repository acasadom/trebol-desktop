"""The executable driven through its standard input and output (--stdio), as
the Node.js package drives it: python3 tests/stdio.py

Opens examples/hello as a child process. A script in the page calls the host
(two slow calls answered out of order, one failing), fetches a path of its
own origin that the parent answers ({"fetch":true}), waits for an event the
parent sends, then reports; the parent checks the report and quits the window.
Exits 0 when all pass, 1 otherwise. Needs `make build`.
"""

import base64
import json
import os
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
EXE = os.path.join(ROOT, "zig-out", "bin", "trebol-desktop.exe" if sys.platform == "win32" else "trebol-desktop")

DRIVER = r"""
addEventListener('load', async () => {
  const call = (n, a) => window.__trebol_host(n, a);
  const r = {};
  const first = call('slow', ['a']), second = call('quick', ['b']);
  r.calls = [await first, await second];
  try { await call('fails', []); r.fails = 'no'; } catch (e) { r.fails = String(e.message || e); }
  const res = await fetch('/api/echo?x=1', { method: 'POST', body: 'hello' });
  r.fetch = [res.status, res.headers.get('x-made-by'), await res.text()];
  r.event = await new Promise(ok => window.__trebol_on('tick', d => ok(d)));
  call('report', [r]);
});
"""

failed = 0


def check(what, ok, got):
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", what, "" if ok else repr(got))


child = subprocess.Popen([EXE, os.path.join(ROOT, "examples", "hello"), "--stdio"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")


def send(**m):
    child.stdin.write(json.dumps(m) + "\n")
    child.stdin.flush()


def answer(id, value, status=0):
    send(answer=id, status=status, json=json.dumps(value))


ready = json.loads(child.stdout.readline())
check("the first line is the app's origin", ready.get("ready", "").endswith("/"), ready)
send(init=DRIVER)
send(fetch=True)
send(run=True)
held = {}
report = None
for line in child.stdout:
    m = json.loads(line)
    id, (name, args) = m["call"], m["request"]
    if name in ("slow", "quick"):
        held[name] = (id, args[0] * (2 if name == "slow" else 3))
        if len(held) == 2:  # both in flight: the later caller is answered first
            answer(*held["quick"])
            answer(*held["slow"])
    elif name == "fails":
        answer(id, "on purpose", status=1)
    elif name == "__asgi":
        req = args[0]
        body = base64.b64decode(req["body"]).decode()
        answer(id, {"status": 201, "headers": [["x-made-by", "parent"]]})
        text = f"{req['method']} {req['path']}?{req['query']} {body}"
        send(emit="__asgi", data=json.dumps({"id": req["id"], "data": base64.b64encode(text.encode()).decode(), "end": True}))
        send(emit="tick", data=json.dumps({"n": 1}))
    elif name == "report":
        report = args[0]
        answer(id, None)
        send(quit=True)
check("calls answered out of order reach their callers", report and report["calls"] == ["aa", "bbb"], report)
check("a failed call is a Trebol error", report and "on purpose" in report["fails"], report)
check("a fetch of the app's origin is answered by the parent", report and report["fetch"] == [201, "parent", "POST /api/echo?x=1 hello"], report)
check("an event from the parent reaches the page", report and report["event"] == {"n": 1}, report)
check("the window closes on quit", child.wait(10) == 0, child.returncode)

# The parent going away (its output ends) closes the window.
orphan = subprocess.Popen([EXE, os.path.join(ROOT, "examples", "hello"), "--stdio"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
orphan.stdout.readline()
orphan.stdin.write(json.dumps({"run": True}) + "\n")
orphan.stdin.close()
try:
    code = orphan.wait(10)
except subprocess.TimeoutExpired:
    orphan.kill()
    code = "still open"
check("the window closes when the parent's output ends", code == 0, code)
sys.exit(1 if failed else 0)
