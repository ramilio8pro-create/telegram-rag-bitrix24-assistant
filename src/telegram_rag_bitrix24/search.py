from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from collections.abc import Iterable

from .models import KnowledgeDocument, Message, SearchResult

SYNONYMS: dict[str, set[str]] = {
    "rest": {"rest", "api", "апи"},
    "api": {"api", "rest", "апи"},
    "webhook": {"webhook", "вебхук"},
    "вебхук": {"webhook", "вебхук"},
    "лид": {"лид", "lead"},
    "lead": {"лид", "lead"},
    "сделка": {"сделка", "deal"},
    "deal": {"сделка", "deal"},
    "задача": {"задача", "task"},
    "task": {"задача", "task"},
    "пользователь": {"пользователь", "user"},
    "user": {"пользователь", "user"},
    "авторизация": {"авторизация", "oauth", "токен", "ключ"},
    "oauth": {"авторизация", "oauth", "токен", "ключ"},
    "параметр": {"параметр", "поле", "аргумент"},
    "поле": {"параметр", "поле", "аргумент"},
    "лимит": {"лимит", "ограничение", "rate", "limit"},
    "ограничение": {"лимит", "ограничение", "rate", "limit"},
}


class EmbeddingProvider:
    """Sentence-transformers provider with a deterministic offline fallback."""

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2", dimensions: int = 384):
        self.model_name = model_name
        self.dimensions = dimensions
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return self._model
        try:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        except (ImportError, OSError, RuntimeError, ValueError):
            self._model = False
        return self._model

    def encode(self, text: str) -> list[float]:
        model = self._load_model()
        if model is not False and model is not None:
            return [float(value) for value in model.encode(text, normalize_embeddings=True).tolist()]
        return self._hash_embedding(text)

    def _hash_embedding(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        terms = tokenize(text, lemmatize=False)
        for term in terms:
            digest = hashlib.sha256(term.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            vector[index] += 1.0 if digest[4] % 2 else -1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


def _lemmatizer():
    try:
        import pymorphy3

        return pymorphy3.MorphAnalyzer()
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


_MORPH = None


def tokenize(text: str, *, lemmatize: bool = True) -> list[str]:
    global _MORPH
    raw_terms = re.findall(r"[\w-]{2,}", text.lower(), flags=re.UNICODE)
    if not lemmatize:
        return raw_terms
    if _MORPH is None:
        _MORPH = _lemmatizer()
    terms: list[str] = []
    for term in raw_terms:
        lemma = term
        if _MORPH is not None and re.search(r"[а-яё]", term):
            lemma = _MORPH.parse(term)[0].normal_form
        terms.append(lemma)
        terms.extend(SYNONYMS.get(lemma, set()))
    return terms


def build_context_query(question: str, history: Iterable[Message]) -> str:
    previous = [message.content for message in history if message.role == "user"][-3:]
    return " ".join([*previous, question]).strip()


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(sum(value * value for value in right))
    if denominator == 0:
        return 0.0
    return sum(a * b for a, b in zip(left, right)) / denominator


def bm25_score(query_terms: list[str], document_terms: list[str], average_length: float, k1: float = 1.5, b: float = 0.75) -> float:
    if not query_terms or not document_terms:
        return 0.0
    query_counts = Counter(query_terms)
    document_counts = Counter(document_terms)
    score = 0.0
    for term, query_count in query_counts.items():
        frequency = document_counts.get(term, 0)
        if not frequency:
            continue
        inverse_frequency = math.log(1 + (len(document_terms) + 1) / (1 + frequency))
        length_factor = 1 - b + b * len(document_terms) / max(average_length, 1)
        score += inverse_frequency * ((frequency * (k1 + 1)) / (frequency + k1 * length_factor)) * query_count
    return score


class HybridSearcher:
    def __init__(self, embedding_provider: EmbeddingProvider | None = None, rrf_k: int = 60):
        self.embedding_provider = embedding_provider or EmbeddingProvider()
        self.rrf_k = rrf_k

    def search(self, documents: list[KnowledgeDocument], question: str, history: list[Message], limit: int = 4) -> list[SearchResult]:
        if not documents:
            return []
        context_query = build_context_query(question, history)
        query_terms = tokenize(context_query)
        tokenized_documents = [tokenize(f"{document.title} {document.content}") for document in documents]
        average_length = sum(len(tokens) for tokens in tokenized_documents) / len(tokenized_documents)
        lexical_scores = {
            document.url: bm25_score(query_terms, tokens, average_length)
            for document, tokens in zip(documents, tokenized_documents)
        }
        lexical_ranking = [url for url, score in sorted(lexical_scores.items(), key=lambda item: item[1], reverse=True) if score > 0]

        query_vector = self.embedding_provider.encode(context_query)
        semantic_scores = {
            document.url: cosine_similarity(query_vector, document.embedding or self.embedding_provider.encode(document.content))
            for document in documents
        }
        semantic_ranking = [url for url, _ in sorted(semantic_scores.items(), key=lambda item: item[1], reverse=True)]
        lexical_rank = {url: rank for rank, url in enumerate(lexical_ranking, start=1)}
        semantic_rank = {url: rank for rank, url in enumerate(semantic_ranking, start=1)}

        results: list[SearchResult] = []
        for document in documents:
            rrf = 0.0
            if document.url in lexical_rank:
                rrf += 1 / (self.rrf_k + lexical_rank[document.url])
            if document.url in semantic_rank:
                rrf += 1 / (self.rrf_k + semantic_rank[document.url])
            results.append(
                SearchResult(
                    url=document.url,
                    title=document.title,
                    content=document.content,
                    lexical_score=lexical_scores[document.url],
                    semantic_score=semantic_scores[document.url],
                    rrf_score=rrf,
                )
            )
        return sorted(results, key=lambda item: (-item.rrf_score, -item.semantic_score, -item.lexical_score))[:limit]
