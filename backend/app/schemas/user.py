from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.core.languages import LANGUAGES
from app.services.auth import UserRecord
from app.services.profile import age_on, missing_profile_fields, today

MIN_AGE = 13
MAX_AGE = 120
BIO_MAX_LENGTH = 500

Role = Literal["teacher", "student"]
Gender = Literal["male", "female", "other"]


def _check_birth_date(value: date) -> date:
    now = today()
    if value > now:
        raise PydanticCustomError("date_in_future", "Birth date cannot be in the future")
    age = age_on(value, now)
    if age < MIN_AGE:
        raise PydanticCustomError("too_young", "You must be at least {min_age} years old", {"min_age": MIN_AGE})
    if age > MAX_AGE:
        raise PydanticCustomError("too_old", "Age cannot be more than {max_age} years", {"max_age": MAX_AGE})
    return value


def _check_language(value: str) -> str:
    if value not in LANGUAGES:
        raise PydanticCustomError(
            "unknown_language",
            "Unknown language code '{code}'. Use a two-letter ISO 639-1 code from GET /api/v1/languages",
            {"code": value},
        )
    return value


Username = Annotated[str, Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_]+$")]
BirthDate = Annotated[date, AfterValidator(_check_birth_date)]
LanguageCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True),
    AfterValidator(_check_language),
]
# An empty bio clears it.
Bio = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=BIO_MAX_LENGTH),
    AfterValidator(lambda value: value or None),
]


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    created_at: datetime


class ProfileUpdate(BaseModel):
    """PATCH body: send only the fields to change.

    `role`, `birth_date`, `gender`, `language` and `username` cannot be cleared
    (null is rejected); `bio` is cleared with `null` or `""`.
    """

    model_config = ConfigDict(extra="forbid")

    # Defaults are not validated, so an omitted field stays unset, while an
    # explicit null fails the type check with a clear message.
    username: Username = None
    role: Role = None
    birth_date: BirthDate = Field(None, description="YYYY-MM-DD; the age shown to others is computed from it")
    gender: Gender = None
    language: LanguageCode = Field(None, description="ISO 639-1 code, see GET /api/v1/languages")
    bio: Bio | None = None
    auto_translate: bool = Field(None, description="Translate incoming chat messages into `language`")


class PublicProfile(BaseModel):
    """What other users see. No email, no exact birth date."""

    id: int
    username: str
    role: Role | None
    age: int | None
    gender: Gender | None
    language: str | None
    bio: str | None
    created_at: datetime

    @classmethod
    def from_user(cls, user: UserRecord) -> "PublicProfile":
        return cls(**_public_fields(user))


class MyProfile(PublicProfile):
    email: str
    birth_date: date | None
    auto_translate: bool
    profile_complete: bool = Field(description="Everything matchmaking needs is filled in")
    missing_fields: list[str] = Field(description="Fields to fill in before matchmaking")

    @classmethod
    def from_user(cls, user: UserRecord) -> "MyProfile":
        missing = missing_profile_fields(user)
        return cls(
            **_public_fields(user),
            email=user.email,
            birth_date=user.birth_date,
            auto_translate=user.auto_translate,
            profile_complete=not missing,
            missing_fields=missing,
        )


class Language(BaseModel):
    code: str
    name: str


def _public_fields(user: UserRecord) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "age": age_on(user.birth_date, today()) if user.birth_date else None,
        "gender": user.gender,
        "language": user.language,
        "bio": user.bio,
        "created_at": user.created_at,
    }
