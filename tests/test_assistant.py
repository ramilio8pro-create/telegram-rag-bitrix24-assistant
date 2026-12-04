import unittest

from telegram_rag_bitrix24.assistant import LocalRagAssistant
from telegram_rag_bitrix24.database import KnowledgeRepository
from telegram_rag_bitrix24.models import KnowledgeDocument, Message


class AssistantTests(unittest.TestCase):
    def test_answer_contains_source_and_relevant_text(self):
        repository = KnowledgeRepository("sqlite+pysqlite:///:memory:")
        repository.upsert_documents([KnowledgeDocument("https://example.test/webhook", "Webhook", "Webhook выдаёт доступ к REST API.")])
        answer = LocalRagAssistant(repository).answer("Как работает webhook?")
        self.assertIn("Webhook выдаёт доступ", answer.text)
        self.assertIn("https://example.test/webhook", answer.text)

    def test_follow_up_uses_previous_user_question(self):
        repository = KnowledgeRepository("sqlite+pysqlite:///:memory:")
        repository.upsert_documents([
            KnowledgeDocument("https://example.test/lead", "Создание лида", "Метод crm.lead.add создает лид."),
            KnowledgeDocument("https://example.test/fields", "Поля лида", "Для лида доступны поля TITLE, NAME, PHONE и EMAIL."),
        ])
        repository.add_message(Message(7, "user", "Как создать лид в CRM?"))
        answer = LocalRagAssistant(repository).answer("А какие у него поля?", repository.history(7))
        self.assertIn("https://example.test/fields", answer.text)
