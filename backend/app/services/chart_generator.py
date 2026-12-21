"""Deterministic Auto-Chart Spec Analyzer (`chart_spec`) for Recharts Generative UI."""

from __future__ import annotations

import re
from typing import Any

_DATE_NAME_HINTS = ("date", "month", "quarter", "year", "week", "day", "period", "time")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}(-\d{2})?")


def _is_numeric(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _looks_temporal(col_name: str, sample_values: list[Any]) -> bool:
    lower = col_name.lower()
    if any(hint in lower for hint in _DATE_NAME_HINTS):
        return True
    non_null = [str(v) for v in sample_values if v is not None][:5]
    return bool(non_null) and all(_ISO_DATE_RE.match(v) for v in non_null)


def build_chart_spec(
    *,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Inspect SQL output rows and emit a declarative Recharts JSON spec when chartable."""
    if len(rows) < 2 or len(rows) > 50 or len(columns) < 2:
        return None

    numeric_cols: list[str] = []
    label_cols: list[str] = []

    for col in columns:
        samples = [row.get(col) for row in rows[:10] if row.get(col) is not None]
        if not samples:
            continue
        if all(_is_numeric(v) for v in samples):
            numeric_cols.append(col)
        else:
            label_cols.append(col)

    if not numeric_cols or not label_cols:
        return None

    x_key = label_cols[0]
    x_samples = [row.get(x_key) for row in rows[:10]]
    chart_type = "line" if _looks_temporal(x_key, x_samples) else "bar"

    if chart_type == "bar" and len(rows) > 15:
        return None

    return {
        "type": chart_type,
        "xKey": x_key,
        "yKeys": numeric_cols[:4],
        "data": rows,
    }
