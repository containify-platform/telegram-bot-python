"""A stand-in for Telegram's API, and notes kept in memory."""

import asyncio

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.types import BotFullInfo
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from bot.__main__ import make_app
from bot.config import Config
from bot.handlers import make_router
from bot.notes import MAX_PER_CHAT, Note

TOKEN = "123456:test-token"
SECRET = "s" * 32
ME_FLAGS = [name for name, f in BotFullInfo.model_fields.items() if f.is_required() and f.annotation is bool]


class FakeTelegram:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.refuse_token = False

    def sent(self, method: str) -> list[dict]:
        return [data for name, data in self.calls if name == method]

    async def handle(self, request: web.Request) -> web.Response:
        method = request.match_info["method"]
        data = dict(await request.post())
        self.calls.append((method, data))
        if self.refuse_token:
            return web.json_response({"ok": False, "error_code": 401, "description": "Unauthorized"}, status=401)
        result: object = True
        if method == "getMe":
            result = {"id": 123456, "is_bot": True, "first_name": "Notes", "username": "notes_bot"}
            result |= dict.fromkeys(ME_FLAGS, False)
        elif method in ("sendMessage", "editMessageText"):
            result = {"message_id": 1, "date": 0, "chat": {"id": int(data["chat_id"]), "type": "private"}}
        return web.json_response({"ok": True, "result": result})


class FakeNotes:
    def __init__(self):
        self.rows: list[tuple[int, Note]] = []
        self.next_id = 1

    async def ping(self):
        pass

    async def add(self, chat_id, text):
        if sum(c == chat_id for c, _ in self.rows) >= MAX_PER_CHAT:
            return False
        self.rows.append((chat_id, Note(self.next_id, text)))
        self.next_id += 1
        return True

    async def latest(self, chat_id, limit):
        return [n for c, n in reversed(self.rows) if c == chat_id][:limit]

    async def delete(self, chat_id, note_id):
        self.rows = [(c, n) for c, n in self.rows if not (c == chat_id and n.id == note_id)]


class Harness:
    def __init__(self, telegram, notes, bot, dispatcher, config, client, ready):
        self.telegram, self.notes, self.bot = telegram, notes, bot
        self.dispatcher, self.config, self.client, self.ready = dispatcher, config, client, ready

    async def post(self, update: dict, secret: str | None = SECRET):
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret else {}
        return await self.client.post("/telegram", json={"update_id": 1, **update}, headers=headers)

    async def say(self, text: str, chat: int = 7):
        entities = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        message = {"message_id": 1, "date": 0, "text": text, "entities": entities} | who(chat)
        return await self.post({"message": message})

    async def tap(self, data: str, chat: int = 7):
        message = {"message_id": 1, "date": 1, "text": "x"} | who(chat)
        query = {"id": "1", "chat_instance": "1", "data": data, "from": who(chat)["from"], "message": message}
        return await self.post({"callback_query": query})


def who(chat: int) -> dict:
    return {
        "chat": {"id": chat, "type": "private", "first_name": "Ada"},
        "from": {"id": chat, "is_bot": False, "first_name": "Ada"},
    }


@pytest.fixture
async def harness():
    telegram = FakeTelegram()
    api = web.Application()
    api.router.add_post("/bot{token}/{method}", telegram.handle)
    server = TestServer(api)
    await server.start_server()

    config = Config(TOKEN, "", "https://bot.example.com", SECRET, "::", 0, str(server.make_url("")).rstrip("/"))
    bot = Bot(TOKEN, session=AiohttpSession(api=TelegramAPIServer.from_base(config.api_url)))
    notes = FakeNotes()
    dispatcher = Dispatcher(notes=notes)
    dispatcher.include_router(make_router())
    ready = asyncio.Event()
    async with TestClient(TestServer(make_app(bot, dispatcher, notes, config, ready))) as client:
        yield Harness(telegram, notes, bot, dispatcher, config, client, ready)
    await bot.session.close()
    await server.close()
