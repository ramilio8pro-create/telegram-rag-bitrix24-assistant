from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class User:
    telegram_id: int
    username: str | None = None
    first_name: str | None = None
    last_seen_at: str | None = None


@dataclass(frozen=True)
class Message:
    telegram_id: int
    role: str
    content: str
    created_at: str | None = None


@dataclass(frozen=True)
class KnowledgeDocument:
    url: str
    title: str
    content: str
    source: str = "bitrix24"
    updated_at: str | None = None
    embedding: list[float] | None = None


@dataclass(frozen=True)
class SearchResult:
    url: str
    title: str
    content: str
    lexical_score: float
    semantic_score: float
    rrf_score: float
