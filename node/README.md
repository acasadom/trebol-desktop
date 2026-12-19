# trebol-desktop for Node.js

Shows a [Trebol](https://trebol-lang.com/) app in a native window, the system's own webview, and answers its
calls from Node.js. No browser, no bundled engine, no port.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window-light.png">
  <img alt="The hello example in a trebol-desktop window: a form and a button, drawn by the system's webview" src="https://raw.githubusercontent.com/acasadom/trebol-desktop/main/docs/images/hello-window.png">
</picture>

    npm install trebol-desktop

```js
import { App } from 'trebol-desktop';

const app = new App('my-app', { title: 'My app' });   // a folder with an app.trb, or a .pack
app.expose('greet', name => `Hello, ${name}!`);       // host/call "greet" ["Ada"] in the app
await app.run();
```

A `fetch` option takes a standard `(Request) => Response` handler (Hono, itty-router) for the page's requests
to its own origin, and `websocket` takes its WebSockets. The window runs in a child process, the
`trebol-desktop` executable for your system, which npm installs from `@trebol-desktop/<platform>-<arch>`.

The guide: <https://trebol-lang.com/docs/desktop/06-node.html>. License: Apache-2.0.
