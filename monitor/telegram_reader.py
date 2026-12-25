from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient
from telethon.errors import (
    ChannelPrivateError,
    FloodWaitError,
    UsernameInvalidError,
)
from telethon.sessions import StringSession


@dataclass
class ChannelMessage:
    channel: str
    message_id: int
    text: str
    date: datetime


async def fetch_new_messages(
    api_id: int,
    api_hash: str,
    session_string: str,
    channels: list[str],
    last_ids: dict[str, int],
    first_run_limit: int = 20,
    first_run_hours: int = 24,
    incremental_limit: int = 50,
    delay_between_channels: float = 0.5,
) -> tuple[list[ChannelMessage], dict[str, int], list[str]]:
    """Fetch new text messages from Telegram channels via MTProto (Telethon)."""
    messages: list[ChannelMessage] = []
    updated_ids = dict(last_ids)
    errors: list[str] = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=first_run_hours)

    client = TelegramClient(StringSession(session_string), api_id, api_hash)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise RuntimeError(
                "Telegram session is not authorized. Regenerate TG_SESSION_STRING using scripts/generate_session.py."
            )

        for idx, raw_channel in enumerate(channels):
            channel = raw_channel.strip().lstrip("@").lower()
            if not channel:
                continue

            if idx > 0 and delay_between_channels > 0:
                await asyncio.sleep(delay_between_channels)

            try:
                is_first_run = channel not in updated_ids
                if is_first_run:
                    fetched = await client.get_messages(channel, limit=first_run_limit)
                else:
                    fetched = await client.get_messages(
                        channel,
                        min_id=int(updated_ids[channel]),
                        limit=incremental_limit,
                    )

                max_id = int(updated_ids.get(channel, 0))
                channel_msgs: list[ChannelMessage] = []

                for msg in fetched:
                    if msg is None or getattr(msg, "id", None) is None:
                        continue
                    if msg.id > max_id:
                        max_id = msg.id

                    text = getattr(msg, "message", None) or getattr(msg, "text", None)
                    if not text or not str(text).strip():
                        continue

                    msg_date = getattr(msg, "date", None)
                    if msg_date is None:
                        msg_date = datetime.now(timezone.utc)
                    elif msg_date.tzinfo is None:
                        msg_date = msg_date.replace(tzinfo=timezone.utc)

                    if is_first_run and msg_date < cutoff:
                        continue

                    channel_msgs.append(
                        ChannelMessage(
                            channel=channel,
                            message_id=int(msg.id),
                            text=str(text).strip(),
                            date=msg_date,
                        )
                    )

                if max_id > 0:
                    updated_ids[channel] = max_id

                # Emit in chronological order (oldest first)
                channel_msgs.sort(key=lambda m: m.message_id)
                messages.extend(channel_msgs)

            except FloodWaitError as exc:
                errors.append(f"@{channel}: FloodWait {exc.seconds}s")
            except UsernameInvalidError:
                errors.append(f"@{channel}: invalid username")
            except ChannelPrivateError:
                errors.append(f"@{channel}: private channel or no access")
            except Exception as exc:
                errors.append(f"@{channel}: {exc}")
    finally:
        await client.disconnect()

    return messages, updated_ids, errors
