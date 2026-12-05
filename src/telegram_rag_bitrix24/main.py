from __future__ import annotations

import argparse
import logging

from .config import load_settings
from .service import AssistantService


def main() -> None:
    parser = argparse.ArgumentParser(description="Telegram RAG assistant for Bitrix24 API")
    parser.add_argument("command", choices=["seed", "sync-docs", "ask", "bot", "stats"])
    parser.add_argument("question", nargs="*")
    args = parser.parse_args()
    settings = load_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    service = AssistantService(settings)

    if args.command == "seed":
        print(f"Loaded documents: {service.seed()}")
    elif args.command == "sync-docs":
        print(f"Indexed pages: {service.sync_documentation()}")
    elif args.command == "ask":
        print(service.ask(0, " ".join(args.question)).text)
    elif args.command == "stats":
        print(service.stats())
    elif args.command == "bot":
        if not settings.telegram_bot_token:
            raise SystemExit("TELEGRAM_BOT_TOKEN is not configured")
        from .telegram_bot import build_application

        application = build_application(service, settings.telegram_bot_token, settings.telegram_api_base_url)
        application.run_polling()


if __name__ == "__main__":
    main()
