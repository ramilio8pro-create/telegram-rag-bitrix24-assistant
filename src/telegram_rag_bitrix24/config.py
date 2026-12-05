from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - only used before dependencies are installed
    load_dotenv = None


def load_env(env_path: str | Path | None = None) -> None:
    """Load secrets and runtime settings from .env before creating Settings."""
    if load_dotenv is None:
        return
    load_dotenv(dotenv_path=env_path, override=False)


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str | None
    yandex_api_key: str | None
    yandex_folder_id: str | None
    yandex_model_uri: str | None
    database_url: str
    knowledge_path: Path
    bitrix_docs_url: str
    bitrix_max_pages: int | None
    use_selenium: bool
    admin_telegram_ids: frozenset[int]
    embedding_model: str
    log_level: str
    telegram_api_base_url: str | None = None

    @property
    def yandex_enabled(self) -> bool:
        return bool(self.yandex_api_key and self.yandex_folder_id)

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token)

    @property
    def postgres_enabled(self) -> bool:
        return self.database_url.startswith(("postgresql://", "postgresql+"))


def load_settings(root: Path | None = None) -> Settings:
    root = root or Path.cwd()
    load_env(root / ".env")
    raw_max_pages = os.getenv("BITRIX_MAX_PAGES", "0").strip()
    max_pages = int(raw_max_pages) if raw_max_pages else 0
    admin_ids = frozenset(
        int(item.strip())
        for item in os.getenv("ADMIN_TELEGRAM_IDS", "").split(",")
        if item.strip().isdigit()
    )
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        telegram_api_base_url=os.getenv("TELEGRAM_API_BASE_URL") or None,
        yandex_api_key=os.getenv("YANDEX_API_KEY") or None,
        yandex_folder_id=os.getenv("YANDEX_FOLDER_ID") or None,
        yandex_model_uri=os.getenv("YANDEX_MODEL_URI") or None,
        database_url=os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:postgres@localhost:5432/telegram_rag",
        ),
        knowledge_path=Path(os.getenv("KNOWLEDGE_PATH", str(root / "data" / "knowledge.json"))),
        bitrix_docs_url=os.getenv("BITRIX_DOCS_URL", "https://apidocs.bitrix24.ru/"),
        bitrix_max_pages=max_pages or None,
        use_selenium=os.getenv("USE_SELENIUM", "false").lower() in {"1", "true", "yes"},
        admin_telegram_ids=admin_ids,
        embedding_model=os.getenv("EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2"),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
    )
