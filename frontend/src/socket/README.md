# FE2-02 — WebSocket Client & React Hook

Implements [issue #41](https://github.com/ewanpy00/42_transcendence/issues/41)
without editing FE1's application routes or login code.

## Files

- `socketClient.ts`: Transport, first-message JWT auth, `ping`/`pong`, reconnect/backoff, subscriptions.
- `types.ts`: Typed socket envelopes, hook types, connection statuses.
- `SocketProvider.tsx` + `socketContext.ts`: One connection per provider/browser tab, React Context.
- `useSocket.ts`: Hook for consuming the connection from React components.
- `index.ts`: Public imports.

## Setup in the main app (when FE1 auth is available)

**The integration below is an example, not an edit made by this PR.**
FE1 should supply the access token and refresh function from their auth code.

```tsx
import { SocketProvider } from "./socket";

// Example only: authToken and refreshAccessToken come from the FE1 auth layer.
<SocketProvider
  enabled={Boolean(authToken)}
  getToken={() => authToken}
  refreshToken={refreshAccessToken}
  url={import.meta.env.VITE_WS_URL || undefined}
>
  <App />
</SocketProvider>
```

- In the Docker/nginx deployment, omit `url`: it defaults to same-origin `ws(s)://host/ws`.
- In development (Vite on `localhost:5173`, backend on `localhost:8000`), set `VITE_WS_URL=ws://localhost:8000/ws` in `frontend/.env.local` or pass `url` explicitly.
- Do **not** put the JWT in the WebSocket URL, browser console, or Git repository.
- The frontend auth layer should provide a valid **access** token, not a refresh token.
- If credentials change while `enabled` remains true, call `reconnect()` to use the new credentials.

## Usage in a component

```tsx
import { useEffect } from "react";
import { useSocket } from "./socket";

type ChatMessage = { text: string; sender_id: number };

function ChatExample() {
  const { status, send, subscribe, isConnected } = useSocket();

  useEffect(() => {
    return subscribe<ChatMessage>("chat.message", (payload) => {
      console.log("Received chat text:", payload.text);
    });
  }, [subscribe]);

  return (
    <button
      disabled={!isConnected}
      onClick={() => send("chat.message", { text: "Hello" })}
    >
      Send ({status})
    </button>
  );
}
```

**Important:** `chat.message` above is an illustrative FE2-04 event name and
payload, **not yet a final server contract**. Only the built-in events are
specified in the current BE-05 protocol. FE2-03/04 must coordinate exact
feature event names and fields with backend teammates.

## Behavior

1. Connect, send `{ "type": "auth", "data": { "token": "..." } }` as the first frame.
2. Consider connection ready **only** after `auth.ok` from the server.
3. Reply to server JSON `ping` with `pong` (preserving optional message ID).
4. On network error or heartbeat timeout (4408), reconnect with exponential
   backoff: 1, 2, 4, 8 ... seconds up to 30 seconds.
5. On 4401, use `refreshToken` **once**; stop with `auth-required` if refresh
   fails or the replacement token also fails.
6. Never reconnect after an intentional disconnect or normal close (1000).
7. `send(...)` returns false until authenticated and does not buffer events.
8. `subscribe<T>()` returns a cleanup/unsubscribe function.

## Testing

From the repository root:

```bash
cd frontend
npm install
npm run build
npm run lint
bash scripts/test-ws-client.sh
```

The mock-socket tests do not require a running backend. They cover auth,
heartbeat, subscriptions, outgoing messages, reconnect, refresh once, and
manual disconnect.

A live integration test remains pending until BE-05 is merged and deployed.

Protocol source: `docs/WS_PROTOCOL.md` on
`feature/be-05-websocket-core` (not yet on `develop` when implemented).
