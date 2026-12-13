# 6. Node.js inside the shop

The shop's price list could as well live in JavaScript. The `trebol-desktop` package on npm does for Node.js
what the Python package does: it shows the app in a window and answers its calls.

```bash
npm install trebol-desktop
```

```js
import { App } from 'trebol-desktop';

const app = new App('cog-and-chain', { title: 'Cog & Chain' });

app.expose('price-of', (job, hours) => ({ job, total: rates[job] * Number(hours) }));

await app.run();
```

The app calls it as before, by name:

```text
host: import %desktop.js
quote: host/call "price-of" ["tune-up" 2]
```

`App` takes the app's folder or a `.pack`, and the options `title`, `width`, `height` (960 by 680 unless said)
and `debug` (the webview's developer tools). `run()` gives a promise that ends when the window closes, and fails
when the app cannot be opened.

## Host functions

`expose(name, fn)` makes `fn` callable from the app. Given only a named function, the name is the function's
own as a Trebol word: `addUp` and `add_up` are both `add-up`.

```js
app.expose(async function monthReport(month) {
  return await buildTheReport(month);   // the window still answers while it works
});
```

A function may be `async`. What it gives goes back as JSON (`undefined` is `none`), and what it throws arrives
in the app as a Trebol error with the error's message. Calls may finish in any order.

## Events, scripts and quitting

```js
app.emit('repair-done', { order: 118 });   // false when the window is not open
app.eval('console.log(1)');                // runs JavaScript in the page
app.quit();                                // closes the window; run() ends
```

The app gets events with `host/on` or `host/next`, as in [chapter 3](03-python.md#events-from-python).
`app.init(js)`, before `run()`, runs a script first in every page the window loads. `app.url` is the app's
origin once the window is open.

## A server, or none

The `fetch` option answers the page's requests to its own origin in this process, with no port: it gets a
standard `Request` and gives a `Response`. That is the shape of Hono, itty-router and other fetch-style
routers, which plug in as they are:

```js
import { Hono } from 'hono';

const api = new Hono();
api.get('/api/orders', c => c.json(orders));

new App('cog-and-chain', { fetch: api.fetch }).run();
```

It works as `asgi=` does in [chapter 4](04-a-server.md#python-in-the-same-process): a GET for a file of the
app is the file; `fetch` and `XMLHttpRequest` reach the handler; a response body streams to the page as it is
written; when the page aborts a request, `request.signal` aborts and the body stream is cancelled; cookies the
handler sets stay in a jar of the app's own and go back on later requests. A handler that throws answers 500
and its error is printed on stderr.

WebSockets to the app's own origin go to the `websocket` option. It gets a `Socket`: `accept()` takes it
(optionally with one of `socket.protocols`), `close(code)` refuses it or later closes it, `send()` takes a
string or bytes, and the `message` and `close` events bring what the page does.

```js
new App('cog-and-chain', {
  websocket(socket) {
    if (socket.path !== '/live') return socket.close(4004);
    socket.accept();
    socket.on('message', text => socket.send(`got ${text}`));
  },
}).run();
```

`server: 'https://api.example.com'` makes the window the client of a remote server instead, as `--server`
does. A handler and a server cannot be given together.

## How it runs

Node and the window cannot share a process: each needs the main thread for its own event loop. So the package
runs the `trebol-desktop` executable as a child with `--stdio`, and the two talk in lines of JSON over the
child's standard input and output. The executable for each system comes in a package of its own
(`@trebol-desktop/darwin-arm64` and the like), which npm installs alone. `TREBOL_DESKTOP_BIN` names another
build. When Node exits, the window closes.

Any other language can drive the window the same way. The protocol is written at the head of
[`src/stdio.zig`](https://github.com/acasadom/trebol-desktop/blob/main/src/stdio.zig).
