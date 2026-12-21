"""Visual PDF citation highlighter powered by PyMuPDF (`fitz`).

Given a PDF path, 1-based page number, and matched answer sentence/passage,
locates the exact text bounding boxes on the PDF page, draws crisp translucent
yellow highlight overlays, and renders a PNG image for the citation modal.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

_LOGGER = logging.getLogger(__name__)

_WHITESPACE_RE = re.compile(r"\s+")
_SPLIT_PHRASE_RE = re.compile(r"(?:\n+|•|(?<=[.!?])\s+)")


def _extract_search_phrases(highlight_text: str) -> list[str]:
    """Turn a passage into clean phrases PyMuPDF can locate even across line wraps."""
    cleaned = _WHITESPACE_RE.sub(" ", highlight_text).strip()
    if not cleaned:
        return []

    phrases: list[str] = []
    for raw_seg in _SPLIT_PHRASE_RE.split(highlight_text):
        seg = _WHITESPACE_RE.sub(" ", raw_seg).strip(" -•*\t\r\n")
        if len(seg) >= 12:
            phrases.append(seg)

    if not phrases and len(cleaned) >= 6:
        phrases.append(cleaned)

    return phrases[:4]


def _search_rects_for_phrase(page, phrase: str) -> list:
    """Find bounding boxes for `phrase`, falling back to 5-word windows if wrapped."""
    rects = page.search_for(phrase)
    if rects:
        return list(rects)

    words = phrase.split()
    if len(words) <= 5:
        return []

    matched: list = []
    window = 5
    step = 3
    for i in range(0, len(words) - window + 1, step):
        sub = " ".join(words[i : i + window])
        if len(sub) < 12:
            continue
        hits = page.search_for(sub)
        if hits:
            matched.extend(hits)
    # Also check trailing 5 words so the end of the sentence is highlighted too
    tail = " ".join(words[-window:])
    if len(tail) >= 12:
        matched.extend(page.search_for(tail))
    return matched


def render_highlighted_page_png(
    *,
    pdf_path: Path,
    page_number: int,
    highlight_text: str,
    dpi: int = 150,
) -> tuple[bytes, int] | None:
    """Render a PDF page PNG with translucent yellow highlights over matched spans.

    Returns `(png_bytes, highlight_rect_count)` or `None` if the PDF cannot be opened.
    """
    if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
        return None

    import pymupdf

    phrases = _extract_search_phrases(highlight_text)
    if not phrases:
        return None

    try:
        with pymupdf.open(pdf_path) as pdf:
            if page_number < 1 or page_number > len(pdf):
                return None
            page = pdf[page_number - 1]

            all_rects: list[pymupdf.Rect] = []
            for phrase in phrases:
                all_rects.extend(_search_rects_for_phrase(page, phrase))

            # Deduplicate near-identical rects and expand slightly for visual polish
            drawn = 0
            seen_keys: set[tuple[int, int, int, int]] = set()
            for rect in all_rects:
                key = (round(rect.x0), round(rect.y0), round(rect.x1), round(rect.y1))
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                padded = pymupdf.Rect(rect.x0 - 2, rect.y0 - 1.5, rect.x1 + 2, rect.y1 + 1.5)
                page.draw_rect(
                    padded,
                    color=(0.92, 0.65, 0.0),
                    fill=(1.0, 0.93, 0.25),
                    width=0.8,
                    fill_opacity=0.42,
                    stroke_opacity=0.75,
                    overlay=True,
                )
                drawn += 1

            pix = page.get_pixmap(dpi=dpi)
            return pix.tobytes("png"), drawn
    except (RuntimeError, ValueError, OSError) as exc:
        _LOGGER.warning("PDF page highlight render failed for '%s' p.%d: %s", pdf_path.name, page_number, exc)
        return None
