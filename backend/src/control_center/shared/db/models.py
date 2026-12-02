import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ARRAY, DateTime, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from control_center.shared.db.base import Base, TimestampMixin


class Scope(StrEnum):
    """What an API key may do."""

    CHAT = "chat"
    EMBEDDINGS = "embeddings"


ALL_SCOPES = [scope.value for scope in Scope]


class App(TimestampMixin, Base):
    """A client application (DocMate, TaskMate, ...). Keys, budgets and usage hang off it."""

    __tablename__ = "apps"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    keys: Mapped[list["ApiKey"]] = relationship(back_populates="app", lazy="raise")


class ApiKey(TimestampMixin, Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    app_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    key_prefix: Mapped[str] = mapped_column(String(16))
    # Unique index = the lookup path on every request: hash the incoming key, find this row.
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(32)))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # "raise" forbids accidental lazy loads (hidden extra queries); load explicitly instead.
    app: Mapped[App] = relationship(back_populates="keys", lazy="raise")
