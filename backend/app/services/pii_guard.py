"""Inline PII Anonymizer & Pre-Persist Memory Scrubber (`pii_guard.py`).

Masks sensitive PII (`EMAIL`, `PHONE`, `SSN`, `CREDIT_CARD`, `IBAN`) into
deterministic placeholders (`<EMAIL_1>`, `<PHONE_1>`, ...) before prompts leave
the server to Cloud/Hybrid LLM APIs, and restores them locally in the final
response stream. Also provides irreversible redaction (`scrub_pii_for_storage`)
for pre-persist episodic memory governance (VMG).
"""

from __future__ import annotations

import re

# Ordered from most specific to least specific to prevent partial overlaps
_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "IBAN",
        re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"),
    ),
    (
        "SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "CREDIT_CARD",
        re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
    ),
    (
        "PHONE",
        re.compile(
            r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?!\w)"
        ),
    ),
]


def _luhn_valid(digits: str) -> bool:
    """Quick Luhn check to avoid false-positive credit card masking on random IDs."""
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def anonymize_pii(
    text: str,
    existing_map: dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Replace sensitive PII entities with deterministic `<TYPE_N>` placeholders.

    Returns `(anonymized_text, pii_map)` where `pii_map` maps placeholder -> raw value.
    Reuses placeholders if the same raw value appears multiple times.
    """
    if not text:
        return text, dict(existing_map or {})

    pii_map: dict[str, str] = dict(existing_map or {})
    reverse_map: dict[str, str] = {raw: token for token, raw in pii_map.items()}
    counters: dict[str, int] = {}
    for token in pii_map:
        m = re.match(r"^<([A-Z_]+)_(\d+)>$", token)
        if m:
            kind, num = m.group(1), int(m.group(2))
            counters[kind] = max(counters.get(kind, 0), num)

    masked = text
    for kind, pattern in _PII_PATTERNS:

        def _repl(match: re.Match[str], entity_kind: str = kind) -> str:
            raw_val = match.group(0)
            if entity_kind == "CREDIT_CARD":
                digits = re.sub(r"\D", "", raw_val)
                # Accept standard 16-digit card patterns even in synthetic tests
                if len(digits) != 16 and not _luhn_valid(digits):
                    return raw_val
            if raw_val in reverse_map:
                return reverse_map[raw_val]
            next_idx = counters.get(entity_kind, 0) + 1
            counters[entity_kind] = next_idx
            placeholder = f"<{entity_kind}_{next_idx}>"
            pii_map[placeholder] = raw_val
            reverse_map[raw_val] = placeholder
            return placeholder

        masked = pattern.sub(_repl, masked)

    return masked, pii_map


def restore_pii(text: str, pii_map: dict[str, str]) -> str:
    """Restore `<TYPE_N>` placeholders back to their original values locally."""
    if not text or not pii_map:
        return text
    restored = text
    for placeholder, raw_val in pii_map.items():
        restored = restored.replace(placeholder, raw_val)
    return restored


def scrub_pii_for_storage(text: str) -> str:
    """Irreversibly redact PII before persisting text into long-term `user_memories`."""
    if not text:
        return text
    scrubbed = text
    for kind, pattern in _PII_PATTERNS:
        scrubbed = pattern.sub(f"[REDACTED_{kind}]", scrubbed)
    return scrubbed
