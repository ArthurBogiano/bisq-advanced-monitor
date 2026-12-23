"""One-time local setup for a new bot. Only display groups that sent /start."""
from getpass import getpass
import json
import re
from sys import stdin
from urllib.error import URLError
from urllib.request import urlopen


def groups(updates):
    result = {}
    for update in updates:
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        if chat.get("type") not in ("group", "supergroup"):
            continue
        if re.fullmatch(r"/start(?:@\w+)?", msg.get("text", "").strip()):
            result[chat["id"]] = chat.get("title", "")
    return result


def main():
    if not stdin.isatty():
        raise SystemExit("Use an interactive terminal.")
    token = getpass("Bot token (hidden): ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Invalid token format.")
    try:
        with urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as response:
            updates = json.load(response)["result"]
    except (URLError, OSError, KeyError, ValueError):
        raise SystemExit("Check the token, network and other bot instances.") from None
    matches = groups(updates)
    if not matches:
        raise SystemExit("Send /start@YourBotName in the private group, then retry.")
    for group_id, title in matches.items():
        print(f"{title!r} → TELEGRAM_CHAT_ID={group_id}")


if __name__ == "__main__":
    main()
