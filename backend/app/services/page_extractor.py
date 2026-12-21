"""Page-aware document extractor (PyMuPDF + OCR fallback + DOCX + TXT/MD).

Produces an ordered list of `ExtractedPage` objects preserving exact page
boundaries, detected section headings, and rendered PDF page thumbnails for
visual citation inspection.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings, get_settings
from app.services.ocr_engine import ocr_image_bytes
from app.services.storage import save_page_image

_MIN_NATIVE_PDF_CHARS = 30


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

    pages: list[ExtractedPage] = []
    native_count = 0
    ocr_count = 0
    active_heading = ""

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

            active_heading = detect_section_heading(final_text, fallback=active_heading)
            pages.append(
                ExtractedPage(
                    page_number=idx,
                    source_type=source_type,
                    section_heading=active_heading,
                    text=final_text,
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
