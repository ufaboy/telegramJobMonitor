from __future__ import annotations

from datetime import datetime, timedelta, timezone

from monitor.filters import (
    compute_dedup_hash,
    normalize_for_dedup,
    prune_seen_hashes,
    stage1_match,
)


def test_smart_boundary_go_does_not_match_google() -> None:
    ok, matched = stage1_match("We use Google Cloud and MongoDB", ["Go"], [])
    assert not ok
    assert matched == []

    ok, matched = stage1_match("Ищем Middle Go разработчика", ["Go"], [])
    assert ok
    assert matched == ["Go"]


def test_punctuation_edged_keywords() -> None:
    ok, matched = stage1_match("Опыт с C++, C# и .NET Core", ["C++", "C#", ".NET"], [])
    assert ok
    assert set(matched) == {"C++", "C#", ".NET"}


def test_russian_keywords_case_insensitive() -> None:
    ok, matched = stage1_match("Полная УДАЛЁНКА, Python backend", ["удалёнка", "python"], [])
    assert ok
    assert matched == ["удалёнка", "python"]


def test_stopwords_override_keywords() -> None:
    ok, matched = stage1_match("Junior Python Developer", ["Python"], ["Junior"])
    assert not ok
    assert matched == []


def test_empty_keywords_passes_unless_stopword() -> None:
    ok, matched = stage1_match("Senior Rust Engineer", [], ["intern"])
    assert ok
    assert matched == []

    ok, matched = stage1_match("Intern Rust Engineer", [], ["intern"])
    assert not ok
    assert matched == []


def test_dedup_hash_ignores_urls_mentions_and_punctuation() -> None:
    text_a = "Senior Python Dev! Отклик: @hr_alice https://t.me/channel_a/123"
    text_b = "senior  python dev отклик @hr_bob https://example.com/apply"
    assert normalize_for_dedup(text_a) == normalize_for_dedup(text_b)
    assert compute_dedup_hash(text_a) == compute_dedup_hash(text_b)


def test_prune_seen_hashes_drops_old_and_caps() -> None:
    now = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    seen = {
        "old": (now - timedelta(days=20)).isoformat(),
        "h1": (now - timedelta(days=1)).isoformat(),
        "h2": (now - timedelta(hours=2)).isoformat(),
        "h3": (now - timedelta(minutes=10)).isoformat(),
        "bad": "not-a-timestamp",
    }
    pruned = prune_seen_hashes(seen, max_age_days=14, max_items=2, now=now)
    assert list(pruned.keys()) == ["h3", "h2"]
