"""One-to-one text messages (BE-08).

A message can be sent only in the sender's connected session. It is stored,
then pushed to the partner and to the sender's other tabs. History is read
with cursors (message ids), so a client that reconnects asks for what came
after the last message it has.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import count
from typing import Protocol

from app.schemas.chat import ChatMessage, MessagePage
from app.services.chat import ChatSessionService, NotInChatError
from app.ws.manager import Connection, ConnectionManager


@dataclass
class MessageRecord:
    id: int
    session_id: int
    sender_id: int
    text: str
    sent_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_schema(self) -> ChatMessage:
        return ChatMessage(
            id=self.id, session_id=self.session_id, sender_id=self.sender_id, text=self.text, sent_at=self.sent_at
        )


class MessageRepository(Protocol):
    async def add(self, session_id: int, sender_id: int, text: str) -> MessageRecord: ...

    async def page(
        self, session_id: int, *, before: int | None, after: int | None, limit: int
    ) -> tuple[list[MessageRecord], bool]:
        """Up to `limit` messages, oldest first, and whether more exist beyond them."""
        ...


class InMemoryMessageRepository:
    """Temporary store until the `messages` table exists (DB-02, #10)."""

    def __init__(self) -> None:
        self._by_session: dict[int, list[MessageRecord]] = {}
        self._ids = count(1)

    async def add(self, session_id: int, sender_id: int, text: str) -> MessageRecord:
        message = MessageRecord(id=next(self._ids), session_id=session_id, sender_id=sender_id, text=text)
        self._by_session.setdefault(session_id, []).append(message)
        return message

    async def page(
        self, session_id: int, *, before: int | None, after: int | None, limit: int
    ) -> tuple[list[MessageRecord], bool]:
        messages = self._by_session.get(session_id, [])  # ids ascending
        if after is not None:
            newer = [m for m in messages if m.id > after]
            return newer[:limit], len(newer) > limit
        older = [m for m in messages if before is None or m.id < before]
        return older[-limit:] if limit else [], len(older) > limit


class MessageService:
    def __init__(self, messages: MessageRepository, chat: ChatSessionService, connections: ConnectionManager):
        self._messages = messages
        self._chat = chat
        self._connections = connections

    async def send(self, sender_id: int, text: str, *, exclude: Connection | None = None) -> ChatMessage:
        """Store and deliver. `exclude`: the sender's tab that gets the direct reply."""
        session = await self._chat.current(sender_id)
        if session is None:
            raise NotInChatError("You can only send messages in a connected chat")
        message = (await self._messages.add(session.id, sender_id, text)).to_schema()
        data = message.model_dump(mode="json")
        await self._connections.send_to_user(session.partner_of(sender_id), "chat.message", data)
        await self._connections.send_to_user(sender_id, "chat.message", data, exclude=exclude)
        return message

    async def typing(self, sender_id: int) -> None:
        session = await self._chat.current(sender_id)
        if session is None:
            raise NotInChatError()
        await self._connections.send_to_user(session.partner_of(sender_id), "chat.typing", {"session_id": session.id})

    async def history(
        self, session_id: int, *, before: int | None = None, after: int | None = None, limit: int = 50
    ) -> MessagePage:
        records, has_more = await self._messages.page(session_id, before=before, after=after, limit=limit)
        return MessagePage(items=[r.to_schema() for r in records], has_more=has_more)
