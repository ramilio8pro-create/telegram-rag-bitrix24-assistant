from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
    select,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)
from sqlalchemy.pool import StaticPool

from .models import KnowledgeDocument, Message, SearchResult, User
from .search import EmbeddingProvider, HybridSearcher


class Base(DeclarativeBase):
    pass


class UserModel(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    messages: Mapped[list[MessageModel]] = relationship(back_populates="user", cascade="all, delete-orphan")


class MessageModel(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id"), index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    user: Mapped[UserModel] = relationship(back_populates="messages")


class DocumentModel(Base):
    __tablename__ = "documents"

    url: Mapped[str] = mapped_column(String(2048), primary_key=True)
    title: Mapped[str] = mapped_column(String(1024), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(255), default="bitrix24", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)


class KnowledgeRepository:
    """SQLAlchemy repository backed by PostgreSQL in production."""

    def __init__(self, database_url: str, embedding_provider: EmbeddingProvider | None = None):
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        kwargs = {"connect_args": connect_args}
        if database_url == "sqlite+pysqlite:///:memory:":
            kwargs["poolclass"] = StaticPool
        self.engine = create_engine(database_url, future=True, **kwargs)
        self.session_factory = sessionmaker(self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)
        self.embedding_provider = embedding_provider or EmbeddingProvider()
        self.searcher = HybridSearcher(self.embedding_provider)

    def _session(self) -> Session:
        return self.session_factory()

    @staticmethod
    def _to_user(model: UserModel) -> User:
        return User(model.telegram_id, model.username, model.first_name, model.last_seen_at.isoformat())

    @staticmethod
    def _to_document(model: DocumentModel) -> KnowledgeDocument:
        return KnowledgeDocument(model.url, model.title, model.content, model.source, model.updated_at.isoformat(), model.embedding)

    def upsert_user(self, user: User) -> None:
        with self._session() as session:
            model = session.get(UserModel, user.telegram_id)
            if model is None:
                model = UserModel(telegram_id=user.telegram_id)
                session.add(model)
            model.username = user.username
            model.first_name = user.first_name
            model.last_seen_at = datetime.now(UTC)
            session.commit()

    def add_message(self, message: Message) -> None:
        with self._session() as session:
            user = session.get(UserModel, message.telegram_id)
            if user is None:
                user = UserModel(telegram_id=message.telegram_id)
                session.add(user)
                session.flush()
            user.last_seen_at = datetime.now(UTC)
            session.add(
                MessageModel(
                    telegram_id=message.telegram_id,
                    role=message.role,
                    content=message.content,
                    created_at=datetime.fromisoformat(message.created_at) if message.created_at else datetime.now(UTC),
                )
            )
            session.commit()

    def history(self, telegram_id: int, limit: int = 8) -> list[Message]:
        with self._session() as session:
            rows = session.scalars(
                select(MessageModel).where(MessageModel.telegram_id == telegram_id).order_by(MessageModel.id.desc()).limit(limit)
            ).all()
        return [Message(row.telegram_id, row.role, row.content, row.created_at.isoformat()) for row in reversed(rows)]

    def upsert_documents(self, documents: Iterable[KnowledgeDocument]) -> int:
        count = 0
        with self._session() as session:
            for document in documents:
                model = session.get(DocumentModel, document.url)
                if model is None:
                    model = DocumentModel(url=document.url)
                    session.add(model)
                model.title = document.title
                model.content = document.content
                model.source = document.source
                model.updated_at = datetime.fromisoformat(document.updated_at) if document.updated_at else datetime.now(UTC)
                model.embedding = document.embedding or self.embedding_provider.encode(f"{document.title}\n{document.content}")
                count += 1
            session.commit()
        return count

    def load_json_documents(self, path: str | Path) -> int:
        source = Path(path)
        if not source.exists():
            return 0
        raw = json.loads(source.read_text(encoding="utf-8"))
        return self.upsert_documents(KnowledgeDocument(**item) for item in raw)

    def all_documents(self) -> list[KnowledgeDocument]:
        with self._session() as session:
            rows = session.scalars(select(DocumentModel)).all()
        return [self._to_document(row) for row in rows]

    def search_documents(self, query: str, history: list[Message] | None = None, limit: int = 4) -> list[SearchResult]:
        return self.searcher.search(self.all_documents(), query, history or [], limit=limit)

    def stats(self) -> dict[str, int]:
        with self._session() as session:
            users = session.scalar(select(func.count()).select_from(UserModel)) or 0
            messages = session.scalar(select(func.count()).select_from(MessageModel)) or 0
            documents = session.scalar(select(func.count()).select_from(DocumentModel)) or 0
        return {"users": users, "messages": messages, "documents": documents}
