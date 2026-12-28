"""What the bot does. Add your own commands here."""

import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from .notes import MAX_PER_CHAT, Notes

MAX_NOTE = 500
SHOWN = 10

COMMANDS = [
    BotCommand(command="note", description="Save a note: /note buy milk"),
    BotCommand(command="notes", description="Show your latest notes"),
    BotCommand(command="help", description="What this bot can do"),
]

HELP = "/note <text> saves a note\n/notes shows the latest ones, with a button to delete each\n/help shows this"

log = logging.getLogger("bot")


def button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


async def notes_page(notes: Notes, chat_id: int) -> tuple[str, InlineKeyboardMarkup | None]:
    latest = await notes.latest(chat_id, SHOWN)
    if not latest:
        return "No notes yet. Save one with /note buy milk", None
    lines = [f"{i}. {n.text if len(n.text) <= 200 else n.text[:199] + '…'}" for i, n in enumerate(latest, 1)]
    delete = [button(f"Delete {i}", f"delete:{n.id}") for i, n in enumerate(latest, 1)]
    rows = [delete[i : i + 3] for i in range(0, len(delete), 3)]
    return "Latest notes:\n\n" + "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def on_start(message: Message) -> None:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[button("Show notes", "notes"), button("Help", "help")]])
    await message.answer("Hello! I keep notes for this chat.\n\n" + HELP, reply_markup=keyboard)


async def on_help(message: Message) -> None:
    await message.answer(HELP)


async def on_note(message: Message, command: CommandObject, notes: Notes) -> None:
    text = (command.args or "").strip()
    if not text:
        await message.answer("Write the note after the command: /note buy milk")
    elif len(text) > MAX_NOTE:
        await message.answer(f"That's {len(text)} characters. A note can have up to {MAX_NOTE}.")
    elif await notes.add(message.chat.id, text):
        await message.answer(
            "Saved.", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button("Show notes", "notes")]])
        )
    else:
        await message.answer(f"This chat has {MAX_PER_CHAT} notes, the most it can keep. Delete some with /notes.")


async def on_notes(message: Message, notes: Notes) -> None:
    text, keyboard = await notes_page(notes, message.chat.id)
    await message.answer(text, reply_markup=keyboard)


async def on_notes_button(query: CallbackQuery, notes: Notes) -> None:
    await query.answer()
    if query.message:
        text, keyboard = await notes_page(notes, query.message.chat.id)
        await query.message.answer(text, reply_markup=keyboard)


async def on_help_button(query: CallbackQuery) -> None:
    await query.answer()
    if query.message:
        await query.message.answer(HELP)


async def on_delete_button(query: CallbackQuery, notes: Notes) -> None:
    if not query.message:  # too old for Telegram to say which chat it was in
        await query.answer("Send /notes again.")
        return
    await notes.delete(query.message.chat.id, int(query.data.split(":")[1]))
    await query.answer("Deleted")
    text, keyboard = await notes_page(notes, query.message.chat.id)
    try:
        await query.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest as e:
        if "message is not modified" not in e.message:  # a second tap on the same button
            raise


async def on_error(event: ErrorEvent) -> None:
    # Answer Telegram with 200 anyway: an error status makes it send the same
    # update again and again.
    log.error("update %s failed", event.update.update_id, exc_info=event.exception)


def make_router() -> Router:
    router = Router()
    router.message.register(on_start, CommandStart())
    router.message.register(on_help, Command("help"))
    router.message.register(on_note, Command("note"))
    router.message.register(on_notes, Command("notes"))
    router.callback_query.register(on_notes_button, F.data == "notes")
    router.callback_query.register(on_help_button, F.data == "help")
    router.callback_query.register(on_delete_button, F.data.regexp(r"^delete:\d+$"))
    router.error.register(on_error)
    return router
