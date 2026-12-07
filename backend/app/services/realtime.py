"""Services used by WebSocket handlers and the HTTP routes that share their state.

One instance per process (`core.deps.get_realtime`); tests build their own.
"""

from dataclasses import dataclass

from redis.asyncio import Redis

from app.schemas.user import PublicProfile
from app.services.auth import UserRepository
from app.services.matchmaking import MatchmakingQueue, MatchmakingService, QueueEntry
from app.ws.manager import ConnectionManager, manager


@dataclass
class Realtime:
    users: UserRepository
    connections: ConnectionManager
    matchmaking: MatchmakingService


def build_realtime(users: UserRepository, redis: Redis, connections: ConnectionManager = manager) -> Realtime:
    async def announce_match(waiting: QueueEntry, joining: QueueEntry) -> None:
        for me, partner in ((waiting, joining), (joining, waiting)):
            partner_user = await users.get_by_id(partner.user_id)
            await connections.send_to_user(
                me.user_id,
                "matchmaking.matched",
                {"partner": PublicProfile.from_user(partner_user).model_dump(mode="json")},
            )

    matchmaking = MatchmakingService(MatchmakingQueue(redis), announce_match, connections.is_online)
    return Realtime(users=users, connections=connections, matchmaking=matchmaking)
