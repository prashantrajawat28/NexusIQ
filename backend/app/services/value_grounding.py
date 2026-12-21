"""Fuzzy value grounding using `rapidfuzz` to align user typos to real DB values."""

from __future__ import annotations

from rapidfuzz import fuzz, process, utils


def ground_filter_value(
    term: str,
    candidates: list[str],
    *,
    score_cutoff: float = 75.0,
) -> tuple[str | None, float]:
    """Match a noisy user literal (e.g. 'bengalru') to the closest real DB value."""
    cleaned = term.strip()
    if not cleaned or not candidates:
        return None, 0.0

    # Exact case-insensitive fast path
    for cand in candidates:
        if cand.strip().lower() == cleaned.lower():
            return cand, 100.0

    match = process.extractOne(
        cleaned,
        candidates,
        scorer=fuzz.WRatio,
        processor=utils.default_process,
        score_cutoff=score_cutoff,
    )
    if match is None:
        return None, 0.0
    matched_value, score, _ = match
    return str(matched_value), round(float(score), 2)
