"""Settings, all from environment variables."""

import os
import re
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    bot_token: str
    database_url: str
    public_url: str | None
    webhook_secret: str | None
    host: str
    port: int
    api_url: str


def fail(message: str) -> None:
    sys.exit(f"error: {message}")


def load() -> Config:
    env = os.environ
    token = env.get("BOT_TOKEN", "").strip()
    if not token:
        fail("BOT_TOKEN isn't set. Create a bot with @BotFather on Telegram and set the token it gives you.")
    if not re.fullmatch(r"\d+:[\w-]+", token):
        fail("BOT_TOKEN doesn't look like a bot token (123456789:AAE...). Copy it again from @BotFather.")

    database_url = env.get("DATABASE_URL", "")
    if not database_url:
        fail("DATABASE_URL isn't set. Set it to a Postgres connection string.")

    # Containify sets CONTAINIFY_PUBLIC_URL on any app with an HTTP endpoint.
    public_url = (env.get("PUBLIC_URL") or env.get("CONTAINIFY_PUBLIC_URL") or "").rstrip("/") or None
    secret = env.get("WEBHOOK_SECRET") or None
    if public_url and not re.fullmatch(r"[\w-]{16,256}", secret or ""):
        fail("WEBHOOK_SECRET must be 16 to 256 letters, digits, - or _. Generate one with: openssl rand -hex 32")

    return Config(
        bot_token=token,
        database_url=database_url,
        public_url=public_url,
        webhook_secret=secret,
        host=env.get("HOST", "::"),
        port=int(env.get("PORT", "3000")),
        api_url=(env.get("TELEGRAM_API_URL") or "https://api.telegram.org").rstrip("/"),
    )
