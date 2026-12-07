from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.user import PublicProfile

SessionStatus = Literal["connected", "disconnected"]
EndReason = Literal["left", "skipped", "connection_lost"]


class ChatSession(BaseModel):
    """A chat as one participant sees it."""

    id: int
    status: SessionStatus
    partner: PublicProfile
    partner_online: bool = Field(description="False while the partner is reconnecting (grace period)")
    started_at: datetime
    ended_at: datetime | None
    end_reason: EndReason | None = Field(
        description="`left`, `skipped` or `connection_lost` (the grace period ran out)"
    )
    ended_by: int | None = Field(description="User id of whoever left, skipped or lost the connection")


MESSAGE_MAX_LENGTH = 2000


class SendMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MESSAGE_MAX_LENGTH)]


class MessageTranslation(BaseModel):
    language: str = Field(description="Target language (the reader's profile language)")
    text: str
    source_language: str | None = Field(description="Detected by the provider; equal to `language` when no translation was needed")


class ChatMessage(BaseModel):
    id: int
    session_id: int
    sender_id: int
    text: str
    sent_at: datetime
    translation: MessageTranslation | None = Field(
        None, description="In history: the stored translation into your language, if any"
    )


class TranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: int


class TranslationStatus(BaseModel):
    available: bool = Field(description="A translation provider is configured on the server")


class MessagePage(BaseModel):
    items: list[ChatMessage] = Field(description="Oldest first")
    has_more: bool = Field(description="More messages exist in the direction asked (older for `before`, newer for `after`)")
