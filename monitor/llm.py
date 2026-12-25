from __future__ import annotations

import json
import re
from dataclasses import dataclass

from google import genai
from google.genai import types

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


@dataclass
class LLMVerdict:
    is_match: bool
    score: int
    role: str
    stack: str
    compensation_and_format: str
    reason: str
    fallback: bool = False
    error: str | None = None


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = _CODE_FENCE_RE.sub("", text).strip()
    return text


def evaluate_vacancy(
    text: str,
    profile: str,
    api_key: str,
    model: str = "gemini-flash-latest",
) -> LLMVerdict:
    """Evaluate a Telegram post with Google Gemini and return a structured verdict.

    On any API or parsing error, falls back to is_match=True, fallback=True so
    potentially relevant vacancies are never silently dropped.
    """
    profile_block = (
        profile.strip()
        if profile and profile.strip()
        else "Профиль не задан — оцени, является ли пост реальной IT/технической вакансией."
    )

    prompt = (
        "Ты помощник для фильтрации вакансий из Telegram-каналов.\n"
        "Определи, является ли пост ниже реальной вакансией (не рекламой курса, не дайджестом новостей, не резюме соискателя), "
        "и насколько она подходит под профиль кандидата.\n\n"
        f"ПРОФИЛЬ КАНДИДАТА:\n{profile_block}\n\n"
        f"ТЕКСТ ПОСТА:\n{text[:4000]}\n\n"
        "Ответь строго JSON-объектом с полями:\n"
        "- is_match (boolean): true, если это подходящая реальная вакансия\n"
        "- score (integer 1..10): оценка релевантности\n"
        "- role (string): краткое название роли/позиции\n"
        "- stack (string): ключевые технологии (кратко)\n"
        "- compensation_and_format (string): зарплата/вилка и формат (удалёнка/гибрид/офис), или 'не указано'\n"
        "- reason (string): 1 краткое предложение на русском, почему подходит или нет"
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )
        raw_text = response.text or ""
        cleaned = _strip_code_fences(raw_text)
        data = json.loads(cleaned)

        score_raw = data.get("score", 0)
        try:
            score = max(0, min(10, int(score_raw)))
        except (TypeError, ValueError):
            score = 0

        return LLMVerdict(
            is_match=bool(data.get("is_match", False)),
            score=score,
            role=str(data.get("role") or "").strip(),
            stack=str(data.get("stack") or "").strip(),
            compensation_and_format=str(
                data.get("compensation_and_format") or ""
            ).strip(),
            reason=str(data.get("reason") or "").strip(),
            fallback=False,
        )
    except Exception as exc:
        return LLMVerdict(
            is_match=True,
            score=0,
            role="",
            stack="",
            compensation_and_format="",
            reason="",
            fallback=True,
            error=str(exc),
        )
