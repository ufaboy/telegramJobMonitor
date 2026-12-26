from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from monitor import llm
from monitor.llm import evaluate_vacancy


def _mock_genai_response(text: str) -> MagicMock:
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(text=text)
    return mock_client


def test_evaluate_vacancy_valid_json() -> None:
    llm._RESOLVED_MODEL_CACHE.clear()
    payload = (
        '{"is_match": true, "score": 9, "role": "Senior Python Engineer", '
        '"stack": "Python, FastAPI, Postgres", '
        '"compensation_and_format": "$4500, remote", '
        '"reason": "Отлично совпадает с профилем и удалёнкой."}'
    )
    with patch("monitor.llm.genai.Client", return_value=_mock_genai_response(payload)):
        verdict = evaluate_vacancy("vacancy text", "Python remote", "fake-key")

    assert verdict.is_match is True
    assert verdict.fallback is False
    assert verdict.score == 9
    assert verdict.role == "Senior Python Engineer"
    assert verdict.stack == "Python, FastAPI, Postgres"
    assert verdict.compensation_and_format == "$4500, remote"
    assert verdict.error is None


def test_evaluate_vacancy_strips_markdown_fences() -> None:
    llm._RESOLVED_MODEL_CACHE.clear()
    payload = (
        "```json\n"
        '{"is_match": false, "score": 2, "role": "Курс по Python", '
        '"stack": "Python", "compensation_and_format": "не указано", '
        '"reason": "Это реклама обучения."}\n'
        "```"
    )
    with patch("monitor.llm.genai.Client", return_value=_mock_genai_response(payload)):
        verdict = evaluate_vacancy("course promo", "Python remote", "fake-key")

    assert verdict.is_match is False
    assert verdict.fallback is False
    assert verdict.score == 2


def test_evaluate_vacancy_api_error_falls_back() -> None:
    llm._RESOLVED_MODEL_CACHE.clear()
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("429 quota exceeded")
    with patch("monitor.llm.genai.Client", return_value=mock_client):
        verdict = evaluate_vacancy("vacancy text", "Python remote", "fake-key")

    assert verdict.is_match is True
    assert verdict.fallback is True
    assert verdict.error is not None
    assert "429" in verdict.error


def test_evaluate_vacancy_404_auto_discovers_model() -> None:
    llm._RESOLVED_MODEL_CACHE.clear()
    payload = (
        '{"is_match": true, "score": 8, "role": "React Developer", '
        '"stack": "React, TypeScript", '
        '"compensation_and_format": "remote", '
        '"reason": "Подходит под стек."}'
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        RuntimeError("404 NOT_FOUND: model not found"),
        SimpleNamespace(text=payload),
    ]
    mock_client.models.list.return_value = [
        SimpleNamespace(name="models/gemini-3.1-flash-image", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-3.5-flash-tts", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-3.5-flash-preview", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-3.8-flash", supported_actions=["generateContent"]),
        SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
    ]

    with patch("monitor.llm.genai.Client", return_value=mock_client):
        verdict = evaluate_vacancy("vacancy text", "React", "fake-key", model="gemini-old-flash")

    assert verdict.is_match is True
    assert verdict.fallback is False
    assert verdict.role == "React Developer"
    assert mock_client.models.generate_content.call_count == 2
    retried_model = mock_client.models.generate_content.call_args_list[1].kwargs["model"]
    assert retried_model == "gemini-3.8-flash"
    assert llm._RESOLVED_MODEL_CACHE["gemini-old-flash"] == "gemini-3.8-flash"
