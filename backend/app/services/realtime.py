"""Services used by WebSocket handlers and the HTTP routes that share their state.

One instance per process (`core.deps.get_realtime`); tests build their own.
"""

from dataclasses import dataclass

from redis.asyncio import Redis

from app.core.config import get_settings
from app.schemas.user import PublicProfile
from app.services.auth import UserRepository
from app.services.chat import (
    ChatSessionRepository,
    ChatSessionService,
    InMemoryChatSessionRepository,
)
from app.services.matchmaking import MatchmakingQueue, MatchmakingService, QueueEntry
from app.services.messages import (
    InMemoryMessageRepository,
    MessageRepository,
    MessageService,
)
from app.services.translation import TranslationService, Translator
from app.ws.manager import ConnectionManager, manager


@dataclass
class Realtime:
    users: UserRepository
    connections: ConnectionManager
    matchmaking: MatchmakingService
    chat: ChatSessionService
    messages: MessageService


def build_realtime(
    users: UserRepository,
    redis: Redis,
    connections: ConnectionManager = manager,
    sessions: ChatSessionRepository | None = None,
    messages: MessageRepository | None = None,
    translator: Translator | None = None,
) -> Realtime:
    chat = ChatSessionService(
        sessions or InMemoryChatSessionRepository(),
        users,
        connections,
        grace_seconds=lambda: get_settings().chat_reconnect_grace_seconds,
    )

    async def start_chat(waiting: QueueEntry, joining: QueueEntry) -> None:
        session = await chat.start(waiting.user_id, joining.user_id)
        for me, partner in ((waiting, joining), (joining, waiting)):
            partner_user = await users.get_by_id(partner.user_id)
            view = await chat.view(session, me.user_id)
            await connections.send_to_user(
                me.user_id,
                "matchmaking.matched",
                {
                    "partner": PublicProfile.from_user(partner_user).model_dump(mode="json"),
                    "session": view.model_dump(mode="json"),
                },
            )

    matchmaking = MatchmakingService(
        MatchmakingQueue(redis), start_chat, connections.is_online, can_join=chat.is_free
    )
    return Realtime(
        users=users,
        connections=connections,
        matchmaking=matchmaking,
        chat=chat,
        messages=MessageService(
            messages or InMemoryMessageRepository(),
            chat,
            connections,
            users,
            TranslationService(translator, redis, get_settings().translation_cache_ttl_seconds),
        ),
    )
