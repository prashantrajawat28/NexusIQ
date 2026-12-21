"""Page-aware document extractor (PyMuPDF + OCR fallback + DOCX + TXT/MD).

Produces an ordered list of `ExtractedPage` objects preserving exact page
boundaries, detected section headings, and rendered PDF page thumbnails for
visual citation inspection.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings, get_settings
from app.services.ocr_engine import ocr_image_bytes
from app.services.storage import save_page_image

_MIN_NATIVE_PDF_CHARS = 30
_PAGE_NUM_RE = re.compile(r"^(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?$", re.IGNORECASE)


def _normalize_margin_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip()).lower()


def strip_repeating_headers_footers(raw_pages: list[str]) -> list[str]:
    """Remove repeating PDF letterheads, addresses, CINs, and page-number footers.

    When a document has 3+ pages, any short line appearing in the top or bottom
    margin of >=60% of pages is treated as boilerplate and stripped before chunking.
    """
    if len(raw_pages) < 3:
        return raw_pages

    margin_counts: Counter[str] = Counter()
    split_pages: list[list[str]] = []
    for text in raw_pages:
        lines = text.splitlines()
        split_pages.append(lines)
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        margin_lines = set()
        for ln in non_empty[:5] + non_empty[-6:]:
            if len(ln) <= 160:
                margin_lines.add(_normalize_margin_line(ln))
        for norm in margin_lines:
            margin_counts[norm] += 1

    threshold = max(3, int(len(raw_pages) * 0.6))
    repeating = {norm for norm, count in margin_counts.items() if count >= threshold}
    if not repeating:
        return raw_pages

    cleaned_pages: list[str] = []
    for lines in split_pages:
        kept: list[str] = []
        for ln in lines:
            stripped = ln.strip()
            norm = _normalize_margin_line(stripped)
            if stripped and (norm in repeating or _PAGE_NUM_RE.match(stripped)):
                continue
            kept.append(ln)
        cleaned_pages.append("\n".join(kept).strip())
    return cleaned_pages


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    source_type: str  # "native" | "ocr" | "docx" | "text"
    section_heading: str
    text: str
    image_id: str | None = None


def detect_section_heading(page_text: str, fallback: str = "") -> str:
    """Heuristically extract the top heading on a page for P0 contextual chunking."""
    for raw_line in page_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            return line.lstrip("#").strip()[:200]
        if 3 <= len(line) <= 100 and not line.endswith("."):
            return line[:200]
        break
    return fallback


def extract_pages(
    *,
    file_path: Path,
    company_id: str,
    doc_id: str,
    settings: Settings | None = None,
) -> tuple[list[ExtractedPage], str]:
    """Extract pages from PDF, DOCX, TXT, or MD files.

    Returns (pages, ocr_status) where ocr_status is one of:
    'native' | 'ocr' | 'hybrid' | 'none'.
    """
    cfg = settings or get_settings()
    suffix = file_path.suffix.lower()

    if suffix == ".pdf":
        return _extract_pdf(
            file_path=file_path,
            company_id=company_id,
            doc_id=doc_id,
            settings=cfg,
        )
    if suffix == ".docx":
        return _extract_docx(file_path), "native"
    if suffix in {".txt", ".md", ".markdown", ".csv"}:
        return _extract_plain_text(file_path), "native"

    raise ValueError(f"Unsupported document format: '{suffix}'. Supported: PDF, DOCX, TXT, MD.")


def _extract_pdf(
    *,
    file_path: Path,
    company_id: str,
    doc_id: str,
    settings: Settings,
) -> tuple[list[ExtractedPage], str]:
    import fitz  # PyMuPDF

    raw_records: list[tuple[int, str, str, str]] = []
    native_count = 0
    ocr_count = 0

    with fitz.open(file_path) as pdf:
        for idx, page in enumerate(pdf, start=1):
            native_text = (page.get_text("text") or "").strip()

            # Render crisp PNG thumbnail for clickable visual citations
            pix = page.get_pixmap(dpi=130)
            png_bytes = pix.tobytes("png")
            image_id = f"{doc_id}_p{idx}"
            save_page_image(
                company_id=company_id,
                image_id=image_id,
                png_bytes=png_bytes,
                settings=settings,
            )

            source_type = "native"
            final_text = native_text
            if len(native_text) < _MIN_NATIVE_PDF_CHARS:
                ocr_text = ocr_image_bytes(png_bytes, settings=settings)
                if ocr_text:
                    final_text = ocr_text
                    source_type = "ocr"
                    ocr_count += 1
                else:
                    native_count += 1
            else:
                native_count += 1

            raw_records.append((idx, source_type, final_text, image_id))

    cleaned_texts = strip_repeating_headers_footers([r[2] for r in raw_records])
    pages: list[ExtractedPage] = []
    active_heading = ""
    for (idx, source_type, _orig, image_id), cleaned_text in zip(raw_records, cleaned_texts, strict=True):
        active_heading = detect_section_heading(cleaned_text, fallback=active_heading)
        pages.append(
            ExtractedPage(
                page_number=idx,
                source_type=source_type,
                section_heading=active_heading,
                text=cleaned_text,
                image_id=image_id,
            )
        )

    if ocr_count > 0 and native_count > 0:
        ocr_status = "hybrid"
    elif ocr_count > 0:
        ocr_status = "ocr"
    elif native_count > 0:
        ocr_status = "native"
    else:
        ocr_status = "none"

    return pages, ocr_status


def _extract_docx(file_path: Path) -> list[ExtractedPage]:
    from docx import Document as DocxDocument

    doc = DocxDocument(str(file_path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))

    full_text = "\n\n".join(paragraphs).strip()
    heading = detect_section_heading(full_text, fallback=file_path.stem)
    return [
        ExtractedPage(
            page_number=1,
            source_type="docx",
            section_heading=heading,
            text=full_text,
            image_id=None,
        )
    ]


def _extract_plain_text(file_path: Path) -> list[ExtractedPage]:
    raw = file_path.read_text(encoding="utf-8", errors="replace").strip()
    # Respect explicit form-feed page breaks if present; otherwise treat as page 1.
    raw_pages = [p.strip() for p in raw.split("\f") if p.strip()] or [raw]
    pages: list[ExtractedPage] = []
    active_heading = file_path.stem
    for idx, text in enumerate(raw_pages, start=1):
        active_heading = detect_section_heading(text, fallback=active_heading)
        pages.append(
            ExtractedPage(
                page_number=idx,
                source_type="text",
                section_heading=active_heading,
                text=text,
                image_id=None,
            )
        )
    return pages
