"""Unit tests for dynamic Gemini model discovery, PDF cleaning, and telemetry helpers."""

from __future__ import annotations

from pathlib import Path

from app.core.logging import sanitize_error
from app.graph.multi_agent_graph import (
    _deduplicate_citations,
    _extract_chart_from_document_chunks,
    _select_highlight_excerpt,
)
from app.services.chunker import split_text_with_overlap
from app.services.crag_evaluator import evaluate_groundedness
from app.services.llm import extract_interaction_text, select_best_gemini_model
from app.services.page_extractor import strip_repeating_headers_footers
from app.services.page_highlighter import render_highlighted_page_png


def test_select_best_gemini_model_auto_switches_deprecated_model() -> None:
    available = [
        "gemini-2.5-flash-tts",
        "imagen-3.0-generate",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
    ]
    # Configured deprecated model is missing -> auto-selects highest-priority active flash model
    assert select_best_gemini_model("gemini-2.5-flash", available) == "gemini-3.1-flash-lite"
    # Configured active model is kept as-is
    assert select_best_gemini_model("gemini-3.5-flash", available) == "gemini-3.5-flash"


def test_select_best_gemini_model_falls_back_to_generic_flash_excluding_media() -> None:
    available = [
        "gemini-4.0-image-gen",
        "gemini-4.0-audio-tts",
        "gemini-4.0-flash-exp",
    ]
    assert select_best_gemini_model("gemini-2.5-flash", available) == "gemini-4.0-flash-exp"


def test_strip_repeating_headers_footers_removes_letterhead_noise() -> None:
    header = "MINATECH LABS PRIVATE LIMITED\nCIN: U62011CT2025PTC017707"
    footer = "Reg Add :- Ward No 14, Baldev Bag\nEmail :- minatechlabs@gmail.com"
    pages = [
        f"{header}\n1. Purpose\nThis policy defines employee leave.\n{footer}\nPage 1 of 4",
        f"{header}\n2. Casual Leave\nEmployees receive 12 casual leaves per year.\n{footer}\nPage 2 of 4",
        f"{header}\n3. Sick Leave\nUp to 2 consecutive days without medical certificate.\n{footer}\nPage 3 of 4",
        f"{header}\n4. Earned Leave\nEarned leave may be carried forward.\n{footer}\nPage 4 of 4",
    ]
    cleaned = strip_repeating_headers_footers(pages)
    assert len(cleaned) == 4
    for page_text in cleaned:
        assert "MINATECH LABS PRIVATE LIMITED" not in page_text
        assert "U62011CT2025PTC017707" not in page_text
        assert "minatechlabs@gmail.com" not in page_text
    assert "Up to 2 consecutive days without medical certificate." in cleaned[2]


def test_split_text_with_overlap_never_starts_mid_word() -> None:
    para1 = "Employees should inform their reporting manager as early as reasonably possible."
    para2 = "For Sick Leave exceeding 2 consecutive working days, a medical certificate is required."
    para3 = "Unused Sick Leave cannot be carried forward or encashed at the end of the year."
    text = f"{para1}\n\n{para2}\n\n{para3}"

    chunks = split_text_with_overlap(text, max_chars=120, overlap_chars=35)
    assert len(chunks) >= 2
    for ch in chunks[1:]:
        first_word = ch.split()[0]
        # Must be a complete word from the original text, never a broken suffix like "ng"
        assert first_word in text.split()


def test_deduplicate_citations_merges_same_doc_and_page() -> None:
    raw = [
        {"doc_id": "doc_1", "filename": "policy.pdf", "page": 3, "score": 0.72},
        {"doc_id": "doc_1", "filename": "policy.pdf", "page": 7, "score": 0.65},
        {"doc_id": "doc_1", "filename": "policy.pdf", "page": 3, "score": 0.91},
    ]
    deduped = _deduplicate_citations(raw)
    assert len(deduped) == 2
    assert deduped[0]["page"] == 3
    assert deduped[0]["score"] == 0.91
    assert deduped[1]["page"] == 7


def test_sanitize_error_masks_api_keys() -> None:
    exc = ValueError("Failed request to https://example.com/v1?key=SECRET_KEY_12345&foo=1")
    msg = sanitize_error(exc)
    assert "SECRET_KEY_12345" not in msg
    assert "key=***" in msg


def test_select_highlight_excerpt_picks_answer_sentence() -> None:
    chunk = (
        "[Document: policy.pdf | Section: Sick Leave | Page 3] "
        "MINATECH LABS CIN: U62011CT2025PTC017707. "
        "For Sick Leave exceeding 2 consecutive working days, the company may request a medical certificate. "
        "Unused Sick Leave cannot be carried forward."
    )
    excerpt = _select_highlight_excerpt(
        chunk,
        answer_text="You can take up to 2 consecutive working days of sick leave without a medical certificate.",
        question_text="how many sick leaves without doctor certificate",
    )
    assert "2 consecutive working days" in excerpt
    assert "U62011CT2025PTC017707" not in excerpt


def test_render_highlighted_page_png_draws_highlights_on_pdf(tmp_path: Path) -> None:
    import pymupdf

    pdf_path = tmp_path / "leave.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 100),
        "For Sick Leave exceeding 2 consecutive working days, a medical certificate is required.",
    )
    doc.save(pdf_path)
    doc.close()

    rendered = render_highlighted_page_png(
        pdf_path=pdf_path,
        page_number=1,
        highlight_text="For Sick Leave exceeding 2 consecutive working days, a medical certificate is required.",
    )
    assert rendered is not None
    png_bytes, match_count = rendered
    assert match_count >= 1
    assert png_bytes.startswith(b"\x89PNG")


def test_crag_abstains_when_llm_refuses_despite_topic_overlap() -> None:
    chunks = [
        {
            "doc_id": "doc_1",
            "filename": "Leave_Policy.pdf",
            "page_number": 1,
            "text": "Employee Leave Policy for MinaTech Labs. Covers Casual Leave and Sick Leave.",
            "score": 0.41,
        }
    ]
    verdict = evaluate_groundedness(
        question="Draft a bug ticket for Q3 billing discrepancy",
        candidate_answer=(
            "The provided policy documents do not contain information regarding bug tickets or billing procedures.\n"
            "- The available documentation is strictly limited to the Employee Leave Policy (Page 1)."
        ),
        document_chunks=chunks,
        sql_rows=[],
    )
    assert verdict["abstained"] is True
    assert verdict["grounded"] is False
    assert verdict["score"] == 0.0


def test_extract_interaction_text_reads_model_output_steps() -> None:
    payload = {
        "id": "int_123",
        "status": "completed",
        "steps": [
            {"type": "thought", "summary": [{"type": "text", "text": "thinking..."}]},
            {
                "type": "model_output",
                "content": [
                    {"type": "text", "text": "You can take up to **2 consecutive days**."},
                ],
            },
        ],
    }
    assert extract_interaction_text(payload) == "You can take up to **2 consecutive days**."


def test_pdf_to_chart_extracts_recharts_spec_from_json() -> None:
    class _StubChartLLM:
        is_live = True

        def complete(self, **_kwargs: object) -> str:
            return (
                '[{"leave_type": "Casual Leave", "annual_days": 12}, '
                '{"leave_type": "Sick Leave", "annual_days": 7}, '
                '{"leave_type": "Earned Leave", "annual_days": 15}]'
            )

    spec = _extract_chart_from_document_chunks(
        llm=_StubChartLLM(),
        question="Show me all leave entitlements in chart form",
        chunks=[{"text": "Casual Leave: 12 days. Sick Leave: 7 days. Earned Leave: 15 days."}],
    )
    assert spec is not None
    assert spec["type"] == "bar"
    assert spec["xKey"] == "leave_type"
    assert spec["yKeys"] == ["annual_days"]
    assert len(spec["data"]) == 3




