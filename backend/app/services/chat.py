"""Chat session lifecycle (BE-07).

A session is created when matchmaking pairs two users and is `CONNECTED`
until one of them leaves, skips, or stays offline longer than the reconnect
grace period; then it is `DISCONNECTED` for good. A user waiting in the
matchmaking queue has no session yet (that is the "waiting" state).

A user has at most one connected session, and cannot queue while in one.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import count
from typing import Protocol

from app.schemas.chat import ChatSession
from app.schemas.user import PublicProfile
from app.services.auth import UserRepository
from app.ws.manager import Connection, ConnectionManager

logger = logging.getLogger("app.chat")

CONNECTED = "CONNECTED"
DISCONNECTED = "DISCONNECTED"


@dataclass
class ChatSessionRecord:
    id: int
    user1_id: int
    user2_id: int
    status: str = CONNECTED
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    end_reason: str | None = None
    ended_by: int | None = None

    def has(self, user_id: int) -> bool:
        return user_id in (self.user1_id, self.user2_id)

    def partner_of(self, user_id: int) -> int:
        return self.user2_id if user_id == self.user1_id else self.user1_id

    @property
    def is_active(self) -> bool:
        return self.status == CONNECTED


class ChatSessionRepository(Protocol):
    async def create(self, user1_id: int, user2_id: int) -> ChatSessionRecord: ...
    async def get(self, session_id: int) -> ChatSessionRecord | None: ...
    async def active_for(self, user_id: int) -> ChatSessionRecord | None: ...
    async def end(self, session_id: int, reason: str, ended_by: int) -> ChatSessionRecord: ...
    async def list_for(self, user_id: int, limit: int) -> list[ChatSessionRecord]: ...


class InMemoryChatSessionRepository:
    """Temporary store until the `chat_sessions` table exists (DB-02, #10)."""

    def __init__(self) -> None:
        self._sessions: dict[int, ChatSessionRecord] = {}
        self._ids = count(1)

    async def create(self, user1_id: int, user2_id: int) -> ChatSessionRecord:
        session = ChatSessionRecord(id=next(self._ids), user1_id=user1_id, user2_id=user2_id)
        self._sessions[session.id] = session
        return session

    async def get(self, session_id: int) -> ChatSessionRecord | None:
        return self._sessions.get(session_id)

    async def active_for(self, user_id: int) -> ChatSessionRecord | None:
        return next((s for s in self._sessions.values() if s.is_active and s.has(user_id)), None)

    async def end(self, session_id: int, reason: str, ended_by: int) -> ChatSessionRecord:
        session = self._sessions[session_id]
        session.status = DISCONNECTED
        session.ended_at = datetime.now(UTC)
        session.end_reason = reason
        session.ended_by = ended_by
        return session

    async def list_for(self, user_id: int, limit: int) -> list[ChatSessionRecord]:
        mine = [s for s in self._sessions.values() if s.has(user_id)]
        return sorted(mine, key=lambda s: s.id, reverse=True)[:limit]


class NotInChatError(Exception):
    """The action needs a connected session. WS code `not_in_chat`."""

    code = "not_in_chat"

    def __init__(self, message: str = "You are not in a chat"):
        super().__init__(message)


class ChatSessionService:
    def __init__(
        self,
        sessions: ChatSessionRepository,
        users: UserRepository,
        connections: ConnectionManager,
        grace_seconds: Callable[[], float],
    ):
        self._sessions = sessions
        self._users = users
        self._connections = connections
        self._grace_seconds = grace_seconds
        # user id -> timer that ends their session if they do not come back
        self._away: dict[int, asyncio.Task] = {}

    async def start(self, user1_id: int, user2_id: int) -> ChatSessionRecord:
        session = await self._sessions.create(user1_id, user2_id)
        logger.info("Chat session %s started: users %s and %s", session.id, user1_id, user2_id)
        return session

    async def current(self, user_id: int) -> ChatSessionRecord | None:
        return await self._sessions.active_for(user_id)

    async def get_for(self, session_id: int, user_id: int) -> ChatSessionRecord | None:
        """The session if the user took part in it."""
        session = await self._sessions.get(session_id)
        return session if session is not None and session.has(user_id) else None

    async def history(self, user_id: int, limit: int) -> list[ChatSessionRecord]:
        return await self._sessions.list_for(user_id, limit)

    async def is_free(self, user_id: int) -> bool:
        return await self._sessions.active_for(user_id) is None

    async def view(self, session: ChatSessionRecord, viewer_id: int) -> ChatSession:
        partner_id = session.partner_of(viewer_id)
        partner = await self._users.get_by_id(partner_id)
        return ChatSession(
            id=session.id,
            status=session.status.lower(),
            partner=PublicProfile.from_user(partner),
            partner_online=self._connections.is_online(partner_id),
            started_at=session.started_at,
            ended_at=session.ended_at,
            end_reason=session.end_reason,
            ended_by=session.ended_by,
        )

    async def end(self, user_id: int, reason: str, *, exclude: Connection | None = None) -> ChatSessionRecord:
        """End the user's connected session and tell both sides (`chat.ended`).
        `exclude`: the tab that asked, which gets a direct reply instead."""
        session = await self._sessions.active_for(user_id)
        if session is None:
            raise NotInChatError()
        session = await self._sessions.end(session.id, reason, user_id)
        for participant in (session.user1_id, session.user2_id):
            self._cancel_timer(participant)
            await self._connections.send_to_user(
                participant,
                "chat.ended",
                self.ended_event(session),
                exclude=exclude if participant == user_id else None,
            )
        logger.info("Chat session %s ended: %s by user %s", session.id, reason, user_id)
        return session

    @staticmethod
    def ended_event(session: ChatSessionRecord) -> dict:
        return {"session_id": session.id, "reason": session.end_reason, "ended_by": session.ended_by}

    async def user_offline(self, user_id: int) -> None:
        """Last tab closed: give the user a grace period to come back."""
        session = await self._sessions.active_for(user_id)
        if session is None:
            return
        grace = self._grace_seconds()
        self._cancel_timer(user_id)
        self._away[user_id] = asyncio.create_task(self._end_if_still_away(user_id, session.id, grace))
        await self._connections.send_to_user(
            session.partner_of(user_id),
            "chat.partner_away",
            {"session_id": session.id, "grace_seconds": grace},
        )

    async def user_online(self, user_id: int, conn: Connection) -> None:
        """A tab authenticated: resume the session if there is one."""
        session = await self._sessions.active_for(user_id)
        if session is None:
            return
        if self._cancel_timer(user_id):
            await self._connections.send_to_user(
                session.partner_of(user_id), "chat.partner_back", {"session_id": session.id}
            )
        view = await self.view(session, user_id)
        await conn.send("chat.session", {"session": view.model_dump(mode="json")})

    def _cancel_timer(self, user_id: int) -> bool:
        task = self._away.pop(user_id, None)
        if task is None or task.done():
            return False
        if task is not asyncio.current_task():
            task.cancel()
        return True

    async def _end_if_still_away(self, user_id: int, session_id: int, grace: float) -> None:
        await asyncio.sleep(grace)
        self._away.pop(user_id, None)
        session = await self._sessions.active_for(user_id)
        if session is None or session.id != session_id or self._connections.is_online(user_id):
            return
        await self.end(user_id, "connection_lost")
