"""One-to-one text messages (BE-08) and their translation (BE-13).

A message can be sent only in the sender's connected session. It is stored,
then pushed to the partner and to the sender's other tabs. History is read
with cursors (message ids), so a client that reconnects asks for what came
after the last message it has.

If the partner has `auto_translate` on, the message is translated into their
profile language in the background and pushed as `chat.translation`; the
original is never held back waiting for the provider.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import count
from typing import Protocol

from app.schemas.chat import ChatMessage, MessagePage, MessageTranslation
from app.services.auth import UserRepository
from app.services.chat import ChatSessionService, NotInChatError
from app.services.translation import Translation, TranslationError, TranslationService
from app.ws.manager import Connection, ConnectionManager

logger = logging.getLogger("app.chat")


@dataclass
class MessageRecord:
    id: int
    session_id: int
    sender_id: int
    text: str
    sent_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    # target language -> translation
    translations: dict[str, Translation] = field(default_factory=dict)

    def to_schema(self, translation_language: str | None = None) -> ChatMessage:
        translation = self.translations.get(translation_language) if translation_language else None
        return ChatMessage(
            id=self.id,
            session_id=self.session_id,
            sender_id=self.sender_id,
            text=self.text,
            sent_at=self.sent_at,
            translation=_translation_schema(translation) if translation else None,
        )


def _translation_schema(translation: Translation) -> MessageTranslation:
    return MessageTranslation(
        language=translation.language, text=translation.text, source_language=translation.source_language
    )


class MessageRepository(Protocol):
    async def add(self, session_id: int, sender_id: int, text: str) -> MessageRecord: ...
    async def get(self, message_id: int) -> MessageRecord | None: ...
    async def set_translation(self, message_id: int, translation: Translation) -> None: ...

    async def page(
        self, session_id: int, *, before: int | None, after: int | None, limit: int
    ) -> tuple[list[MessageRecord], bool]:
        """Up to `limit` messages, oldest first, and whether more exist beyond them."""
        ...


class InMemoryMessageRepository:
    """Temporary store until the `messages` table exists (DB-02, #10)."""

    def __init__(self) -> None:
        self._by_session: dict[int, list[MessageRecord]] = {}
        self._by_id: dict[int, MessageRecord] = {}
        self._ids = count(1)

    async def add(self, session_id: int, sender_id: int, text: str) -> MessageRecord:
        message = MessageRecord(id=next(self._ids), session_id=session_id, sender_id=sender_id, text=text)
        self._by_session.setdefault(session_id, []).append(message)
        self._by_id[message.id] = message
        return message

    async def get(self, message_id: int) -> MessageRecord | None:
        return self._by_id.get(message_id)

    async def set_translation(self, message_id: int, translation: Translation) -> None:
        self._by_id[message_id].translations[translation.language] = translation

    async def page(
        self, session_id: int, *, before: int | None, after: int | None, limit: int
    ) -> tuple[list[MessageRecord], bool]:
        messages = self._by_session.get(session_id, [])  # ids ascending
        if after is not None:
            newer = [m for m in messages if m.id > after]
            return newer[:limit], len(newer) > limit
        older = [m for m in messages if before is None or m.id < before]
        return older[-limit:] if limit else [], len(older) > limit


class MessageNotFoundError(Exception):
    code = "message_not_found"


class MessageService:
    def __init__(
        self,
        messages: MessageRepository,
        chat: ChatSessionService,
        connections: ConnectionManager,
        users: UserRepository,
        translation: TranslationService,
    ):
        self._messages = messages
        self._chat = chat
        self._connections = connections
        self._users = users
        self.translation = translation
        self._background: set[asyncio.Task] = set()

    async def send(self, sender_id: int, text: str, *, exclude: Connection | None = None) -> ChatMessage:
        """Store and deliver. `exclude`: the sender's tab that gets the direct reply."""
        session = await self._chat.current(sender_id)
        if session is None:
            raise NotInChatError("You can only send messages in a connected chat")
        record = await self._messages.add(session.id, sender_id, text)
        message = record.to_schema()
        data = message.model_dump(mode="json")
        partner_id = session.partner_of(sender_id)
        await self._connections.send_to_user(partner_id, "chat.message", data)
        await self._connections.send_to_user(sender_id, "chat.message", data, exclude=exclude)
        if self.translation.available:
            task = asyncio.create_task(self._auto_translate(record, partner_id))
            self._background.add(task)
            task.add_done_callback(self._background.discard)
        return message

    async def typing(self, sender_id: int) -> None:
        session = await self._chat.current(sender_id)
        if session is None:
            raise NotInChatError()
        await self._connections.send_to_user(session.partner_of(sender_id), "chat.typing", {"session_id": session.id})

    async def history(
        self, session_id: int, viewer_id: int, *, before: int | None = None, after: int | None = None, limit: int = 50
    ) -> MessagePage:
        viewer = await self._users.get_by_id(viewer_id)
        records, has_more = await self._messages.page(session_id, before=before, after=after, limit=limit)
        items = [r.to_schema(viewer.language if r.sender_id != viewer_id else None) for r in records]
        return MessagePage(items=items, has_more=has_more)

    async def translate(self, user_id: int, message_id: int) -> dict:
        """On demand: translate a message of one of the user's chats into their language."""
        record = await self._messages.get(message_id)
        session = await self._chat.get_for(record.session_id, user_id) if record else None
        if session is None:
            raise MessageNotFoundError("Message not found")
        user = await self._users.get_by_id(user_id)
        if not user.language:
            raise TranslationError("Set your language in the profile first")
        translation = await self._store_translation(record, user.language)
        return self.translation_event(record, translation)

    @staticmethod
    def translation_event(record: MessageRecord, translation: Translation) -> dict:
        return {
            "message_id": record.id,
            "session_id": record.session_id,
            **_translation_schema(translation).model_dump(mode="json"),
        }

    async def _store_translation(self, record: MessageRecord, language: str) -> Translation:
        if language in record.translations:
            return record.translations[language]
        translation = await self.translation.translate(record.text, language)
        await self._messages.set_translation(record.id, translation)
        return translation

    async def _auto_translate(self, record: MessageRecord, reader_id: int) -> None:
        reader = await self._users.get_by_id(reader_id)
        if reader is None or not reader.auto_translate or not reader.language:
            return
        try:
            translation = await self._store_translation(record, reader.language)
        except TranslationError as exc:
            logger.warning("Could not translate message %s: %s", record.id, exc)
            return
        if translation.source_language == translation.language:
            return  # already in the reader's language
        await self._connections.send_to_user(reader_id, "chat.translation", self.translation_event(record, translation))
