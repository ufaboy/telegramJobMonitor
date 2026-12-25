from __future__ import annotations

from datetime import datetime, timezone

from monitor.llm import LLMVerdict
from monitor.notifier import build_post_keyboard, format_vacancy_html
from monitor.telegram_reader import ChannelMessage


def _sample_msg(text: str = "C++ & Go <senior> role") -> ChannelMessage:
    return ChannelMessage(
        channel="dev_jobs",
        message_id=42,
        text=text,
        date=datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc),
    )


def test_format_html_escapes_dynamic_content_with_llm() -> None:
    verdict = LLMVerdict(
        is_match=True,
        score=8,
        role="Backend <Lead>",
        stack="C++ & Go",
        compensation_and_format="$5k, remote",
        reason="Strong <match> & remote",
    )
    html_text = format_vacancy_html(_sample_msg(), ["Go", "C++"], verdict)
    assert "<b>Backend &lt;Lead&gt;</b> (⭐ 8/10)" in html_text
    assert "C++ &amp; Go" in html_text
    assert "&lt;senior&gt;" in html_text
    assert "@dev_jobs" in html_text


def test_format_html_fallback_mode() -> None:
    verdict = LLMVerdict(
        is_match=True,
        score=0,
        role="",
        stack="",
        compensation_and_format="",
        reason="",
        fallback=True,
        error="timeout",
    )
    html_text = format_vacancy_html(_sample_msg(), ["Python"], verdict)
    assert "Gemini недоступен" in html_text
    assert "Python" in html_text


def test_format_html_llm_disabled() -> None:
    html_text = format_vacancy_html(_sample_msg(), ["Go"], None)
    assert "LLM выключен" in html_text
    assert "Go" in html_text


def test_build_post_keyboard_url() -> None:
    kb = build_post_keyboard(_sample_msg())
    btn = kb["inline_keyboard"][0][0]
    assert btn["url"] == "https://t.me/dev_jobs/42"
    assert "@dev_jobs" in btn["text"]
