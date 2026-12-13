# 4. A server, or none

The shop's orders sit behind an API. The window can reach it three ways, and the Trebol code is the same in all
of them: `fetch /api/orders`.

## Python in the same process

```python
app = App("cog-and-chain", asgi=fastapi_app)
```

`asgi` is any ASGI app: FastAPI, Starlette, Django (ASGI), or a bare `async def app(scope, receive, send)`.
Flask and other WSGI apps go through `a2wsgi.WSGIMiddleware` first.

The page's requests to its own origin are answered by that app, inside this process, with no port and no
socket: nothing else on the machine can reach the API.

- A GET for a file of the app is that file. Any other request goes to the ASGI app.
- `fetch`, `XMLHttpRequest` (Trebol uses it when you give `progress`) and `WebSocket` all work. Streaming
  responses (server-sent events) arrive as the app writes them, and aborting a request tells the app
  (`http.disconnect`).
- The app runs on an event loop of its own, in a thread. Lifespan startup and shutdown run with the window.
- The cookies the server sets live in a jar of the app's own. The page never sees them, as with `HttpOnly`, and
  they go back on each later request.
- Pictures, videos and backdrops from the API (`image %api/photo.png`) load too. A video from the API is
  downloaded whole before it plays, since the browser cannot ask for a byte range.

## A server somewhere else

The window can be the client of a server that runs elsewhere:

```bash
trebol-desktop cog-and-chain --server https://api.example.com
```

```python
App("cog-and-chain", server="https://api.example.com").run()
```

The page's requests to its own origin go to that address, with the path kept: `/api/orders` becomes
`https://api.example.com/api/orders`. A GET or HEAD for a file of the app is still the file. A packed app takes
`--server` too. `asgi=` and `server=` cannot be given together.

The browser makes the request, so the server must allow the app's origin (`trebol://cog-and-chain`, or
`https://cog-and-chain.trebol` on Windows) with CORS, including the preflight answer for a header such as
`Authorization`. WebKit does not keep a server's cookies for an origin that is not the server's, so
authenticate with a header.

## No server

An app that needs none, as in the first tutorials, just shows its files. Nothing else is needed.
