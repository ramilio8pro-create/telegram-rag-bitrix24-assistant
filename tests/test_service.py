import unittest
from pathlib import Path

from telegram_rag_bitrix24.config import Settings
from telegram_rag_bitrix24.service import AssistantService


class ServiceTests(unittest.TestCase):
    def test_end_to_end_question_is_saved(self):
        root = Path("data")
        knowledge = root / "test_knowledge.json"
        knowledge.write_text('[{"url":"https://example.test","title":"REST","content":"REST API returns JSON.","source":"test"}]', encoding="utf-8")
        try:
            settings = Settings(
                telegram_bot_token=None,
                yandex_api_key=None,
                yandex_folder_id=None,
                yandex_model_uri=None,
                database_url="sqlite+pysqlite:///:memory:",
                knowledge_path=knowledge,
                bitrix_docs_url="https://example.test",
                bitrix_max_pages=1,
                use_selenium=False,
                admin_telegram_ids=frozenset(),
                embedding_model="test-model",
                log_level="INFO",
            )
            service = AssistantService(settings)
            answer = service.ask(7, "What is REST API?")
            self.assertIn("REST API returns JSON", answer.text)
            self.assertIn("https://example.test", answer.text)
            self.assertEqual(service.stats()["messages"], 2)
        finally:
            knowledge.unlink(missing_ok=True)
