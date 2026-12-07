"""Chat session events (BE-07). Protocol: docs/WS_PROTOCOL.md#chat."""

from typing import Any

from app.schemas.chat import SendMessage, TranslateRequest
from app.services.chat import NotInChatError
from app.services.messages import MessageNotFoundError
from app.services.realtime import Realtime
from app.services.translation import TranslationError
from app.ws.events import WsError, registry
from app.ws.manager import Connection


async def _end(conn: Connection, reason: str):
    rt: Realtime = conn.services
    try:
        return await rt.chat.end(conn.user_id, reason, exclude=conn)
    except NotInChatError as exc:
        raise WsError(exc.code, str(exc)) from None


@registry.on("chat.current")
async def current(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    rt: Realtime = conn.services
    session = await rt.chat.current(conn.user_id)
    view = await rt.chat.view(session, conn.user_id) if session else None
    await conn.send("chat.session", {"session": view.model_dump(mode="json") if view else None}, reply_to=message_id)


@registry.on("chat.leave")
async def leave(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    rt: Realtime = conn.services
    session = await _end(conn, "left")
    await conn.send("chat.ended", rt.chat.ended_event(session), reply_to=message_id)


@registry.on("chat.skip")
async def skip(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    """End the chat and look for someone else with the last preferences, never the same partner."""
    rt: Realtime = conn.services
    session = await _end(conn, "skipped")
    await conn.send("chat.ended", rt.chat.ended_event(session))
    user = await rt.users.get_by_id(conn.user_id)
    preferences = await rt.matchmaking.last_preferences(conn.user_id)
    status = await rt.matchmaking.join(user, preferences, avoid=[session.partner_of(conn.user_id)])
    payload = status.model_dump(mode="json")
    await conn.send("matchmaking.status", payload, reply_to=message_id)
    await rt.connections.send_to_user(conn.user_id, "matchmaking.status", payload, exclude=conn)


@registry.on("chat.send")
async def send_message(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    request = SendMessage.model_validate(data)
    rt: Realtime = conn.services
    try:
        message = await rt.messages.send(conn.user_id, request.text, exclude=conn)
    except NotInChatError as exc:
        raise WsError(exc.code, str(exc)) from None
    await conn.send("chat.message", message.model_dump(mode="json"), reply_to=message_id)


@registry.on("chat.typing")
async def typing(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    rt: Realtime = conn.services
    try:
        await rt.messages.typing(conn.user_id)
    except NotInChatError as exc:
        raise WsError(exc.code, str(exc)) from None


@registry.on("chat.translate")
async def translate(conn: Connection, data: dict[str, Any], message_id: str | None) -> None:
    """Translate one message into the user's profile language (also when auto-translate is off)."""
    request = TranslateRequest.model_validate(data)
    rt: Realtime = conn.services
    if not rt.messages.translation.available:
        raise WsError("translation_unavailable", "Translation is not configured on this server")
    try:
        event = await rt.messages.translate(conn.user_id, request.message_id)
    except MessageNotFoundError as exc:
        raise WsError(exc.code, str(exc)) from None
    except TranslationError as exc:
        raise WsError("translation_failed", str(exc)) from None
    await conn.send("chat.translation", event, reply_to=message_id)


@registry.on_connect
async def resume_session(conn: Connection) -> None:
    rt: Realtime = conn.services
    await rt.chat.user_online(conn.user_id, conn)


@registry.on_disconnect
async def start_grace_period(conn: Connection) -> None:
    rt: Realtime = conn.services
    if not rt.connections.is_online(conn.user_id):
        await rt.chat.user_offline(conn.user_id)
