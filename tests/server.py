"""Checks that the page's requests go to a remote server (App(server=...), --server):

    python3 tests/server.py [path/to/trebol-desktop]

A small HTTP server on the loopback (it stands for the remote one, with CORS
for the app's origin) answers what the page asks of its own origin: a GET with
a query, a POST body byte for byte (with the preflight it needs), an XHR, a
websocket, a picture shown from the server's address, and a file of the app
that still comes as a file. Then the executable: a bad --server address is
refused, a good one keeps the window up. Exits 0 when all pass, 1 otherwise.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from trebol_desktop import App  # noqa: E402

EXE = ".exe" if sys.platform == "win32" else ""
exe = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "zig-out", "bin", "trebol-desktop" + EXE)
seen = {"requests": [], "preflights": 0}
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="25"/>'


class Remote(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def cors(self):
        self.send_header("access-control-allow-origin", "*")
        self.send_header("access-control-allow-headers", "content-type, x-test")

    def reply(self, status, body, kind="application/json"):
        self.send_response(status)
        self.cors()
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        seen["preflights"] += 1
        self.send_response(204)
        self.cors()
        self.send_header("access-control-allow-methods", "GET, POST, PUT")
        self.end_headers()

    def do_GET(self):
        if self.headers.get("upgrade", "").lower() == "websocket":
            key = self.headers["sec-websocket-key"]
            accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            self.send_response(101)
            self.send_header("upgrade", "websocket")
            self.send_header("connection", "Upgrade")
            self.send_header("sec-websocket-accept", accept)
            self.end_headers()
            text = ("hello " + self.path).encode()
            self.wfile.write(bytes([0x81, len(text)]) + text + bytes([0x88, 2, 0x0F, 0xA1]))
            self.wfile.flush()
            time.sleep(0.5)
            return
        seen["requests"].append(("GET", self.path))
        if self.path.startswith("/api/pic"):
            return self.reply(200, SVG, "image/svg+xml")
        if self.path.startswith("/api/echo"):
            return self.reply(200, json.dumps({"method": "GET", "path": self.path}).encode())
        self.reply(404, b"no such route", "text/plain")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        seen["requests"].append(("POST", self.path))
        self.reply(200, json.dumps({"method": "POST", "hex": body.hex(), "x-test": self.headers.get("x-test")}).encode())


remote = ThreadingHTTPServer(("127.0.0.1", 0), Remote)
threading.Thread(target=remote.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % remote.server_address[1]

PAGE = r"""
addEventListener('load', () => setTimeout(async () => {
  const r = {};
  const run = async (name, fn) => { try { r[name] = await fn(); } catch (e) { r[name] = 'ERR ' + e; } };
  await run('get', async () => (await fetch('/api/echo?a=1&b=two')).json());
  await run('post', async () => (await fetch('/api/save', { method: 'POST', body: new Uint8Array([0, 255, 16, 128]),
                                   headers: { 'content-type': 'application/octet-stream', 'x-test': 'yes' } })).json());
  await run('missing', async () => { const x = await fetch('/nothing'); return [x.status, await x.text()]; });
  await run('file', async () => (await fetch('/app.trb')).text());
  await run('request', async () => (await fetch(new Request('/api/echo?r=1'))).json());
  await run('xhr', () => new Promise(resolve => {
    const x = new XMLHttpRequest();
    x.open('POST', '/api/save');
    x.responseType = 'json';
    x.onload = () => resolve(x.response);
    x.onerror = () => resolve('error');
    x.send(new Uint8Array([7, 8]));
  }));
  await run('ws', () => new Promise(resolve => {
    const w = new WebSocket('ws://' + location.host + '/ws/feed?x=1'), log = [];
    w.onmessage = e => log.push(e.data);
    w.onclose = e => { log.push('close ' + e.code); resolve(log); };
    w.onerror = () => log.push('error');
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
      if (imgs.length === 2 && imgs[0].naturalWidth > 0) return [imgs[0].src, imgs[0].naturalWidth, imgs[1].getAttribute('src')];
      await new Promise(r => setTimeout(r, 100));
    }
    return find().map(i => i.getAttribute('src'));
  });
  window.__trebol_host('report', [r]);
}, 300));
"""

folder = tempfile.mkdtemp()
APP = 'Trebol [title: "server"]\nview [text "server" image %api/pic.svg "a picture" 40x25 image %logo.svg "a file" 30x20]\n'
with open(os.path.join(folder, "app.trb"), "w") as f:
    f.write(APP)
with open(os.path.join(folder, "logo.svg"), "w") as f:
    f.write('<svg xmlns="http://www.w3.org/2000/svg" width="30" height="20"/>')

app = App(folder, server=BASE)
app.init(PAGE)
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
check("GET goes to the server, query intact", r.get("get") == {"method": "GET", "path": "/api/echo?a=1&b=two"}, r.get("get"))
check("a POST body arrives byte for byte, with its header", r.get("post") == {"method": "POST", "hex": "00ff1080", "x-test": "yes"}, r.get("post"))
check("a custom header makes a preflight, which the server answers", seen["preflights"] >= 1, seen["preflights"])
check("an unknown route is the server's 404", r.get("missing") == [404, "no such route"], r.get("missing"))
check("a file of the app is still the file", r.get("file") == APP, r.get("file"))
check("a Request object goes to the server too", r.get("request") == {"method": "GET", "path": "/api/echo?r=1"}, r.get("request"))
check("XHR POST goes to the server", r.get("xhr", {}).get("hex") == "0708" if isinstance(r.get("xhr"), dict) else False, r.get("xhr"))
check("a websocket opens on the server", r.get("ws") == ["hello /ws/feed?x=1", "close 4001"], r.get("ws"))
check("a picture of the API is loaded from the server; a file of the app stays as it is",
      r.get("picture") == [BASE + "/api/pic.svg", 40, "logo.svg"], r.get("picture"))
check("no request for a file of the app reached the server", not any(p in ("/app.trb", "/logo.svg") for _, p in seen["requests"]), seen["requests"])

bad = subprocess.run([exe, folder, "--server", "ftp://nowhere"], capture_output=True, text=True, timeout=20)
check("--server refuses an address that is not http(s)", bad.returncode == 2 and "http" in bad.stderr, (bad.returncode, bad.stderr))
none = subprocess.run([exe, folder, "--server"], capture_output=True, text=True, timeout=20)
check("--server without an address is refused", none.returncode == 2, (none.returncode, none.stderr))
env = dict(os.environ, TREBOL_DEBUG="1")
p = subprocess.Popen([exe, folder, "--server", BASE], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
time.sleep(4)
alive = p.poll() is None
p.kill()
check("the executable takes --server and keeps its window up", alive)
try:
    App(folder, server="ftp://x")
    check("App(server=) refuses an address that is not http(s)", False)
except ValueError:
    check("App(server=) refuses an address that is not http(s)", True)
sys.stdout.flush()
os._exit(0 if all(checks) and checks else 1)
