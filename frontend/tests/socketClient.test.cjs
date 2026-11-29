const test = require('node:test');
const assert = require('node:assert/strict');

// Compile socketClient.ts to CommonJS first via scripts/test-ws-client.sh.
const { SocketClient } = require(process.env.SOCKET_CLIENT_JS);

// Browser constants needed by SocketClient when using a fake WebSocket.
global.WebSocket = { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 };

class FakeSocket {
  static instances = [];
  constructor(url) {
    this.url = url;
    this.readyState = 0;
    this.sent = [];
    this.handlers = new Map();
    FakeSocket.instances.push(this);
  }
  addEventListener(type, callback) {
    if (!this.handlers.has(type)) this.handlers.set(type, []);
    this.handlers.get(type).push(callback);
  }
  emit(type, data) {
    for (const fn of this.handlers.get(type) ?? []) fn(data);
  }
  open() { this.readyState = 1; this.emit('open', {}); }
  server(message) { this.emit('message', { data: JSON.stringify(message) }); }
  close(code = 1000) {
    if (this.readyState === 3) return;
    this.readyState = 3;
    this.emit('close', { code });
  }
  drop(code = 1006) { this.close(code); }
  send(body) {
    if (this.readyState !== 1) throw new Error('socket not open');
    this.sent.push(JSON.parse(body));
  }
}

const tick = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms));
const newClient = (overrides = {}) => new SocketClient({
  url: 'ws://localhost:8000/ws',
  getToken: () => 'test-access-jwt',
  socketFactory: (url) => new FakeSocket(url),
  minReconnectMs: 5,
  maxReconnectMs: 15,
  ...overrides,
});

test('uses first-message auth, waits for auth.ok, and replies to ping', async () => {
  FakeSocket.instances = [];
  const client = newClient();
  client.connect();
  const sock = FakeSocket.instances[0];
  assert.equal(sock.url, 'ws://localhost:8000/ws');
  assert.equal(client.send('chat.message', { text: 'too soon' }), false);
  sock.open();
  await tick();
  assert.deepEqual(sock.sent[0], { type: 'auth', data: { token: 'test-access-jwt' } });
  assert.equal(client.getStatus(), 'authenticating');
  sock.server({ type: 'auth.ok', data: { user_id: 7 } });
  assert.equal(client.getStatus(), 'connected');
  sock.server({ type: 'ping', data: {}, id: 'p-1' });
  assert.deepEqual(sock.sent[1], { type: 'pong', data: {}, id: 'p-1' });
  client.disconnect();
});

test('supports send, typed-style event subscriptions, and unsubscribe', async () => {
  FakeSocket.instances = [];
  const client = newClient();
  const received = [];
  const off = client.subscribe('chat.message', (data, message) => {
    received.push([data.text, message.id]);
  });
  client.connect();
  const sock = FakeSocket.instances[0];
  sock.open();
  await tick();
  sock.server({ type: 'auth.ok', data: { user_id: 1 } });
  assert.equal(client.send('chat.message', { text: 'hi!' }, 'c-17'), true);
  assert.deepEqual(sock.sent[1], { type: 'chat.message', data: { text: 'hi!' }, id: 'c-17' });
  sock.server({ type: 'chat.message', data: { text: 'hello' }, id: 'c-18' });
  off();
  sock.server({ type: 'chat.message', data: { text: 'ignored' } });
  assert.deepEqual(received, [['hello', 'c-18']]);
  client.disconnect();
});

test('reconnects after network drop and authenticates again', async () => {
  FakeSocket.instances = [];
  const client = newClient();
  client.connect();
  const sock = FakeSocket.instances[0];
  sock.open();
  await tick();
  sock.server({ type: 'auth.ok', data: { user_id: 3 } });
  sock.drop(1006);
  assert.equal(client.getStatus(), 'reconnecting');
  await tick(25);
  assert.equal(FakeSocket.instances.length, 2);
  const sock2 = FakeSocket.instances[1];
  sock2.open();
  await tick();
  assert.equal(sock2.sent[0].type, 'auth');
  sock2.server({ type: 'auth.ok', data: { user_id: 3 } });
  assert.equal(client.getStatus(), 'connected');
  client.disconnect();
});

test('4401 refreshes once and stops if new token also fails', async () => {
  FakeSocket.instances = [];
  let refreshCalls = 0;
  const client = newClient({
    refreshToken: async () => { refreshCalls += 1; return 'new-access-jwt'; },
  });
  client.connect();
  const sock1 = FakeSocket.instances[0];
  sock1.open();
  await tick();
  sock1.drop(4401);
  await tick(25);
  assert.equal(refreshCalls, 1);
  assert.equal(FakeSocket.instances.length, 2);
  const sock2 = FakeSocket.instances[1];
  sock2.open();
  await tick();
  assert.deepEqual(sock2.sent[0], { type: 'auth', data: { token: 'new-access-jwt' } });
  sock2.drop(4401);
  await tick(25);
  assert.equal(client.getStatus(), 'auth-required');
  assert.equal(FakeSocket.instances.length, 2);
});

test('missing token and manual disconnect do not retry', async () => {
  FakeSocket.instances = [];
  const client = newClient({ getToken: () => null });
  client.connect();
  FakeSocket.instances[0].open();
  await tick();
  assert.equal(client.getStatus(), 'auth-required');
  await tick(20);
  assert.equal(FakeSocket.instances.length, 1);
  const client2 = newClient();
  client2.connect();
  const sock2 = FakeSocket.instances[1];
  sock2.open();
  await tick();
  client2.disconnect();
  assert.equal(client2.getStatus(), 'disconnected');
  await tick(20);
  assert.equal(FakeSocket.instances.length, 2);
});
