"""Notes in Postgres. A note belongs to the chat it was written in."""

from dataclasses import dataclass

import asyncpg

MAX_PER_CHAT = 100

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_id bigint NOT NULL,
    text text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS notes_chat_id ON notes (chat_id, id);
"""


@dataclass(frozen=True)
class Note:
    id: int
    text: str


class Notes:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool

    async def create_table(self) -> None:
        await self.pool.execute(SCHEMA)

    async def ping(self) -> None:
        await self.pool.execute("SELECT 1", timeout=3)

    async def add(self, chat_id: int, text: str) -> bool:
        """Save a note. False if the chat already has as many as it may keep."""
        if await self.pool.fetchval("SELECT count(*) FROM notes WHERE chat_id = $1", chat_id) >= MAX_PER_CHAT:
            return False
        await self.pool.execute("INSERT INTO notes (chat_id, text) VALUES ($1, $2)", chat_id, text)
        return True

    async def latest(self, chat_id: int, limit: int) -> list[Note]:
        rows = await self.pool.fetch(
            "SELECT id, text FROM notes WHERE chat_id = $1 ORDER BY id DESC LIMIT $2", chat_id, limit
        )
        return [Note(r["id"], r["text"]) for r in rows]

    async def delete(self, chat_id: int, note_id: int) -> None:
        # chat_id too: a button's data comes from the client.
        await self.pool.execute("DELETE FROM notes WHERE chat_id = $1 AND id = $2", chat_id, note_id)
