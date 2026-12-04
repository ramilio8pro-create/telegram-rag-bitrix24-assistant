import unittest

from telegram_rag_bitrix24.database import KnowledgeRepository
from telegram_rag_bitrix24.models import KnowledgeDocument, Message, User


class DatabaseTests(unittest.TestCase):
    def test_users_history_and_search(self):
        repository = KnowledgeRepository("sqlite+pysqlite:///:memory:")
        repository.upsert_user(User(42, "dev", "Alex"))
        repository.add_message(Message(42, "user", "Как работает batch?"))
        repository.add_message(Message(42, "assistant", "Batch объединяет вызовы."))
        repository.upsert_documents([KnowledgeDocument("https://example.test/batch", "Batch", "Batch объединяет вызовы REST API.")])

        self.assertEqual(len(repository.history(42)), 2)
        self.assertEqual(repository.search_documents("REST batch")[0].title, "Batch")
        self.assertEqual(repository.stats(), {"users": 1, "messages": 2, "documents": 1})
