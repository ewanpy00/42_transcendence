const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const ts = require("typescript");

// Compile the adapter for Node's test runner.
const filename = path.resolve(
  __dirname,
  "../src/features/matchmaking/matchmakingSocket.ts"
);
const source = fs.readFileSync(filename, "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;

const loaded = new Module(filename, module);
loaded.filename = filename;
loaded.paths = module.paths;
loaded._compile(compiled, filename);

const { createMatchmakingSocket } = loaded.exports;

function setup() {
  const sent = [];
  const listeners = new Map();

  const socket = {
    send(type, data) {
      sent.push({ type, data });
      return true;
    },
    subscribe(type, callback) {
      if (!listeners.has(type)) {
        listeners.set(type, new Set());
      }
      const group = listeners.get(type);
      group.add(callback);
      return () => group.delete(callback);
    },
  };

  // Test-only event names. NOT the BE-06 contract.
  const protocol = {
    events: {
      join: "test.join",
      cancel: "test.cancel",
      queueStatus: "test.status",
      matched: "test.matched",
    },
    encodeJoin: (preferences) => ({ preferences }),
    encodeCancel: () => ({}),
    parseQueueStatus: (data) =>
      data.state === "queued" || data.state === "idle"
        ? data.state
        : null,
    parseMatch: (data) =>
      typeof data.chat_id === "string" ? data : null,
  };

  const adapter = createMatchmakingSocket(socket, protocol);

  function emit(type, data) {
    for (const callback of listeners.get(type) ?? []) {
      callback(data);
    }
  }

  return { adapter, sent, emit };
}

test("join sends preferences and cancel sends request", () => {
  const { adapter, sent } = setup();
  const preferences = {
    role: "random",
    minAge: 18,
    maxAge: 35,
    gender: "any",
  };

  assert.equal(adapter.join(preferences), true);
  assert.equal(adapter.cancel(), true);

  assert.deepEqual(sent, [
    {
      type: "test.join",
      data: { preferences },
    },
    {
      type: "test.cancel",
      data: {},
    },
  ]);
});

test("receives valid queue and match events", () => {
  const { adapter, emit } = setup();
  const states = [];
  const matches = [];

  adapter.listen({
    onQueueStatus: (status) => states.push(status),
    onMatch: (data) => matches.push(data),
  });

  emit("test.status", { state: "queued" });
  emit("test.status", { state: "invalid" });
  emit("test.matched", { chat_id: "room-7" });
  emit("test.matched", { invalid: true });

  assert.deepEqual(states, ["queued"]);
  assert.deepEqual(matches, [{ chat_id: "room-7" }]);
});

test("unsubscribe stops receiving matchmaking events", () => {
  const { adapter, emit } = setup();
  const states = [];
  const matches = [];

  const stop = adapter.listen({
    onQueueStatus: (status) => states.push(status),
    onMatch: (data) => matches.push(data),
  });

  emit("test.status", { state: "queued" });
  stop();
  emit("test.status", { state: "idle" });
  emit("test.matched", { chat_id: "room-8" });

  assert.deepEqual(states, ["queued"]);
  assert.deepEqual(matches, []);
});
