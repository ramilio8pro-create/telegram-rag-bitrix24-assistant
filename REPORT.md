# Отчет по доработкам проекта

## Тема

Telegram RAG-бот на базе Yandex Assistant/YandexGPT для ответов разработчикам по документации API Bitrix24.

## Выполненные требования наставника

| Требование | Реализация | Проверка |
|---|---|---|
| Публичный GitHub/GitLab репозиторий | Проект опубликован: https://github.com/ramilio8pro-create/telegram-rag-bitrix24-assistant. Репозиторий содержит исходный код, `requirements.txt`, `.env.example`, README и тесты. | Открыть ссылку и запустить команды из README. |
| Видео-демонстрация | Видео опубликовано в GitHub Release: https://github.com/ramilio8pro-create/telegram-rag-bitrix24-assistant/releases/download/v0.2.1/bitrix24-rag-demo.mp4. Сценарий демонстрации описан в `docs/demo_script.md`. | Показать запуск, вопрос, follow-up, ссылки, `/stats` и admin `/sync`. |
| Гибридный поиск | `search.py`: BM25 по леммам и синонимам, cosine similarity по embeddings, объединение ранжирований через RRF. | `tests/test_assistant.py` проверяет релевантный follow-up поиск. |
| PostgreSQL + SQLAlchemy | `database.py`: SQLAlchemy 2 models и repository. Рабочий `DATABASE_URL` по умолчанию использует PostgreSQL + psycopg. | `DATABASE_URL` задается в `.env`; таблицы создаются автоматически. |
| Секреты через `.env` и `load_env()` | `config.py` содержит явную функцию `load_env()`, все токены и URL подключения читаются из окружения. | В архиве есть только `.env.example` без секретов. |
| Фоновое обновление и admin-only | `telegram_bot.py`: `/sync` проверяет `ADMIN_TELEGRAM_IDS`, запускает `asyncio.to_thread` через `Application.create_task`, уведомляет о результате. | Пользователь не из списка получает отказ. |
| Ссылки в ответах | `assistant.py` добавляет блок `Источники` со всеми URL найденных документов для локального и YandexGPT ответов. | Unit-тесты проверяют наличие URL. |
| Контекст предыдущих вопросов | `service.py` получает историю до записи нового сообщения; `search.py` добавляет последние три пользовательских вопроса к текущему и ищет по объединенному контексту. | `test_follow_up_uses_previous_user_question`. |
| Вся документация | `documentation.py` обходит очередь ссылок всего разрешенного домена. `BITRIX_MAX_PAGES=0` означает отсутствие лимита; положительное число оставлено только для controlled test run. | `test_default_crawl_has_no_hidden_page_limit`. |

## Архитектура

```text
Telegram / CLI
      |
      v
AssistantService
   |       |        |             |
   v       v        v             v
SQLAlchemy PostgreSQL  HybridSearcher  YandexGPT/SpeechKit
                         |
                   BM25 + cosine + RRF
                         ^
                         |
              DocumentationCrawler -> Bitrix24 docs
```

## Гибридный поиск

BM25 и cosine similarity являются независимыми поисками с разными шкалами score. Для объединения используется Reciprocal Rank Fusion: документ получает вклад `1 / (k + rank)` от каждого поискового списка, где `k=60`. Вопрос расширяется предыдущими пользовательскими вопросами. Для русского языка применяется лемматизация, а словарь доменных синонимов связывает варианты REST/API, webhook/вебхук, параметр/поле и другие термы.

Основной embedding-провайдер — `paraphrase-multilingual-MiniLM-L12-v2` через Sentence Transformers. Embeddings сохраняются в PostgreSQL JSON-поле и сравниваются по cosine similarity. Это собственное векторное хранилище проекта; PostgreSQL остается единой базой данных.

## Структура сдаваемого проекта

- `src/` — исходный код;
- `tests/` — автоматические тесты;
- `data/knowledge.json` — стартовая база знаний;
- `requirements.txt` и `pyproject.toml` — зависимости;
- `.env.example` — список всех переменных окружения и пример;
- `README.md` — установка, запуск и описание архитектуры;
- `REPORT.md` — соответствие требованиям;
- `docs/demo_script.md` — сценарий видео демонстрации;
- GitHub Release asset `bitrix24-rag-demo.mp4` — итоговая видеозапись.

## Результаты тестирования

```text
pytest: 8 passed
ruff: All checks passed
```

Рабочая база данных проекта — PostgreSQL. Unit-тесты используют in-memory SQLite только как тестовый диалект SQLAlchemy, чтобы проверки запускались без внешнего сервера.
