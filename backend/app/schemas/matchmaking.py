from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.user import MAX_AGE, MIN_AGE

PartnerRole = Literal["teacher", "student", "random"]
PartnerGender = Literal["male", "female", "other", "any"]


class MatchPreferences(BaseModel):
    """Who the user wants to talk to. Every field is optional; the defaults accept anyone."""

    model_config = ConfigDict(extra="forbid")

    role: PartnerRole = Field("random", description="Partner's role; `random` accepts both")
    gender: PartnerGender = Field("any", description="Partner's gender; `any` accepts all")
    min_age: int = Field(MIN_AGE, ge=MIN_AGE, le=MAX_AGE)
    max_age: int = Field(MAX_AGE, ge=MIN_AGE, le=MAX_AGE)

    @model_validator(mode="after")
    def _age_range(self) -> Self:
        if self.min_age > self.max_age:
            raise ValueError("min_age cannot be greater than max_age")
        return self


class JoinRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferences: MatchPreferences = Field(default_factory=MatchPreferences)


class QueueStatus(BaseModel):
    # `matched` only answers a join that found a partner at once; `matchmaking.matched` was pushed just before.
    state: Literal["idle", "queued", "matched"]
    preferences: MatchPreferences | None = None
    joined_at: datetime | None = None
