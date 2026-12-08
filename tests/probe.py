"""Opens an app, asks its page about itself, and prints the answer as JSON:

    python3 tests/probe.py <app> <value>

The page reports its origin, whether it is a secure context (crypto.subtle
needs one), what localStorage held under "trebol-probe" (and then stores
<value> there for the next run), app.trb as fetched and the status of a
missing file. tests/storage.py and tests/packed.py run it, one process per
window. Exits 1 when the page does not answer within 20 s.
"""

import json
import os
import sys
import threading

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from trebol_desktop import App  # noqa: E402

PROBE = r"""
addEventListener('load', async () => {
  const r = { origin: location.origin, href: location.href, secure: isSecureContext,
              subtle: !!(window.crypto && crypto.subtle) };
  try {
    r.stored = localStorage.getItem('trebol-probe');
    localStorage.setItem('trebol-probe', VALUE);
  } catch (e) { r.storage_error = String(e); }
  try {
    const a = await fetch('app.trb');
    r.app_status = a.status;
    r.app = await a.text();
    r.missing = (await fetch('no-such-file')).status;
  } catch (e) { r.fetch_error = String(e); }
  window.__trebol_host('probe', [r]);
});
"""

app = App(sys.argv[1])
app.init(PROBE.replace("VALUE", json.dumps(sys.argv[2])))
answer = {}


@app.expose
def probe(r):
    answer.update(r)
    app.quit()


threading.Timer(20, app.quit).start()
app.run()
print(json.dumps(answer), flush=True)
os._exit(0 if answer else 1)
