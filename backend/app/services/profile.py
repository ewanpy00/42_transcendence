"""User profile (BE-04): editing and the "ready for matchmaking" check."""

from datetime import UTC, date, datetime
from typing import Any

from app.services.auth import UserAlreadyExistsError, UserRecord, UserRepository

# A partner is matched on these (BE-06), so they must be set before joining the queue.
MATCHMAKING_FIELDS = ("role", "birth_date", "gender", "language")


class ProfileIncompleteError(Exception):
    """The user has not filled in what matchmaking needs. Maps to 403 `profile_incomplete`."""

    code = "profile_incomplete"

    def __init__(self, missing: list[str]):
        super().__init__("Complete your profile before matchmaking. Missing: " + ", ".join(missing))
        self.missing = missing


def today() -> date:
    return datetime.now(UTC).date()


def age_on(birth_date: date, on: date) -> int:
    had_birthday = (on.month, on.day) >= (birth_date.month, birth_date.day)
    return on.year - birth_date.year - (0 if had_birthday else 1)


def missing_profile_fields(user: UserRecord) -> list[str]:
    return [name for name in MATCHMAKING_FIELDS if getattr(user, name) is None]


def ensure_ready_for_matchmaking(user: UserRecord) -> None:
    """Call before putting a user in the queue (HTTP or WebSocket)."""
    missing = missing_profile_fields(user)
    if missing:
        raise ProfileIncompleteError(missing)


class ProfileService:
    def __init__(self, users: UserRepository):
        self._users = users

    async def update(self, user: UserRecord, changes: dict[str, Any]) -> UserRecord:
        """Apply validated changes (only the fields the client sent)."""
        username = changes.get("username")
        if username is not None:
            taken = await self._users.get_by_username(username)
            if taken is not None and taken.id != user.id:
                raise UserAlreadyExistsError("username")
        if not changes:
            return user
        return await self._users.update(user.id, changes)
