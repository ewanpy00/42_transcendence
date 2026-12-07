from datetime import date, datetime

from sqlalchemy import Index, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_search", "role", "gender", "birth_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    username: Mapped[str] = mapped_column(unique=True)
    hashed_password: Mapped[str]
    is_admin: Mapped[bool] = mapped_column(server_default="false")
    role: Mapped[str | None]
    birth_date: Mapped[date | None]
    gender: Mapped[str | None]
    bio: Mapped[str | None]
    avatar_path: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
