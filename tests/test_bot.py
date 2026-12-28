import json

import pytest

from bot import config
from bot.__main__ import TokenRefused, register
from bot.notes import MAX_PER_CHAT

from .conftest import SECRET


async def test_updates_need_the_secret(harness):
    message = {"message": {"message_id": 1, "date": 0, "text": "/help", "chat": {"id": 7, "type": "private"}}}
    assert (await harness.post(message, secret=None)).status == 401
    assert (await harness.post(message, secret="wrong")).status == 401
    assert harness.telegram.calls == []


async def test_register_sets_the_webhook(harness):
    assert (await harness.client.get("/health")).status == 503
    await register(harness.bot, harness.dispatcher, harness.config)
    [webhook] = harness.telegram.sent("setWebhook")
    assert webhook["url"] == "https://bot.example.com/telegram"
    assert webhook["secret_token"] == SECRET
    assert "drop_pending_updates" not in webhook
    assert sorted(json.loads(webhook["allowed_updates"])) == ["callback_query", "message"]
    harness.ready.set()
    assert (await harness.client.get("/health")).status == 200


async def test_a_refused_token_stops_the_bot(harness):
    harness.telegram.refuse_token = True
    with pytest.raises(TokenRefused):
        await register(harness.bot, harness.dispatcher, harness.config)


async def test_save_show_and_delete(harness):
    await harness.say("/note buy milk")
    await harness.say("/note call Bob")
    await harness.say("/notes")
    saved, _, listed = harness.telegram.sent("sendMessage")
    assert saved["text"] == "Saved."
    assert "1. call Bob\n2. buy milk" in listed["text"]
    buttons = json.loads(listed["reply_markup"])["inline_keyboard"][0]
    assert [b["callback_data"] for b in buttons] == ["delete:2", "delete:1"]

    await harness.tap("delete:2")
    [edited] = harness.telegram.sent("editMessageText")
    assert "call Bob" not in edited["text"] and "buy milk" in edited["text"]


async def test_a_chat_cannot_delete_another_chats_note(harness):
    await harness.say("/note mine", chat=7)
    await harness.tap("delete:1", chat=8)
    assert [n.text for _, n in harness.notes.rows] == ["mine"]


async def test_note_limits(harness):
    await harness.say("/note")
    await harness.say("/note " + "x" * 501)
    for _ in range(MAX_PER_CHAT):
        await harness.notes.add(7, "x")
    await harness.say("/note one more")
    empty, too_long, full = [m["text"] for m in harness.telegram.sent("sendMessage")]
    assert "after the command" in empty
    assert "501 characters" in too_long
    assert "the most it can keep" in full


async def test_start_buttons(harness):
    await harness.say("/start")
    await harness.tap("notes")
    await harness.tap("help")
    assert len(harness.telegram.sent("answerCallbackQuery")) == 2
    assert "No notes yet" in harness.telegram.sent("sendMessage")[1]["text"]


async def test_a_failing_handler_still_answers_200(harness):
    async def broken(*_):
        raise RuntimeError("database is down")

    harness.notes.latest = broken
    assert (await harness.say("/notes")).status == 200


@pytest.mark.parametrize("token", ["", "hello"])
def test_config_needs_a_token(monkeypatch, token):
    monkeypatch.setenv("BOT_TOKEN", token)
    with pytest.raises(SystemExit, match="BotFather"):
        config.load()
