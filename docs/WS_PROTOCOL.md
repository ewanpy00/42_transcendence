# WebSocket protocol

One socket per browser tab carries all real-time traffic (matchmaking, chat, notifications).

- **URL:** `wss://<host>/ws` (nginx proxies `/ws` to the backend; local backend: `ws://localhost:8000/ws`).
- **Frames:** UTF-8 text frames with one JSON object each. Binary frames are answered with an `invalid_message` error.

## Message envelope

Both directions use the same shape:

```json
{ "type": "chat.message", "data": { "text": "hi" }, "id": "c-17" }
```

| Field | Type | Required | Meaning |
|---|---|---|---|
| `type` | string, 1-64 chars | yes | Event name, `<area>.<action>` (e.g. `matchmaking.join`). |
| `data` | object | no, defaults to `{}` | Event payload. |
| `id` | string, up to 64 chars | no | Set by the client to match a reply. The server copies it into its direct reply (`pong`, `error`, or the feature's response) and omits it on pushed events. |

## Connection lifecycle

```
client                                server
  |-- open wss://host/ws ------------->|
  |-- {"type":"auth","data":{"token":<access JWT>}} -->|   within 5 s
  |<-- {"type":"auth.ok","data":{"user_id":1}} -------|
  |                                    |
  |<-- {"type":"ping"} ---------------|   every 25 s
  |-- {"type":"pong"} --------------->|
  |        ... feature events ...      |
```

1. **Authenticate first.** The first frame must be `auth` with a valid **access** token from `POST /api/v1/auth/login` (or `/refresh`). Browsers cannot set headers on a WebSocket, and a token in the URL would end up in proxy logs, so the token goes in this first message.
2. Anything else, an invalid or expired token, a refresh token, or nothing within **5 s** closes the socket with code **4401**.
3. After `auth.ok` the connection stays authenticated until it closes, even if the access token expires meanwhile. To act as another user, open a new socket.

## Heartbeat

- The server sends `{"type":"ping"}` every **25 s**. The client should answer `{"type":"pong"}`.
- Any client frame counts as activity. If the server hears nothing for **60 s**, it closes with **4408**.
- The client may send `{"type":"ping","id":"..."}` at any time; the server answers `{"type":"pong","id":"..."}`. Useful to measure latency or detect a dead link from the client side.

Protocol-level WebSocket ping/pong frames from the browser or proxies do not count: browsers do not expose them, so the heartbeat is in JSON.

## Close codes

| Code | Meaning | Client should |
|---|---|---|
| 1000 | Normal close | nothing |
| 4401 | Not authenticated (no/invalid/expired token, auth timeout, user deleted) | refresh the access token, then reconnect; if refresh fails, go to login |
| 4408 | Heartbeat timeout | reconnect with backoff |
| 1006 / other | Network drop, server restart | reconnect with exponential backoff (e.g. 1 s, 2 s, 4 s ... max 30 s) |

## Built-in events

Client → server:

| `type` | `data` | Notes |
|---|---|---|
| `auth` | `{ "token": string }` | First frame only. Sending it again returns `already_authenticated`. |
| `ping` | `{}` | Server replies `pong`. |
| `pong` | `{}` | Reply to the server's `ping`. |

Server → client:

| `type` | `data` | Notes |
|---|---|---|
| `auth.ok` | `{ "user_id": number }` | Handshake succeeded. |
| `ping` | `{}` | Heartbeat. |
| `pong` | `{}` | Reply to the client's `ping`, carries its `id`. |
| `error` | `{ "code": string, "message": string, "details"?: any }` | The connection stays open. Carries the request `id` when there was one. `details` is there for some codes (see each feature). |

### Error codes

| `code` | When |
|---|---|
| `invalid_message` | Not JSON, not an object, missing `type`, or a binary frame. |
| `unknown_event` | No handler for this `type`. |
| `invalid_data` | The handler rejected `data` (validation failed). `details`: list of `{loc, msg, type}`. |
| `already_authenticated` | A second `auth` on the same socket. |
| `internal_error` | The handler crashed; details are in the server log. |

Feature handlers may add their own codes (e.g. `queue_full`); they are listed in the feature's section below.

## Feature events

Each feature adds its section here in its own PR, so the backend and frontend agree on names and payloads before implementation.

- Matchmaking (BE-06 / FE2-03): `matchmaking.*`, see [Matchmaking](#matchmaking)
- Chat sessions and messages (BE-07, BE-08 / FE2-04): `chat.*`, see [Chat](#chat)
- Notifications (DB-05 / FE1-07): `notification.*`

Every request below may carry an `id`; the direct reply (or `error`) carries it back. Events marked *push* arrive without an `id`.

### Matchmaking

The user must have a complete profile (`role`, `birth_date`, `gender`, `language`: see `GET /api/v1/users/me` → `missing_fields`).

**Preferences** (all optional, defaults accept anyone):

| Field | Values | Default |
|---|---|---|
| `role` | `teacher`, `student`, `random` (partner's role) | `random` |
| `gender` | `male`, `female`, `other`, `any` | `any` |
| `min_age`, `max_age` | 13-120, `min_age <= max_age`, both inclusive | 13, 120 |

Two users are matched when **each** one's preferences accept the other's profile. The partner is the compatible user who has waited longest.

Client → server:

| `type` | `data` | Reply |
|---|---|---|
| `matchmaking.join` | `{ "preferences": Preferences }` | `matchmaking.status` with `state` `queued`, or `matched` if a partner was found at once (then `matchmaking.matched` arrives just before the reply). Joining again while queued updates the preferences and keeps the place in the queue. |
| `matchmaking.cancel` | `{}` | `matchmaking.status` `idle` (also when not queued). |
| `matchmaking.status` | `{}` | `matchmaking.status`. Ask after a reconnect. |

Server → client:

| `type` | `data` | Notes |
|---|---|---|
| `matchmaking.status` | `{ "state": "idle" \| "queued" \| "matched", "preferences": Preferences \| null, "joined_at": ISO-8601 \| null }` | Reply, and *push* to the user's other tabs when one tab joins or cancels. |
| `matchmaking.matched` | `{ "partner": PublicProfile, "session": ChatSession }` | *push* to both users. They are out of the queue and in a connected chat. `PublicProfile` is the body of `GET /api/v1/users/{id}`, `ChatSession` see [Chat](#chat). |

Errors: `profile_incomplete` (`details.missing` lists the fields), `already_in_chat` (leave the current chat first), `invalid_data` (`details` is a list of `{loc, msg, type}`, e.g. `loc: ["preferences", "min_age"]`).

The user leaves the queue when their **last** tab disconnects: nobody could be told about a match.

### Chat

States of a user: **waiting** (in the matchmaking queue, no session yet) → **connected** (a session started by `matchmaking.matched`) → **disconnected** (the session ended). A user has at most one connected session and cannot join the queue while in it (`already_in_chat`). An ended session never comes back; the next chat is a new session.

A session ends when either user:
- sends `chat.leave` (reason `left`);
- sends `chat.skip` (reason `skipped`): the skipper is put back in the queue with their last preferences and is never matched with the skipped partner in that search;
- closes their **last** tab and does not come back within the grace period (30 s, `CHAT_RECONNECT_GRACE_SECONDS`): reason `connection_lost`.

`ChatSession` (also returned by `GET /api/v1/chat/sessions/current`, `/sessions`, `/sessions/{id}`):

```json
{
  "id": 7,
  "status": "connected",
  "partner": { "id": 2, "username": "bob", "role": "teacher", "age": 40, "gender": "male", "language": "en", "bio": null, "created_at": "..." },
  "partner_online": true,
  "started_at": "2026-12-07T10:00:00Z",
  "ended_at": null,
  "end_reason": null,
  "ended_by": null
}
```

`status`: `connected` or `disconnected`; `end_reason`: `left`, `skipped`, `connection_lost` or `null`; `ended_by`: the user who left, skipped or lost the connection.

Client → server:

| `type` | `data` | Reply |
|---|---|---|
| `chat.current` | `{}` | `chat.session` `{ "session": ChatSession \| null }` |
| `chat.leave` | `{}` | `chat.ended` |
| `chat.skip` | `{}` | `chat.ended` arrives first, then the reply `matchmaking.status` (`queued`, or `matched` followed by a new chat) |

Server → client:

| `type` | `data` | Notes |
|---|---|---|
| `chat.session` | `{ "session": ChatSession \| null }` | Reply to `chat.current`; also *pushed* to a tab right after `auth.ok` when the user is in a chat (reload, reconnect). |
| `chat.ended` | `{ "session_id", "reason", "ended_by" }` | *push* to both users (all tabs). Compare `ended_by` with your id to tell "you left" from "partner left". |
| `chat.partner_away` | `{ "session_id", "grace_seconds" }` | *push*: the partner lost every tab; the chat ends in `grace_seconds` unless they come back. |
| `chat.partner_back` | `{ "session_id" }` | *push*: the partner reconnected in time. |

Errors: `not_in_chat` (`chat.leave` / `chat.skip` without a connected session).

#### Messages

Text only, 1-2000 characters after trimming. Sent over the socket, read back over HTTP.

| `type` | Direction | `data` | Notes |
|---|---|---|---|
| `chat.send` | client → server | `{ "text": string }` | Reply: `chat.message` with the stored message (use the `id` envelope field to match it to the bubble you showed). |
| `chat.message` | server → client | `ChatMessage` | *push* to the partner and to the sender's other tabs. |
| `chat.typing` | client → server | `{}` | No reply. Send at most every few seconds while the user types. |
| `chat.typing` | server → client | `{ "session_id" }` | *push* to the partner. Hide the indicator after ~5 s without a new one. |

```json
ChatMessage: { "id": 42, "session_id": 7, "sender_id": 1, "text": "Hola", "sent_at": "2026-12-07T10:01:00Z" }
```

`sender_id` equal to your id → your bubble. Errors: `not_in_chat`, `invalid_data` (empty or too long text).

**History** — `GET /api/v1/chat/sessions/{id}/messages` (also for ended sessions), oldest first, `{ "items": ChatMessage[], "has_more": bool }`:
- no cursor: the latest `limit` (default 50, max 100);
- `?before=<id>`: older messages, for scrolling up (`has_more` = there are even older ones);
- `?after=<id>`: newer messages, to catch up after a reconnect (messages sent while you were away are stored and are not pushed again).

#### Translation

Optional (BE-13): on only when the server has a provider (`GET /api/v1/chat/translation` → `{ "available": bool }`; hide the toggle and the action when `false`). Messages are translated into the reader's profile `language`.

- **Auto:** with `auto_translate: true` in the profile (`PATCH /api/v1/users/me`), each incoming message arrives as usual and is followed by `chat.translation` when ready. Messages already in the reader's language get none.
- **On demand:** `chat.translate` `{ "message_id": number }` for any message of your chats → reply `chat.translation`.
- **History:** each message from the partner carries `translation` (into your language) once it was translated, else `null`.

```json
chat.translation: { "message_id": 42, "session_id": 7, "language": "en", "text": "Hello", "source_language": "es" }
```

Errors: `translation_unavailable` (no provider), `translation_failed` (provider down or language not supported), `message_not_found`. A failed translation never delays or drops the original message.

## Backend notes

- Handlers register in `app/ws/events.py`: `@registry.on("chat.message") async def handler(conn, data, message_id)`. `auth`, `ping` and `pong` are reserved. The module must be imported in `app/main.py` to register.
- `conn.services` is the process-wide `Realtime` (`app/services/realtime.py`): users, matchmaking, chat. Raise `WsError(code, message, details)` to answer with an `error`.
- `@registry.on_connect` / `@registry.on_disconnect` hooks run after `auth.ok` and after a socket is gone; `manager.is_online(user_id)` tells whether other tabs remain.
- `app.ws.manager.manager.send_to_user(user_id, type, data)` pushes an event to every open tab of a user.
- Connections are tracked per process. Uvicorn runs one worker today; running several needs fan-out over Redis pub/sub inside `send_to_user`.
- Timings are configurable: `WS_AUTH_TIMEOUT_SECONDS`, `WS_HEARTBEAT_INTERVAL_SECONDS`, `WS_HEARTBEAT_TIMEOUT_SECONDS`.
