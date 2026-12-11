"""Checks that `download` saves a file, with no hands:

    python3 tests/download.py

A Trebol app runs `download` twice, one second apart (a text, and bytes under a
name with a space; WebKit drops a download started in the same tick as another);
the window must write both into the folder TREBOL_DOWNLOAD_DIR names,
byte for byte, with no panel (a real run asks the user where). Not run on
Windows: WebView2 saves with its own dialog. Exits 0 when it passes, 1 otherwise.
"""

import os
import sys
import tempfile
import threading
import time

if sys.platform == "win32":
    print("SKIP download: WebView2 asks with its own dialog")
    sys.exit(0)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from trebol_desktop import App  # noqa: E402

APP = """Trebol [title: "download"]
view [
    button "Text" [download %note.txt "hello from trebol"]
    button "Bytes" [download %"a report.bin" #{00FF10}]
]
"""

folder = tempfile.mkdtemp()
out = tempfile.mkdtemp()
with open(os.path.join(folder, "app.trb"), "w", newline="") as f:
    f.write(APP)
os.environ["TREBOL_DOWNLOAD_DIR"] = out

app = App(folder)
app.init("""addEventListener('load', () => setTimeout(() => {
  const press = name => [...document.querySelectorAll('button')].find(b => b.textContent === name).click();
  press('Text');
  setTimeout(() => press('Bytes'), 1000);
}, 500));""")

WANT = {"note.txt": b"hello from trebol", "a report.bin": b"\x00\xff\x10"}


def watch():
    end = time.time() + 15
    while time.time() < end:
        if all(os.path.exists(os.path.join(out, n)) or os.path.exists(os.path.join(out, n.replace(" ", "_"))) for n in WANT):
            time.sleep(0.3)  # the last bytes
            break
        time.sleep(0.2)
    app.quit()


threading.Thread(target=watch, daemon=True).start()
app.run()

# WebKitGTK turns the spaces of a suggested name into underscores
LINUX_NAME = {"a report.bin": "a_report.bin"}

ok = True
for name, want in WANT.items():
    path = os.path.join(out, name)
    if not os.path.exists(path) and sys.platform.startswith("linux"):
        path = os.path.join(out, LINUX_NAME.get(name, name))
    got = open(path, "rb").read() if os.path.exists(path) else None
    good = got == want
    ok = ok and good
    print("PASS" if good else "FAIL", "download", name, "" if good else repr(got))
if not ok:
    print("files in the download folder:", sorted(os.listdir(out)))
sys.stdout.flush()
os._exit(0 if ok else 1)
