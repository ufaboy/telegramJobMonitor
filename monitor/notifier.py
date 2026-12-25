from __future__ import annotations

import html

import httpx

from monitor.llm import LLMVerdict
from monitor.telegram_reader import ChannelMessage

TELEGRAM_API_BASE = "https://api.telegram.org"


def _make_snippet(text: str, max_len: int = 500) -> str:
    cleaned = text.strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[:max_len].rstrip() + "…"


def format_vacancy_html(
    msg: ChannelMessage,
    matched_keywords: list[str],
    verdict: LLMVerdict | None,
) -> str:
    """Format a vacancy notification as Telegram-safe HTML."""
    lines: list[str] = []
    channel_esc = html.escape(msg.channel)

    if verdict is not None and not verdict.fallback:
        role = html.escape(verdict.role or "Подходящая вакансия")
        score_part = f" (⭐ {verdict.score}/10)" if verdict.score > 0 else ""
        lines.append(f"<b>{role}</b>{score_part}")
        lines.append(f"Канал: @{channel_esc}")
        if verdict.stack:
            lines.append(f"<b>Стек:</b> {html.escape(verdict.stack)}")
        if verdict.compensation_and_format:
            lines.append(
                f"<b>Условия:</b> {html.escape(verdict.compensation_and_format)}"
            )
        if verdict.reason:
            lines.append(f"<b>Почему подходит:</b> {html.escape(verdict.reason)}")
    elif verdict is not None and verdict.fallback:
        lines.append(
            "<b>⚠️ Gemini недоступен — совпадение по ключевым словам</b>"
        )
        lines.append(f"Канал: @{channel_esc}")
    else:
        lines.append("<b>Новая вакансия (LLM выключен)</b>")
        lines.append(f"Канал: @{channel_esc}")

    if matched_keywords:
        kw_esc = ", ".join(html.escape(k) for k in matched_keywords)
        lines.append(f"<b>Ключевые слова:</b> {kw_esc}")

    snippet = html.escape(_make_snippet(msg.text, 500))
    lines.append("")
    lines.append(snippet)

    return "\n".join(lines)


def build_post_keyboard(msg: ChannelMessage) -> dict:
    post_url = f"https://t.me/{msg.channel}/{msg.message_id}"
    return {
        "inline_keyboard": [
            [{"text": f"🔗 Открыть пост в @{msg.channel}", "url": post_url}]
        ]
    }


async def send_vacancy_notification(
    client: httpx.AsyncClient,
    bot_token: str,
    chat_id: str | int,
    msg: ChannelMessage,
    matched_keywords: list[str],
    verdict: LLMVerdict | None,
) -> None:
    """Send formatted vacancy alert with inline link button via Telegram Bot API."""
    payload = {
        "chat_id": chat_id,
        "text": format_vacancy_html(msg, matched_keywords, verdict),
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": build_post_keyboard(msg),
    }
    resp = await client.post(
        f"{TELEGRAM_API_BASE}/bot{bot_token}/sendMessage",
        json=payload,
    )
    resp.raise_for_status()
