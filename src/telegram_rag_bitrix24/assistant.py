from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from urllib.error import URLError
from urllib.request import Request, urlopen

from .database import KnowledgeRepository
from .models import Message, SearchResult

logger = logging.getLogger(__name__)
BITRIX_DOCS_ROOT = "https://apidocs.bitrix24.ru/"


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[str]
    provider: str


class LocalRagAssistant:
    def __init__(self, repository: KnowledgeRepository):
        self.repository = repository

    def retrieve(self, question: str, history: list[Message] | None = None, limit: int = 4) -> list[SearchResult]:
        return self.repository.search_documents(question, history or [], limit=limit)

    def answer(self, question: str, history: list[Message] | None = None) -> Answer:
        results = self.retrieve(question, history)
        if not results:
            return Answer(
                f"Не нашёл подходящий фрагмент в базе знаний. Уточните метод или откройте документацию: {BITRIX_DOCS_ROOT}",
                [BITRIX_DOCS_ROOT],
                "local-rag",
            )
        best = results[0]
        excerpt = _excerpt(best.content, question)
        text = f"{excerpt}\n\n{format_sources(results)}"
        return Answer(text, [item.url for item in results], "local-rag")


class YandexGptClient:
    """HTTP adapter for YandexGPT Foundation Models API."""

    endpoint = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"

    def __init__(self, api_key: str, folder_id: str, model_uri: str | None = None, timeout: int = 30):
        self.api_key = api_key
        self.folder_id = folder_id
        self.model_uri = model_uri or f"gpt://{folder_id}/yandexgpt/latest"
        self.timeout = timeout

    def answer(self, question: str, context: str, history: list[Message] | None = None) -> str:
        history_text = "\n".join(f"{message.role}: {message.content}" for message in (history or [])[-6:])
        prompt = (
            "Ты технический ассистент по API Bitrix24. Отвечай на русском кратко и точно. "
            "Используй только контекст ниже. Если данных недостаточно, скажи об этом и укажи, "
            "какой метод или параметр нужно уточнить. Не придумывай ссылки.\n\n"
            f"КОНТЕКСТ:\n{context}\n\nИСТОРИЯ ДИАЛОГА:\n{history_text}\n\nВОПРОС:\n{question}"
        )
        payload = {
            "modelUri": self.model_uri,
            "completionOptions": {"stream": False, "temperature": 0.2, "maxTokens": 700},
            "messages": [{"role": "user", "text": prompt}],
        }
        request = Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Api-Key {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        alternatives = data.get("result", {}).get("alternatives", [])
        if not alternatives:
            raise RuntimeError("YandexGPT returned no alternatives")
        text = alternatives[0].get("message", {}).get("text", "").strip()
        if not text:
            raise RuntimeError("YandexGPT returned an empty answer")
        return text


class Assistant:
    def __init__(self, repository: KnowledgeRepository, yandex: YandexGptClient | None = None):
        self.repository = repository
        self.local = LocalRagAssistant(repository)
        self.yandex = yandex

    def answer(self, question: str, history: list[Message] | None = None) -> Answer:
        history = history or []
        results = self.local.retrieve(question, history)
        if not results:
            return self.local.answer(question, history)
        if self.yandex:
            context = "\n\n".join(f"[{item.title}] {item.content[:4000]}\nURL: {item.url}" for item in results)
            try:
                generated = self.yandex.answer(question, context, history)
                text = f"{generated}\n\n{format_sources(results)}"
                return Answer(text, [item.url for item in results], "yandexgpt")
            except (OSError, URLError, RuntimeError, ValueError) as exc:
                logger.warning("YandexGPT unavailable, using local answer: %s", exc)
        return self.local.answer(question, history)


def format_sources(results: list[SearchResult]) -> str:
    unique_urls = list(dict.fromkeys(result.url for result in results))
    return "Источники:\n" + "\n".join(f"- {url}" for url in unique_urls)


def _excerpt(content: str, question: str, max_chars: int = 850) -> str:
    words = re.findall(r"\w{3,}", question.lower(), flags=re.UNICODE)
    sentences = [sentence.strip() for sentence in content.replace("!", ".").replace("?", ".").split(".") if sentence.strip()]
    ranked = sorted(sentences, key=lambda sentence: sum(sentence.lower().count(word) for word in words), reverse=True)
    excerpt = ". ".join(ranked[:3]).strip()
    if not excerpt:
        excerpt = content[:max_chars]
    return excerpt[:max_chars].rstrip(" .") + "."
