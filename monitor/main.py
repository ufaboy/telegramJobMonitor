from __future__ import annotations

import asyncio
import os
import sys
from datetime import datetime, timezone

import httpx

from monitor.config_client import WorkerApiClient
from monitor.filters import compute_dedup_hash, prune_seen_hashes, stage1_match
from monitor.llm import evaluate_vacancy
from monitor.notifier import send_vacancy_notification
from monitor.telegram_reader import fetch_new_messages


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


async def run() -> None:
    worker_url = _require_env("WORKER_URL")
    internal_secret = _require_env("INTERNAL_API_SECRET")
    tg_api_id = int(_require_env("TG_API_ID"))
    tg_api_hash = _require_env("TG_API_HASH")
    tg_session_string = _require_env("TG_SESSION_STRING")
    bot_token = _require_env("TELEGRAM_BOT_TOKEN")
    allowed_chat_id = _require_env("ALLOWED_CHAT_ID")
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"

    api_client = WorkerApiClient(worker_url, internal_secret)
    config = await api_client.get_config()
    state = await api_client.get_state()

    channels: list[str] = list(config.get("channels") or [])
    keywords: list[str] = list(config.get("keywords") or [])
    stopwords: list[str] = list(config.get("stopwords") or [])
    profile: str = str(config.get("profile") or "")
    llm_enabled: bool = bool(config.get("llm_enabled", True))
    paused: bool = bool(config.get("paused", False))

    if paused:
        print("Monitor is paused. Exiting.")
        return

    if not channels:
        print("No channels configured. Exiting.")
        return

    last_ids: dict[str, int] = {
        str(k).lower(): int(v) for k, v in (state.get("channels") or {}).items()
    }
    seen_hashes: dict[str, str] = dict(state.get("seen_hashes") or {})

    messages, updated_ids, errors = await fetch_new_messages(
        api_id=tg_api_id,
        api_hash=tg_api_hash,
        session_string=tg_session_string,
        channels=channels,
        last_ids=last_ids,
    )

    stage1_matched = 0
    llm_matched = 0
    sent = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    async with httpx.AsyncClient(timeout=20.0) as http_client:
        for msg in messages:
            matched, matched_keywords = stage1_match(msg.text, keywords, stopwords)
            if not matched:
                continue
            stage1_matched += 1

            dedup_hash = compute_dedup_hash(msg.text)
            if dedup_hash in seen_hashes:
                continue

            verdict = None
            if llm_enabled:
                if gemini_api_key:
                    verdict = evaluate_vacancy(
                        text=msg.text,
                        profile=profile,
                        api_key=gemini_api_key,
                        model=gemini_model,
                    )
                    if verdict.fallback and verdict.error:
                        errors.append(f"Gemini fallback @{msg.channel}/{msg.message_id}: {verdict.error[:120]}")
                    if not verdict.is_match:
                        # Record hash so we don't re-evaluate identical spam cross-channel
                        seen_hashes[dedup_hash] = now_iso
                        continue
                    llm_matched += 1
                else:
                    errors.append("GEMINI_API_KEY is missing while llm_enabled=true")

            try:
                await send_vacancy_notification(
                    client=http_client,
                    bot_token=bot_token,
                    chat_id=allowed_chat_id,
                    msg=msg,
                    matched_keywords=matched_keywords,
                    verdict=verdict,
                )
                seen_hashes[dedup_hash] = now_iso
                sent += 1
            except Exception as exc:
                errors.append(f"Notify @{msg.channel}/{msg.message_id}: {exc}")

    pruned_hashes = prune_seen_hashes(seen_hashes, max_age_days=14, max_items=500)

    new_state = {
        "channels": updated_ids,
        "seen_hashes": pruned_hashes,
        "last_run": {
            "timestamp": now_iso,
            "checked_channels": len(channels),
            "new_messages": len(messages),
            "stage1_matched": stage1_matched,
            "llm_matched": llm_matched,
            "sent": sent,
            "errors": errors[:20],
        },
    }
    await api_client.save_state(new_state)

    print(
        f"Done: channels={len(channels)}, new={len(messages)}, "
        f"stage1={stage1_matched}, llm={llm_matched}, sent={sent}, errors={len(errors)}"
    )


def main() -> None:
    try:
        asyncio.run(run())
    except Exception as exc:
        print(f"Fatal error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
