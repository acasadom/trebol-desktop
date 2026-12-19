# trebol-desktop for Python

Shows a [Trebol](https://trebol-lang.com/) app in a native window, the system's own webview, and answers its
calls from Python. No browser, no bundled engine, no port: the window lives inside your Python process and the
app's data crosses as function calls, never over the network.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window-light.png">
  <img alt="The hello example in a trebol-desktop window: a form and a button, drawn by the system's webview" src="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window.png">
</picture>

    pip install trebol-desktop

```python
from trebol_desktop import App

app = App("my-app", title="My app")      # a folder with an app.trb, or a .pack

@app.expose
def greet(name):                         # host/call "greet" ["Ada"] in the app
    return f"Hello, {name}!"

app.run()
```

Each call runs in a thread of its own, so a slow function never freezes the window. `app.emit(name, data)` sends an
event to the page, and `App(..., asgi=your_app)` serves an ASGI app (FastAPI, Starlette) to the window in the same
process, with no port. Python 3.10 or newer; macOS (11+), Windows and Linux (glibc 2.35+ with WebKitGTK 4.1).

The guide: <https://trebol-lang.com/docs/desktop/03-python.html>. Source and the executable for each platform:
<https://github.com/acasadom/trebol-desktop>. License: Apache-2.0.
