"""Matchmaking queue (BE-06).

The queue lives in Redis (one hash, user id -> entry), so a user is in it at
most once. Matching runs under a lock: a join looks for the longest-waiting
compatible user; if there is none the user waits in the queue.

Two users are compatible when each one's preferences accept the other's
profile (role, gender, age) and neither asked to avoid the other (skip).
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from redis.asyncio import Redis

from app.schemas.matchmaking import MatchPreferences, QueueStatus
from app.services.auth import UserRecord
from app.services.profile import age_on, ensure_ready_for_matchmaking, today


@dataclass
class QueueEntry:
    user_id: int
    preferences: MatchPreferences
    # Profile snapshot taken at join time: what the other side's preferences check.
    role: str
    gender: str
    age: int
    joined_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    # Users not to be matched with (the partner just skipped).
    avoid: list[int] = field(default_factory=list)

    @classmethod
    def for_user(cls, user: UserRecord, preferences: MatchPreferences, avoid: Iterable[int] = ()) -> "QueueEntry":
        return cls(
            user_id=user.id,
            preferences=preferences,
            role=user.role,
            gender=user.gender,
            age=age_on(user.birth_date, today()),
            avoid=sorted(set(avoid)),
        )

    def to_json(self) -> str:
        data = asdict(self)
        data["preferences"] = self.preferences.model_dump()
        data["joined_at"] = self.joined_at.isoformat()
        return json.dumps(data)

    @classmethod
    def from_json(cls, raw: str) -> "QueueEntry":
        data = json.loads(raw)
        data["preferences"] = MatchPreferences.model_validate(data["preferences"])
        data["joined_at"] = datetime.fromisoformat(data["joined_at"])
        return cls(**data)

    def status(self) -> QueueStatus:
        return QueueStatus(state="queued", preferences=self.preferences, joined_at=self.joined_at)


def accepts(preferences: MatchPreferences, other: QueueEntry) -> bool:
    return (
        preferences.role in ("random", other.role)
        and preferences.gender in ("any", other.gender)
        and preferences.min_age <= other.age <= preferences.max_age
    )


def compatible(a: QueueEntry, b: QueueEntry) -> bool:
    return (
        a.user_id != b.user_id
        and b.user_id not in a.avoid
        and a.user_id not in b.avoid
        and accepts(a.preferences, b)
        and accepts(b.preferences, a)
    )


class MatchmakingQueue:
    KEY = "matchmaking:queue"
    # user id -> last preferences used, to re-queue after a skip
    PREFERENCES_KEY = "matchmaking:preferences"

    def __init__(self, redis: Redis):
        self._redis = redis

    async def get(self, user_id: int) -> QueueEntry | None:
        raw = await self._redis.hget(self.KEY, str(user_id))
        return QueueEntry.from_json(raw) if raw else None

    async def put(self, entry: QueueEntry) -> None:
        await self._redis.hset(self.KEY, str(entry.user_id), entry.to_json())

    async def remove(self, user_id: int) -> bool:
        return bool(await self._redis.hdel(self.KEY, str(user_id)))

    async def save_preferences(self, user_id: int, preferences: MatchPreferences) -> None:
        await self._redis.hset(self.PREFERENCES_KEY, str(user_id), preferences.model_dump_json())

    async def last_preferences(self, user_id: int) -> MatchPreferences | None:
        raw = await self._redis.hget(self.PREFERENCES_KEY, str(user_id))
        return MatchPreferences.model_validate_json(raw) if raw else None

    async def all(self) -> list[QueueEntry]:
        """Oldest first."""
        entries = [QueueEntry.from_json(raw) for raw in (await self._redis.hgetall(self.KEY)).values()]
        return sorted(entries, key=lambda e: e.joined_at)


class AlreadyInChatError(Exception):
    """The user is in an active chat session and cannot queue. WS code `already_in_chat`."""


OnMatch = Callable[[QueueEntry, QueueEntry], Awaitable[None]]
CanJoin = Callable[[int], Awaitable[bool]]


async def _always(_: int) -> bool:
    return True


class MatchmakingService:
    def __init__(
        self,
        queue: MatchmakingQueue,
        on_match: OnMatch,
        is_online: Callable[[int], bool],
        can_join: CanJoin = _always,
    ):
        self._queue = queue
        self._on_match = on_match
        self._is_online = is_online
        self._can_join = can_join
        self._lock = asyncio.Lock()

    async def join(self, user: UserRecord, preferences: MatchPreferences, avoid: Iterable[int] = ()) -> QueueStatus:
        """Match the user now, or put them in the queue. Joining again while
        queued updates the preferences and keeps the place in the queue."""
        ensure_ready_for_matchmaking(user)
        if not await self._can_join(user.id):
            raise AlreadyInChatError("Leave the current chat before looking for a new partner")
        async with self._lock:
            await self._queue.save_preferences(user.id, preferences)
            entry = QueueEntry.for_user(user, preferences, avoid)
            previous = await self._queue.get(user.id)
            if previous is not None:
                entry.joined_at = previous.joined_at
                entry.avoid = sorted({*previous.avoid, *entry.avoid})

            for candidate in await self._queue.all():
                if candidate.user_id == user.id:
                    continue
                if not self._is_online(candidate.user_id):
                    # Left behind by a restart or a missed disconnect.
                    await self._queue.remove(candidate.user_id)
                    continue
                if compatible(entry, candidate):
                    await self._queue.remove(candidate.user_id)
                    await self._queue.remove(user.id)
                    # Inside the lock: neither user can queue again before the match is recorded.
                    await self._on_match(candidate, entry)
                    return QueueStatus(state="matched")

            await self._queue.put(entry)
            return entry.status()

    async def cancel(self, user_id: int) -> bool:
        async with self._lock:
            return await self._queue.remove(user_id)

    async def last_preferences(self, user_id: int) -> MatchPreferences:
        return await self._queue.last_preferences(user_id) or MatchPreferences()

    async def status(self, user_id: int) -> QueueStatus:
        entry = await self._queue.get(user_id)
        return entry.status() if entry else QueueStatus(state="idle")
