from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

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
