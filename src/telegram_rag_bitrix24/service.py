from __future__ import annotations

import logging

from .assistant import Answer, Assistant, YandexGptClient
from .config import Settings
from .database import KnowledgeRepository
from .documentation import DocumentationCrawler
from .models import Message, User, utc_now
from .search import EmbeddingProvider

logger = logging.getLogger(__name__)


class AssistantService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.repository = KnowledgeRepository(settings.database_url, EmbeddingProvider(settings.embedding_model))
        self.repository.load_json_documents(settings.knowledge_path)
        yandex = None
        if settings.yandex_enabled:
            yandex = YandexGptClient(settings.yandex_api_key, settings.yandex_folder_id, settings.yandex_model_uri)
        self.assistant = Assistant(self.repository, yandex)

    def register_user(self, user: User) -> None:
        self.repository.upsert_user(user)

    def ask(self, telegram_id: int, question: str) -> Answer:
        question = " ".join(question.split()).strip()
        if not question:
            return Answer("Напишите вопрос по API Bitrix24.", ["https://apidocs.bitrix24.ru/"], "local-rag")
        history = self.repository.history(telegram_id)
        self.repository.add_message(Message(telegram_id, "user", question, utc_now()))
        answer = self.assistant.answer(question, history)
        self.repository.add_message(Message(telegram_id, "assistant", answer.text, utc_now()))
        return answer

    def seed(self) -> int:
        return self.repository.load_json_documents(self.settings.knowledge_path)

    def sync_documentation(self) -> int:
        crawler = DocumentationCrawler(
            self.settings.bitrix_docs_url,
            max_pages=self.settings.bitrix_max_pages,
            use_selenium=self.settings.use_selenium,
        )
        documents = crawler.crawl()
        count = self.repository.upsert_documents(documents)
        logger.info("Indexed %s documentation pages", count)
        return count

    def stats(self) -> dict[str, int]:
        return self.repository.stats()
