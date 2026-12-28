"""Starts the bot: a web server Telegram sends updates to, or polling when there's no public URL."""

import asyncio
import logging
import signal
import sys

import asyncpg
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.webhook.aiohttp_server import SimpleRequestHandler
from aiohttp import web

from .config import Config, load
from .handlers import COMMANDS, make_router
from .notes import Notes

WEBHOOK_PATH = "/telegram"

log = logging.getLogger("bot")


class TokenRefused(Exception):
    pass


async def connect_database(url: str) -> asyncpg.Pool:
    """Postgres may still be starting on the first deploy, so keep trying."""
    while True:
        try:
            return await asyncpg.create_pool(url, min_size=1, max_size=5, command_timeout=10)
        except (OSError, TimeoutError, asyncpg.PostgresError) as e:
            log.warning("can't connect to Postgres (%s), trying again in 2 s", e)
            await asyncio.sleep(2)


async def register(bot: Bot, dispatcher: Dispatcher, config: Config) -> None:
    """Check the token, then point Telegram at this app (or, for polling, away from it)."""
    delay = 1
    while True:
        try:
            me = await bot.me()
            if config.public_url:
                # The webhook is set on every start and never deleted: while the app
                # sleeps, it's what lets Telegram's next request wake it.
                await bot.set_webhook(
                    config.public_url + WEBHOOK_PATH,
                    secret_token=config.webhook_secret,
                    allowed_updates=dispatcher.resolve_used_update_types(),
                    max_connections=20,
                )
            else:
                await bot.delete_webhook()
            await bot.set_my_commands(COMMANDS)
            log.info("running as @%s", me.username)
            return
        except (TelegramUnauthorizedError, TelegramNotFound):
            raise TokenRefused from None
        except TelegramRetryAfter as e:
            delay = e.retry_after
        except TelegramAPIError as e:
            log.warning("can't register with Telegram yet (%s)", e.message)
        log.info("trying again in %s s", delay)
        await asyncio.sleep(delay)
        delay = min(delay * 2, 30)


def make_app(bot: Bot, dispatcher: Dispatcher, notes: Notes, config: Config, ready: asyncio.Event) -> web.Application:
    app = web.Application()

    async def health(_: web.Request) -> web.Response:
        if not ready.is_set():
            return web.Response(status=503, text="not registered with Telegram yet")
        try:
            await notes.ping()
        except Exception:
            return web.Response(status=503, text="can't reach Postgres")
        return web.Response(text="ok")

    app.router.add_get("/health", health)
    if config.public_url:
        # Refuses requests without the secret token. Handles each update before
        # answering, so one cut off by a crash is sent again. (Its own register()
        # would close the bot's session on shutdown, under updates still being handled.)
        webhook = SimpleRequestHandler(
            dispatcher, bot, handle_in_background=False, secret_token=config.webhook_secret
        )
        app.router.add_post(WEBHOOK_PATH, webhook.handle)
    return app


async def main() -> int:
    config = load()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)

    session = AiohttpSession(api=TelegramAPIServer.from_base(config.api_url), timeout=30)
    bot = Bot(config.bot_token, session=session)
    dispatcher = Dispatcher()
    dispatcher.include_router(make_router())

    async def run() -> None:
        pool = await connect_database(config.database_url)
        notes = Notes(pool)
        await notes.create_table()
        dispatcher["notes"] = notes

        ready = asyncio.Event()
        runner = web.AppRunner(make_app(bot, dispatcher, notes, config, ready), access_log=None, shutdown_timeout=20)
        await runner.setup()
        try:
            await web.TCPSite(runner, config.host, config.port).start()
            log.info("listening on port %s", config.port)
            await register(bot, dispatcher, config)
            ready.set()
            if config.public_url:
                await asyncio.Event().wait()
            else:
                log.info("no public URL, so polling for updates")
                await dispatcher.start_polling(bot, handle_signals=False)
        finally:
            await runner.cleanup()  # lets updates being handled finish
            try:
                await asyncio.wait_for(pool.close(), 3)
            except (TimeoutError, OSError, asyncpg.PostgresError):
                pool.terminate()

    task = asyncio.create_task(run())
    stopping = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait({task, stopping}, return_when=asyncio.FIRST_COMPLETED)
        if not task.done():
            log.info("stopping")
            task.cancel()
        await task
    except asyncio.CancelledError:
        pass
    except TokenRefused:
        log.error("Telegram refused BOT_TOKEN. Copy the token again from @BotFather, or make a new one with /token.")
        return 1
    finally:
        stopping.cancel()
        await bot.session.close()
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    sys.exit(asyncio.run(main()))
