// End to end: a real window (examples/hello) driven by a script in the page,
// answered from this process. Needs `make build` (or TREBOL_DESKTOP_BIN) and a
// display. Run with `npm test` in node/.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { App } from '../index.js';

const hello = fileURLToPath(new URL('../../examples/hello', import.meta.url));

const DRIVER = `
addEventListener('load', async () => {
  const call = (n, a) => window.__trebol_host(n, a);
  const r = {};
  try {
    const first = call('slow', ['a']), second = call('quick', ['b']);
    r.calls = [await first, await second];
    try { await call('fails', []); r.fails = 'no'; } catch (e) { r.fails = String(e.message || e); }
    try { await call('missing', []); r.missing = 'no'; } catch (e) { r.missing = String(e.message || e); }
    r.named = await call('add-up', [2, 3]);
    const res = await fetch('/api/echo?x=1', { method: 'POST', body: 'hello', headers: { 'x-from': 'page' } });
    r.fetch = [res.status, res.headers.get('x-made-by'), await res.text()];
    await fetch('/api/login', { method: 'POST' });
    r.cookie = await (await fetch('/api/whoami')).text();
    r.stream = await (await fetch('/api/stream')).text();
    r.missingRoute = (await fetch('/api/nothing-here')).status;
    r.broken = [(await fetch('/api/broken')).status];
    const ctl = new AbortController();
    const endless = await fetch('/api/endless', { signal: ctl.signal });
    const reader = endless.body.getReader();
    await reader.read();
    ctl.abort();
    r.aborted = await call('was-aborted', []);
    const xhr = new XMLHttpRequest();
    xhr.open('GET', '/api/stream');
    r.xhr = await new Promise(ok => { xhr.onload = () => ok(xhr.responseText); xhr.send(); });
    r.ws = await new Promise(ok => {
      const ws = new WebSocket('/ws/echo', ['chat']);
      ws.binaryType = 'arraybuffer';
      const got = [];
      ws.onopen = () => { got.push('open:' + ws.protocol); ws.send('ping'); ws.send(new Uint8Array([1, 2, 3])); };
      ws.onmessage = e => {
        got.push(typeof e.data === 'string' ? e.data : [...new Uint8Array(e.data)].join(','));
        if (got.length === 3) ws.close(1000);
      };
      ws.onclose = e => { got.push('close:' + e.code); ok(got); };
    });
    r.refused = await new Promise(ok => {
      const ws = new WebSocket('/ws/nobody');
      ws.onclose = e => ok(e.code);
    });
    r.event = await new Promise(ok => window.__trebol_on('tick', d => ok(d)));
  } catch (e) { r.error = String(e && e.stack || e); }
  call('report', [r]);
});
`;

test('a window answered from Node: calls, fetch, cookies, streams, aborts, websockets, events', async () => {
  let report = null, aborted = false;
  const held = {};
  const app = new App(hello, {
    title: 'Node test',
    width: 800,
    height: 600,
    async fetch(req) {
      const url = new URL(req.url);
      switch (url.pathname) {
        case '/api/echo':
          return new Response(`${req.method} ${url.pathname}${url.search} ${await req.text()} ${req.headers.get('x-from')}`,
            { status: 201, headers: { 'x-made-by': 'node' } });
        case '/api/login':
          return new Response(null, { status: 204, headers: { 'set-cookie': 'who=ada; Path=/api; HttpOnly' } });
        case '/api/whoami':
          return new Response(req.headers.get('cookie') || 'nobody');
        case '/api/stream': {
          const enc = new TextEncoder();
          return new Response(new ReadableStream({
            async start(c) {
              for (const part of ['one ', 'two ', 'three']) {
                c.enqueue(enc.encode(part));
                await new Promise(r => setTimeout(r, 20));
              }
              c.close();
            },
          }));
        }
        case '/api/endless': {
          req.signal.addEventListener('abort', () => { aborted = true; });
          let timer;
          return new Response(new ReadableStream({
            start(c) { timer = setInterval(() => c.enqueue(new TextEncoder().encode('tick\n')), 20); },
            cancel() { clearInterval(timer); aborted = true; },
          }));
        }
        case '/api/broken':
          throw new Error('broken on purpose (this line in the output is expected)');
        default:
          return new Response('no', { status: 404 });
      }
    },
    websocket(socket) {
      if (socket.path !== '/ws/echo') return socket.close(4004);
      socket.accept(socket.protocols[0]);
      socket.on('message', data => socket.send(data));
    },
  });
  app.expose('slow', a => new Promise(ok => { held.slow = () => ok(a + a); if (held.quick) release(); }));
  app.expose('quick', b => new Promise(ok => { held.quick = () => ok(b + b + b); if (held.slow) release(); }));
  // both in flight: the later caller is answered first
  const release = () => { held.quick(); setTimeout(held.slow, 20); };
  app.expose('fails', () => { throw new Error('on purpose'); });
  app.expose(function addUp(a, b) { return a + b; });
  app.expose('was-aborted', async () => {
    for (let i = 0; i < 50 && !aborted; i++) await new Promise(r => setTimeout(r, 20));
    return aborted;
  });
  app.expose('report', r => {
    report = r;
    setTimeout(() => app.quit(), 50);
    return null;
  });
  app.init(DRIVER);
  assert.equal(app.emit('early', 1), false, 'no window yet');
  const done = app.run();
  const ticker = setInterval(() => app.emit('tick', { n: 1 }), 100);
  await done;
  clearInterval(ticker);

  assert.ok(app.url && app.url.endsWith('/'), `the app's origin: ${app.url}`);
  assert.ok(report, 'the page reported');
  assert.equal(report.error, undefined);
  assert.deepEqual(report.calls, ['aa', 'bbb']);
  assert.match(report.fails, /on purpose/);
  assert.match(report.missing, /no host function named missing/);
  assert.equal(report.named, 5);
  assert.deepEqual(report.fetch, [201, 'node', 'POST /api/echo?x=1 hello page']);
  assert.equal(report.cookie, 'who=ada');
  assert.equal(report.stream, 'one two three');
  assert.equal(report.missingRoute, 404);
  assert.deepEqual(report.broken, [500]);
  assert.equal(report.aborted, true);
  assert.equal(report.xhr, 'one two three');
  assert.deepEqual(report.ws, ['open:chat', 'ping', '1,2,3', 'close:1000']);
  assert.equal(report.refused, 4004);
  assert.deepEqual(report.event, { n: 1 });
  assert.equal(app.emit('late', 1), false, 'the window is gone');
});

test('an app that cannot be opened fails run()', async () => {
  const app = new App(fileURLToPath(new URL('./no-such-app', import.meta.url)));
  await assert.rejects(app.run(), /cannot open/);
});

test('bad options are refused at once', () => {
  assert.throws(() => new App(hello, { server: 'ftp://x' }), /http/);
  assert.throws(() => new App(hello, { server: 'https://x', fetch: () => {} }), /not both/);
  assert.throws(() => new App(hello, { width: 5 }), /pixels/);
  assert.throws(() => new App(hello).expose(() => {}), /named function/);
});
