"""End-to-end check of the host on this machine, with no hands:

    python3 tests/smoke.py

Opens examples/hello, fills its form from an injected script, presses the
button, and waits for the greeting that Trebol got from a Python callback to
appear on screen. Exits 0 when it does, 1 otherwise.
"""

import os
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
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
    await window.__trebol_host('report', [text]);
  })().catch(e => window.__trebol_host('report', ['FAIL ' + e.message]));
});
"""

started = time.perf_counter()
marks = {}
app = App(os.path.join(ROOT, "examples", "hello"), title="smoke")
app.init(DRIVER)


@app.expose
def greet(name, times):
    marks["greet"] = time.perf_counter() - started
    return " ".join([f"Hello, {name}, from Python!"] * int(times))


@app.expose
def mark(what):
    marks[what] = time.perf_counter() - started


@app.expose
def report(text):
    marks["report"] = time.perf_counter() - started
    marks["text"] = text
    app.quit()


app.run()
text = marks.get("text", "no report")
ok = text == "Hello, Grace, from Python! Hello, Grace, from Python!"
print("PASS" if ok else "FAIL", repr(text))
for k in ("ui", "greet", "report"):
    if k in marks:
        print(f"  {k:7s} {marks[k] * 1000:7.0f} ms after start")
sys.exit(0 if ok else 1)
