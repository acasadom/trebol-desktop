import type { EventEmitter } from 'node:events';

export interface AppOptions {
  /** The window's title; the one given when packing, else "Trebol". */
  title?: string;
  /** The window's size in pixels, 100 to 16384 (960 by 680 unless said). */
  width?: number;
  height?: number;
  /** Turns on the webview's developer tools. */
  debug?: boolean;
  /** Answers the page's requests to its own origin (not its files), in this process. */
  fetch?: (request: Request) => Response | Promise<Response>;
  /** Takes the page's WebSockets to its own origin. */
  websocket?: (socket: Socket) => void | Promise<void>;
  /** A remote server (http:// or https://) the page's requests go to instead. */
  server?: string;
}

export class App {
  constructor(path: string, options?: AppOptions);
  /** Makes fn callable from the app as host/call "name" [args]. */
  expose<F extends (...args: any[]) => unknown>(name: string, fn: F): F;
  /** The same, named after fn as a Trebol word (addUp is add-up). */
  expose<F extends (...args: any[]) => unknown>(fn: F): F;
  /** Runs js in every page the window loads; before run(). */
  init(js: string): void;
  /** The app's origin once the window is open; null before. */
  readonly url: string | null;
  /** Shows the window; ends when it closes, fails when the app cannot be opened. */
  run(): Promise<void>;
  /** Sends the app an event; false when the window is not open. */
  emit(name: string, data?: unknown): boolean;
  /** Runs js in the page; false when the window is not open. */
  eval(js: string): boolean;
  /** Closes the window. */
  quit(): void;
}

/** A WebSocket the page opened to the app's own origin. */
export class Socket extends EventEmitter {
  readonly id: number;
  readonly url: string;
  readonly path: string;
  readonly query: string;
  readonly protocols: string[];
  readonly headers: Headers;
  protocol: string;
  readonly state: 'connecting' | 'open' | 'closed';
  /** Takes the socket, with one of `protocols` or none. */
  accept(protocol?: string): void;
  /** Sends a message: a string is text, bytes are binary. False unless open. */
  send(data: string | ArrayBuffer | ArrayBufferView): boolean;
  /** Closes the socket; before accept() it refuses it. */
  close(code?: number, reason?: string): void;
  on(event: 'message', listener: (data: string | Uint8Array) => void): this;
  on(event: 'close', listener: (code: number, reason: string) => void): this;
}
