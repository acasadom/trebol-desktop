// The bridge between a Trebol app and the native host that shows it.
//
//   host: import %desktop.js
//   reply: host/call "greet" ["Ada"]
//
// `call` sends a name and a block of arguments to the host, which answers
// with a JSON value (a Python callback, when Python embeds the host). The
// answer comes back as a promise, which Trebol awaits while other tasks run.

export function call(name, args) {
  if (!window.__trebol_desktop) throw new Error('this app is not running inside the desktop host');
  if (typeof window.__trebol_host !== 'function') throw new Error('this host has no functions to call');
  return window.__trebol_host(name, args ?? []);
}
call.spec = '["Calls a function of the native host." name [string! word!] args [block!]]';

export function desktop() {
  return window.__trebol_desktop === true;
}
desktop.spec = '["True when the app runs inside the desktop host."]';
