# Telegram bot starter (Python)

[![Deploy on Containify](https://containify.cloud/deploy-button.svg)](https://containify.cloud/templates/telegram-bot-python)

A Telegram bot in Python 3.14 with [aiogram](https://aiogram.dev) and Postgres, ready to deploy on [Containify](https://containify.cloud). It keeps notes for each chat:

- `/start` says hello, with inline buttons
- `/note buy milk` saves a note (up to 500 characters, 100 notes per chat)
- `/notes` shows the latest 10, with a button to delete each
- `/help` lists the commands

Telegram sends it updates over a webhook, so it can sleep when nobody is writing to it.

## Files

- `bot/handlers.py`: the commands and buttons. Start here.
- `bot/notes.py`: the notes table and its queries
- `bot/__main__.py`: the web server, the webhook and shutdown
- `bot/config.py`: the settings below

## Settings

| Variable | What it is |
| --- | --- |
| `BOT_TOKEN` | The token [@BotFather](https://t.me/BotFather) gives you for `/newbot` |
| `DATABASE_URL` | A Postgres connection string |
| `WEBHOOK_SECRET` | 16 to 256 letters, digits, `-` or `_`. Telegram sends it with every update, and requests without it are refused |
| `PUBLIC_URL` | The bot's `https://` address. `CONTAINIFY_PUBLIC_URL` when unset; with neither, the bot polls instead |
| `TELEGRAM_API_URL` | Your own Bot API server, if you run one. `https://api.telegram.org` when unset |

## Run locally

You need [uv](https://docs.astral.sh/uv/) and Postgres. Use a separate bot for development: without a public URL this one polls, which removes the bot's webhook.

```bash
export BOT_TOKEN=... DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres
uv run python -m bot
uv run pytest   # needs neither Telegram nor Postgres
```

## Deploy on Containify

Deploy the **Telegram bot starter (Python)** template from the catalogue. It asks for the bot's token, generates the webhook secret and the database password, and adds:

- **Bot**: this repository, built with its Dockerfile, on a public HTTPS endpoint with `/health` as its health check. It sleeps after 15 minutes without updates.
- **Bot DB**: Postgres 17 on a volume, reachable only over the private network.

To make it yours, fork this repository, point the Bot app's source at your fork, and edit `bot/handlers.py`.

## Notes

- The webhook is set on every start and never deleted. While the app sleeps, Telegram's next request to it is what wakes it.
- On `SIGTERM` updates being handled finish first. Telegram tries again when it can't deliver an update, so messages sent during a deploy arrive after it.
- A handler that fails logs the error and still answers `200`, since Telegram would otherwise send the same update again and again.

## License

MIT

---

Made by [Containify](https://containify.cloud): deploy apps, databases and workers from a Git repo or an image, with per-second billing. [Docs](https://containify.cloud/docs) · [Templates](https://containify.cloud/templates)
