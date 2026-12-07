"""Matchmaking events (BE-06). Protocol: docs/WS_PROTOCOL.md#matchmaking."""

from typing import Any

from app.schemas.matchmaking import JoinRequest, QueueStatus
from app.services.matchmaking import AlreadyInChatError
from app.services.profile import ProfileIncompleteError
from app.services.realtime import Realtime
from app.ws.events import WsError, registry
from app.ws.manager import Connection


async def _reply_and_sync(conn: Connection, status: QueueStatus, message_id: str | None) -> None:
    """Answer the tab that asked; keep the user's other tabs in step."""
    data: dict[str, Any] = status.model_dump(mode="json")
    rt: Realtime = conn.services
    await conn.send("matchmaking.status", data, reply_to=message_id)
    await rt.connections.send_to_user(conn.user_id, "matchmaking.status", data, exclude=conn)


@registry.on("matchmaking.join")
async def join(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    request = JoinRequest.model_validate(data)
    rt: Realtime = conn.services
    user = await rt.users.get_by_id(conn.user_id)
    try:
        status = await rt.matchmaking.join(user, request.preferences)
    except ProfileIncompleteError as exc:
        raise WsError(exc.code, str(exc), {"missing": exc.missing}) from None
    except AlreadyInChatError as exc:
        raise WsError("already_in_chat", str(exc)) from None
    await _reply_and_sync(conn, status, message_id)


@registry.on("matchmaking.cancel")
async def cancel(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    rt: Realtime = conn.services
    await rt.matchmaking.cancel(conn.user_id)
    await _reply_and_sync(conn, QueueStatus(state="idle"), message_id)


@registry.on("matchmaking.status")
async def status(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    rt: Realtime = conn.services
    current = await rt.matchmaking.status(conn.user_id)
    await conn.send("matchmaking.status", current.model_dump(mode="json"), reply_to=message_id)


@registry.on_disconnect
async def leave_queue_when_offline(conn: Connection) -> None:
    """Nobody could be told about a match, so the last closed tab takes the user out of the queue."""
    rt: Realtime = conn.services
    if not rt.connections.is_online(conn.user_id):
        await rt.matchmaking.cancel(conn.user_id)
