"""Tabele bazy danych. Każda marka ma własny zespół, pamięć i historię zmian."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class Brand(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    name: str
    niche: str
    audience: str = ""
    market: str = "Polska"
    language: str = "pl"
    tone: str = "warm"
    voice_do: str = ""
    voice_avoid: str = ""
    colors: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    platforms: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    formats: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class TeamMember(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("brand_id", "agent_key"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    agent_key: str
    enabled: bool = True
    model: str = "auto"
    collaboration: str = "single"
    skills: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    origin: str = "starter"
    updated_at: datetime = Field(default_factory=now)


class MemoryEntry(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    kind: str
    text: str
    source: str
    status: str = "active"
    created_at: datetime = Field(default_factory=now)


class ChangeLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    area: str
    summary: str
    created_at: datetime = Field(default_factory=now)


class Credential(SQLModel, table=True):
    provider: str = Field(primary_key=True)
    secret: str
    status: str = "unchecked"
    message: str = ""
    checked_at: datetime | None = None
