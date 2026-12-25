"""Interactive helper to generate a Telethon StringSession for GitHub Secrets."""

from __future__ import annotations

import os
import sys

from telethon.sync import TelegramClient
from telethon.sessions import StringSession


def main() -> None:
    api_id_raw = os.getenv("TG_API_ID") or input("Enter TG_API_ID: ").strip()
    api_hash = os.getenv("TG_API_HASH") or input("Enter TG_API_HASH: ").strip()

    try:
        api_id = int(api_id_raw)
    except ValueError:
        print("TG_API_ID must be an integer.", file=sys.stderr)
        raise SystemExit(1)

    if not api_hash:
        print("TG_API_HASH cannot be empty.", file=sys.stderr)
        raise SystemExit(1)

    with TelegramClient(StringSession(), api_id, api_hash) as client:
        session_str = client.session.save()
        print("\n=== TG_SESSION_STRING (save this to GitHub Secrets, keep it private!) ===")
        print(session_str)
        print("=========================================================================\n")


if __name__ == "__main__":
    main()
