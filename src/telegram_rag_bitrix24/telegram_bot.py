from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path

from .models import User
from .service import AssistantService
from .speech import YandexSpeechKitClient

logger = logging.getLogger(__name__)


def is_admin(telegram_id: int, admin_telegram_ids: frozenset[int]) -> bool:
    return telegram_id in admin_telegram_ids


def build_application(service: AssistantService, token: str, api_base_url: str | None = None):
    try:
        from telegram import Update
        from telegram.ext import (
            Application,
            CommandHandler,
            ContextTypes,
            MessageHandler,
            filters,
        )
    except ImportError as exc:
        raise RuntimeError("Install dependencies with: pip install -r requirements.txt") from exc

    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.effective_user or not update.message:
            return
        _register(update)
        await update.message.reply_text(
            "Привет! Я отвечаю на вопросы по API Bitrix24. Пришлите вопрос текстом или голосом. Используйте /help."
        )

    async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text("Команды: /start, /help, /sync, /stats. Обновление документации доступно администраторам.")

    async def sync(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.effective_user or not update.message:
            return
        if not is_admin(update.effective_user.id, service.settings.admin_telegram_ids):
            await update.message.reply_text("Недостаточно прав: обновление базы доступно только администраторам.")
            return
        lock = context.application.bot_data.setdefault("sync_lock", asyncio.Lock())
        if lock.locked():
            await update.message.reply_text("Обновление документации уже выполняется в фоне.")
            return
        await update.message.reply_text("Обновление документации запущено в фоне. Я сообщу о результате отдельным сообщением.")
        context.application.create_task(_run_sync(context, update.effective_chat.id, lock), update=update)

    async def _run_sync(context: ContextTypes.DEFAULT_TYPE, chat_id: int, lock: asyncio.Lock) -> None:
        async with lock:
            try:
                count = await asyncio.to_thread(service.sync_documentation)
                await context.bot.send_message(chat_id, f"Обновление завершено: проиндексировано страниц: {count}.")
            except Exception as exc:
                logger.exception("Documentation sync failed")
                await context.bot.send_message(chat_id, f"Обновление не удалось завершить: {exc}")

    async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            values = service.stats()
            await update.message.reply_text(
                f"Пользователей: {values['users']}\nСообщений: {values['messages']}\nДокументов: {values['documents']}"
            )

    async def question(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.effective_user or not update.message or not update.message.text:
            return
        _register(update)
        answer = await asyncio.to_thread(service.ask, update.effective_user.id, update.message.text)
        await update.message.reply_text(answer.text)

    async def voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.effective_user or not update.message or not update.message.voice:
            return
        _register(update)
        transcriber = context.application.bot_data.get("voice_transcriber")
        if not transcriber:
            await update.message.reply_text("Для голосовых вопросов задайте YANDEX_API_KEY; пока отправьте текст.")
            return
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "voice.ogg"
            telegram_file = await context.bot.get_file(update.message.voice.file_id)
            await telegram_file.download_to_drive(destination)
            question_text = await asyncio.to_thread(transcriber.transcribe, destination)
        answer = await asyncio.to_thread(service.ask, update.effective_user.id, question_text)
        await update.message.reply_text(answer.text)

    def _register(update: Update) -> None:
        user = update.effective_user
        if user:
            service.register_user(User(user.id, user.username, user.first_name))

    builder = Application.builder().token(token)
    if api_base_url:
        base_url = api_base_url.rstrip("/")
        builder = builder.base_url(f"{base_url}/bot").base_file_url(f"{base_url}/file/bot")
    application = builder.build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("sync", sync))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(MessageHandler(filters.VOICE, voice))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, question))
    if service.settings.yandex_api_key:
        application.bot_data["voice_transcriber"] = YandexSpeechKitClient(service.settings.yandex_api_key)
    return application
