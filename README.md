# Telegram RAG Bitrix24 Assistant

Telegram-бот на Python для ответов разработчикам по официальной документации Bitrix24 REST API. Проект реализует модульную интеграцию Telegram, PostgreSQL, SQLAlchemy, парсера документации, гибридного поиска, YandexGPT и Yandex SpeechKit.

## Репозиторий

Публичный репозиторий проекта: https://github.com/ramilio8pro-create/telegram-rag-bitrix24-assistant

Видео-демонстрация: https://github.com/ramilio8pro-create/telegram-rag-bitrix24-assistant/releases/download/v0.2.1/bitrix24-rag-demo.mp4

## Возможности

- текстовые и голосовые вопросы через Telegram;
- PostgreSQL как рабочая база данных и SQLAlchemy 2 как ORM;
- пользователи, история диалогов и документы базы знаний;
- гибридный поиск: лемматизированный BM25, синонимы, cosine similarity по мультиязычным embeddings и Reciprocal Rank Fusion;
- учет предыдущих пользовательских вопросов в контексте follow-up запросов;
- ответы YandexGPT с обязательным блоком ссылок на найденные страницы;
- фоновое обновление базы знаний через `/sync`;
- `/sync` доступен только Telegram ID из `ADMIN_TELEGRAM_IDS`;
- полный обход разрешенного домена Bitrix24 по умолчанию: скрытого лимита в 20 страниц нет;
- fallback на локальный RAG, если YandexGPT недоступен.

## Требования

- Python 3.11+;
- PostgreSQL 14+;
- для JS-страниц документации опционально Chrome/Chromedriver и `USE_SELENIUM=true`;
- Telegram BotFather token;
- Yandex Cloud API key и folder ID для YandexGPT/SpeechKit.

## Установка PostgreSQL на Windows

Установите PostgreSQL и pgAdmin с официальной страницы: https://www.postgresql.org/download/windows/.

Создайте базу данных `telegram_rag`, затем скопируйте `.env.example` в `.env` и заполните `DATABASE_URL`.

Для быстрого локального PostgreSQL также можно использовать `docker compose up -d postgres`. Файл `docker-compose.yml` создает базу `telegram_rag` с пользователем `postgres` и паролем `postgres`, соответствующими примеру в `.env.example`.

## Установка проекта

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Или в режиме разработки:

```powershell
pip install -e ".[dev]"
```

## Конфигурация `.env`

Секреты не хранятся в исходниках. Программа вызывает `load_env()` из `config.py`, который загружает `.env` до создания настроек.

| Поле | Обязательность | Назначение | Пример |
|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | для Telegram | Токен бота из BotFather | `123456:AA...` |
| `TELEGRAM_API_BASE_URL` | обход сетевых ограничений Telegram Bot API | URL прокси Worker без `/bot`, например `https://telegram-bot-proxy.hajsnejndnd.workers.dev` | пусто |
| `YANDEX_API_KEY` | для YandexGPT/голоса | API-ключ Yandex Cloud | `AQVN...` |
| `YANDEX_FOLDER_ID` | для YandexGPT | Идентификатор каталога Yandex Cloud | `b1g...` |
| `YANDEX_MODEL_URI` | нет | URI модели; по умолчанию YandexGPT latest | `gpt://b1g.../yandexgpt/latest` |
| `DATABASE_URL` | да | PostgreSQL URL для SQLAlchemy | `postgresql+psycopg://postgres:postgres@localhost:5432/telegram_rag` |
| `KNOWLEDGE_PATH` | да | Seed-файл базы знаний | `data/knowledge.json` |
| `BITRIX_DOCS_URL` | да | Корень официальной документации | `https://apidocs.bitrix24.ru/` |
| `BITRIX_MAX_PAGES` | нет | Явный лимит только для теста; `0` означает весь домен | `0` |
| `USE_SELENIUM` | нет | Включает браузерный парсер динамических страниц | `false` |
| `ADMIN_TELEGRAM_IDS` | для `/sync` | Telegram ID администраторов через запятую | `123456789,987654321` |
| `EMBEDDING_MODEL` | нет | Мультиязычная Sentence Transformers модель | `paraphrase-multilingual-MiniLM-L12-v2` |
| `LOG_LEVEL` | нет | Уровень логирования | `INFO` |

Пример заполнения:

```env
TELEGRAM_BOT_TOKEN=123456:AA_REPLACE_ME
YANDEX_API_KEY=AQVN_REPLACE_ME
YANDEX_FOLDER_ID=b1gREPLACE_ME
YANDEX_MODEL_URI=
DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/telegram_rag
KNOWLEDGE_PATH=data/knowledge.json
BITRIX_DOCS_URL=https://apidocs.bitrix24.ru/
BITRIX_MAX_PAGES=0
USE_SELENIUM=false
ADMIN_TELEGRAM_IDS=123456789
EMBEDDING_MODEL=paraphrase-multilingual-MiniLM-L12-v2
LOG_LEVEL=INFO
```

## Запуск

Инициализация seed-документов:

```powershell
python -m telegram_rag_bitrix24.main seed
```

Полная синхронизация всей документации разрешенного домена:

```powershell
python -m telegram_rag_bitrix24.main sync-docs
```

Локальная проверка ответа:

```powershell
python -m telegram_rag_bitrix24.main ask "Как создать лид в CRM?"
python -m telegram_rag_bitrix24.main stats
```

Запуск Telegram:

```powershell
python -m telegram_rag_bitrix24.main bot
```

Команда `/sync` не блокирует обработку вопросов: она создает фоновую задачу, доступную только администраторам, и присылает уведомление после завершения.

## Гибридный поиск

1. Вопрос и до трех предыдущих пользовательских вопросов объединяются в контекст.
2. Текст нормализуется: русские слова лемматизируются через `pymorphy3`, добавляются доменные синонимы (`webhook`/`вебхук`, `параметр`/`поле`, `REST`/`API`).
3. BM25 рассчитывает lexical score по совпадениям.
4. Sentence Transformers строит embedding вопроса и документов, после чего считается cosine score.
5. Два ранжирования объединяются алгоритмом Reciprocal Rank Fusion.

Embeddings сохраняются в PostgreSQL через SQLAlchemy JSON-поле. Это собственный вариант векторного хранилища без обязательного расширения pgvector. Для production можно заменить поле на pgvector без изменения интерфейса `HybridSearcher`.

## Структура

```text
src/telegram_rag_bitrix24/
  assistant.py       # RAG, YandexGPT и ссылки источников
  config.py          # load_env() и настройки
  database.py        # SQLAlchemy models и PostgreSQL repository
  documentation.py   # полный HTTP/Selenium crawl Bitrix24
  models.py          # доменные модели
  search.py          # леммы, синонимы, BM25, cosine, RRF
  service.py         # общий orchestration/use case
  speech.py          # Yandex SpeechKit
  telegram_bot.py    # Telegram handlers и background sync
  main.py            # CLI
data/knowledge.json  # стартовая база знаний
tests/               # автоматические проверки
docs/                # материалы демонстрации
```

## Тестирование

```powershell
python -m pytest -q
python -m ruff check src tests
```

Тесты используют in-memory SQLite только для изоляции unit-тестов. Рабочая конфигурация приложения и миграция таблиц рассчитаны на PostgreSQL через SQLAlchemy.

## Безопасность и Git

`.env`, базы данных, кэши Python, виртуальные окружения и записи видео исключены из Git через `.gitignore`. В репозиторий нельзя добавлять реальные Telegram/Yandex ключи.
