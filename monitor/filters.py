from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

_URL_RE = re.compile(r"https?://\S+|www\.\S+|t\.me/\S+", re.IGNORECASE)
_MENTION_RE = re.compile(r"@\w+")
_NON_WORD_RE = re.compile(r"[^\w]+", re.UNICODE)


def compile_term_pattern(term: str) -> re.Pattern[str]:
    """Compile a case-insensitive regex with smart word boundaries.

    Handles punctuation-edged terms like C++, C#, .NET as well as normal words
    like Go (won't match Google) and Cyrillic words.
    """
    cleaned = term.strip()
    escaped = re.escape(cleaned)
    prefix = r"(?<!\w)" if cleaned and cleaned[0].isalnum() else ""
    suffix = r"(?!\w)" if cleaned and cleaned[-1].isalnum() else ""
    return re.compile(f"{prefix}{escaped}{suffix}", re.IGNORECASE | re.UNICODE)


def stage1_match(
    text: str,
    keywords: list[str],
    stopwords: list[str],
) -> tuple[bool, list[str]]:
    """Return (is_match, matched_keywords) for stage 1 rule-based filtering."""
    if not text or not text.strip():
        return False, []

    for stop in stopwords:
        stop_clean = stop.strip()
        if not stop_clean:
            continue
        if compile_term_pattern(stop_clean).search(text):
            return False, []

    active_keywords = [k.strip() for k in keywords if k.strip()]
    if not active_keywords:
        return True, []

    matched: list[str] = []
    for kw in active_keywords:
        if compile_term_pattern(kw).search(text):
            matched.append(kw)

    return (len(matched) > 0), matched


def normalize_for_dedup(text: str) -> str:
    """Normalize text for cross-channel deduplication."""
    lowered = text.lower()
    lowered = _URL_RE.sub(" ", lowered)
    lowered = _MENTION_RE.sub(" ", lowered)
    lowered = _NON_WORD_RE.sub(" ", lowered)
    return " ".join(lowered.split())


def compute_dedup_hash(text: str) -> str:
    """Compute a short SHA-256 hex digest of normalized post text."""
    normalized = normalize_for_dedup(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def prune_seen_hashes(
    seen_hashes: dict[str, str],
    max_age_days: int = 14,
    max_items: int = 500,
    now: datetime | None = None,
) -> dict[str, str]:
    """Drop old hashes and cap dictionary size, keeping newest entries."""
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(days=max_age_days)

    kept: list[tuple[str, str, datetime]] = []
    for digest, ts_str in seen_hashes.items():
        try:
            ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        if ts >= cutoff:
            kept.append((digest, ts_str, ts))

    kept.sort(key=lambda item: item[2], reverse=True)
    kept = kept[:max_items]
    return {digest: ts_str for digest, ts_str, _ in kept}
