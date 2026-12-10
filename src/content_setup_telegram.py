"""One-time Telegram setup: find your chat ID and save both secrets the content job needs.

    python src/content_setup_telegram.py

Before running it: make the bot with @BotFather (docs/social/SETUP.md, step 1), open
your new bot, press Start and send it any message. Then this script:
  1. asks for the bot token (hidden as you type);
  2. checks it with Telegram (getMe) and prints the bot's username;
  3. reads the bot's recent messages (getUpdates) to find your chat ID;
  4. saves TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID with `gh secret set` (needs `gh auth login`);
  5. sends you a test message, so you see it works.

The token goes straight from your keyboard to Telegram and GitHub: nothing is printed
or written to disk.
"""
from __future__ import annotations

import getpass
import subprocess
import sys

import requests


def pick_chat(updates: dict) -> tuple[int, str]:
    """(chat id, first name) of the newest private chat with the bot, from a getUpdates reply.
    Private only: if the bot was added to a group, posts must still go to you alone."""
    for update in reversed(updates.get("result", [])):
        chat = (update.get("message") or update.get("edited_message") or {}).get("chat", {})
        if chat.get("type") == "private":
            return int(chat["id"]), chat.get("first_name", "")
    raise SystemExit("No message to the bot yet. Open your bot in Telegram, press Start, send it "
                     "any message, then run this again.")


def call(token: str, method: str, **data) -> dict:
    r = requests.post(f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=30)
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not body.get("ok"):
        raise SystemExit(f"Telegram said no ({r.status_code}): {body.get('description', 'check the token')}")
    return body


def main() -> None:
    token = getpass.getpass("Bot token from @BotFather (hidden): ").strip()
    bot = call(token, "getMe")["result"]
    print(f"Bot: @{bot.get('username')}")
    chat_id, name = pick_chat(call(token, "getUpdates"))
    print(f"Your chat: {name or 'found'}")
    for secret, value in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", str(chat_id))):
        subprocess.run(["gh", "secret", "set", secret], input=value, text=True, check=True)
    call(token, "sendMessage", chat_id=chat_id,
         text="FPL Engine is connected. TikTok posts will arrive here, with the caption ready to paste.")
    print("Saved TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID as GitHub secrets, and sent you a test message.")


if __name__ == "__main__":
    sys.exit(main())
