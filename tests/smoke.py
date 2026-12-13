"""End-to-end check of the host on this machine, with no hands:

    python3 tests/smoke.py

Opens examples/hello, fills its form from an injected script, presses the
button, and waits for the greeting that Trebol got from a Python callback to
appear on screen. Then checks events: one sent before the window is up and
one from another thread must both reach the screen through host/on, notes through host/next, and handlers must all be told and be removable with off. Last,
values both ways (nested, unicode, a 70-bit int) and the errors a call can
end in. Last, a slow function must leave the window
free (every call runs in a thread of its own): a quick call and an event shown on screen both finish before it. Exits 0 when all pass, 1 otherwise.

TREBOL_SMOKE_APP names another app to open, such as examples/hello packed
into a .pack file (`make smoke` runs both).

Needs the native module: `make python`.
"""

import json
import os
import sys
import threading
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if not os.environ.get("TREBOL_INSTALLED"):  # TREBOL_INSTALLED=1: the installed wheel, not this tree
    sys.path.insert(0, os.path.join(ROOT, "python"))
from trebol_desktop import App  # noqa: E402

DRIVER = r"""
addEventListener('load', () => {
  const wait = (f, ms = 10000) => new Promise((ok, no) => {
    const start = Date.now();
    const tick = setInterval(() => {
      const v = f();
      if (v) { clearInterval(tick); ok(v); }
      else if (Date.now() - start > ms) { clearInterval(tick); no(new Error('timed out')); }
    }, 25);
  });
  const set = (el, v) => {
    el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  };
  (async () => {
    const inputs = await wait(() => { const q = document.querySelectorAll('input'); return q.length >= 2 && q; });
    window.__trebol_host('mark', ['ui']);
    set(inputs[0], 'Grace');
    set(inputs[1], '2');
    [...document.querySelectorAll('button')].find(b => b.textContent.includes('Ask the host')).click();
    const text = await wait(() => [...document.querySelectorAll('p, div, span')]
      .map(e => e.textContent).find(t => t && t.startsWith('Hello, Grace')));
    const shown = t => wait(() => [...document.querySelectorAll('p, div, span')]
      .map(e => e.textContent).find(x => x && x.endsWith(t)));
    await shown('smoke-early');
    window.__trebol_host('mark', ['early']);
    await window.__trebol_host('from-thread', []);
    await shown('smoke-thread');
    window.__trebol_host('mark', ['thread']);
    const sent = { a: [1, 2.5, true, null, 'ü€😀 "q" \\ \n'], big: 2 ** 40, deep: [[[{}]]] };
    const echoed = await window.__trebol_host('echo', [sent]);
    const fails = [];
    for (const [name, args] of [['missing', []], ['raises', []], ['bad-value', []]]) {
      try { await window.__trebol_host(name, args); fails.push('no error'); }
      catch (e) { fails.push(String(e && e.message !== undefined ? e.message : e)); }
    }
    const order = [];
    const slow = window.__trebol_host('slow', ['x']).then(v => order.push('slow:' + v));
    await window.__trebol_host('quick', []).then(v => order.push('quick:' + v));
    await window.__trebol_host('from-thread-slow', []);
    await shown('smoke-during');
    order.push('event');
    await slow;
    for (const name of ['slow-raises', 'slow-bad-value']) {
      try { await window.__trebol_host(name, []); fails.push('no error'); }
      catch (e) { fails.push(String(e && e.message !== undefined ? e.message : e)); }
    }
    await window.__trebol_host('send', ['note', 'smoke-note']);
    await shown('smoke-note');
    window.__trebol_host('mark', ['note']);
    const got = [];
    const a = window.__trebol_on('pair', d => got.push('a:' + d));
    const b = window.__trebol_on('pair', d => got.push('b:' + d));
    await window.__trebol_host('send', ['pair', 'two']);
    await wait(() => got.length >= 2);
    const off = [window.__trebol_off(a), window.__trebol_off(a)];
    await window.__trebol_host('send', ['pair', 'three']);
    await wait(() => got.includes('b:three'));
    fails.push(JSON.stringify([got, off]));
    await window.__trebol_host('report', [text, JSON.stringify(echoed), fails, order]);
  })().catch(e => window.__trebol_host('report', ['FAIL ' + e.message, '', [], []]));
});
"""

started = time.perf_counter()
marks = {}
app = App(os.environ.get("TREBOL_SMOKE_APP") or os.path.join(ROOT, "examples", "hello"), title="smoke")
app.init(DRIVER)
app.emit("time", "smoke-early")  # before run: waits in the host for the page


@app.expose
def greet(name, times):
    marks["greet"] = time.perf_counter() - started
    return " ".join([f"Hello, {name}, from Python!"] * int(times))


@app.expose
def mark(what):
    marks[what] = time.perf_counter() - started


@app.expose(name="from-thread")
def from_thread():
    threading.Thread(target=lambda: app.emit("time", "smoke-thread")).start()


@app.expose
def send(name, data):
    app.emit(name, data)


@app.expose
def echo(value):
    return {"got": value, "tuple": (1, "two"), "huge": 2 ** 70, "unicode": "ü€😀\u2028<"}


@app.expose
def raises():
    raise ValueError("on purpose")


@app.expose(name="bad-value")
def bad_value():
    return {1, 2}


@app.expose
def slow(what):
    time.sleep(0.6)
    return what * 2


@app.expose
def quick():
    return "q"


@app.expose(name="from-thread-slow")
def from_thread_slow():
    threading.Thread(target=lambda: app.emit("time", "smoke-during")).start()


@app.expose(name="slow-raises")
def slow_raises():
    raise KeyError("in a thread")


@app.expose(name="slow-bad-value")
def slow_bad_value():
    return object()


@app.expose
def report(text, echoed, fails, order):
    marks["report"] = time.perf_counter() - started
    marks["text"], marks["echoed"], marks["fails"], marks["order"] = text, echoed, fails, order
    app.quit()


app.run()
checks = []


def check(what, ok, got):
    checks.append(ok)
    print("PASS" if ok else "FAIL", what, "" if ok else repr(got))


text = marks.get("text", "no report")
print("app:", os.environ.get("TREBOL_SMOKE_APP") or "examples/hello")
check("greeting from Python", text == "Hello, Grace, from Python! Hello, Grace, from Python!", text)
check("event sent before the window", "early" in marks, marks)
check("event sent from a thread", "thread" in marks, marks)
echoed = json.loads(marks.get("echoed") or "null")
want = {"got": {"a": [1, 2.5, True, None, 'ü€😀 "q" \\ \n'], "big": 2 ** 40, "deep": [[[{}]]]},
        "tuple": [1, "two"], "huge": float(2 ** 70), "unicode": "ü€😀\u2028<"}
check("values both ways", echoed == want, echoed)
fails = marks.get("fails", [])
check("early event kept for a handler (the clock), all handlers told, off", fails[-1:] == [json.dumps(
    [["a:two", "b:two", "b:three"], [True, False]], separators=(",", ":"))], fails)
check("a task waiting with host/next still gets its events", "note" in marks, marks)
check("errors reach the app", len(fails) == 6
      and "LookupError: no host function named missing" in fails[0]
      and "ValueError: on purpose" in fails[1]
      and "TypeError: a set cannot go to the app" in fails[2]
      and "KeyError: 'in a thread'" in fails[3]
      and "TypeError: a object cannot go to the app" in fails[4], fails)
order = marks.get("order", [])
check("a slow call in a thread leaves the window free", order == ["quick:q", "event", "slow:xx"], order)
check("emit after the window closed", app.emit("time", "late") is False, "sent")
for k in ("ui", "greet", "early", "thread", "report"):
    if k in marks:
        print(f"  {k:7s} {marks[k] * 1000:7.0f} ms after start")
sys.exit(0 if all(checks) else 1)
