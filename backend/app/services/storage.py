"""Tenant-scoped local file and PDF page thumbnail storage with path-traversal protection."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import Settings, get_settings

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


async def read_upload_limited(upload: UploadFile, *, max_bytes: int, max_mb_label: int) -> bytes:
    """Stream an UploadFile in 64 KB chunks, rejecting with HTTP 413 before exhausting RAM."""
    buf = bytearray()
    chunk_size = 65536
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds {max_mb_label} MB upload limit.",
            )
    return bytes(buf)


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from uploaded filenames."""
    base = Path(filename).name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:180] or "document.bin"


def data_root(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    root = Path(cfg.data_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_uploaded_file(
    *,
    company_id: str,
    doc_id: str,
    filename: str,
    content: bytes,
    settings: Settings | None = None,
) -> Path:
    """Persist uploaded document bytes under `data/uploads/{company_id}/{doc_id}/`."""
    safe_name = sanitize_filename(filename)
    target_dir = data_root(settings) / "uploads" / company_id / doc_id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / safe_name
    target_path.write_bytes(content)
    return target_path


def save_page_image(
    *,
    company_id: str,
    image_id: str,
    png_bytes: bytes,
    settings: Settings | None = None,
) -> Path:
    """Save a rendered PDF page thumbnail PNG for visual citation inspection."""
    img_dir = data_root(settings) / "page_images" / company_id
    img_dir.mkdir(parents=True, exist_ok=True)
    img_path = img_dir / f"{image_id}.png"
    img_path.write_bytes(png_bytes)
    return img_path


def resolve_page_image_path(
    *,
    company_id: str,
    image_id: str,
    settings: Settings | None = None,
) -> Path | None:
    """Safely resolve a tenant-scoped page thumbnail path (prevents path traversal)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,128}", image_id):
        return None
    img_path = (data_root(settings) / "page_images" / company_id / f"{image_id}.png").resolve()
    base = (data_root(settings) / "page_images" / company_id).resolve()
    if not img_path.is_relative_to(base) or not img_path.is_file():
        return None
    return img_path


def delete_document_files(
    *,
    company_id: str,
    doc_id: str,
    image_ids: list[str] | None = None,
    settings: Settings | None = None,
) -> None:
    """Remove uploaded document folder and associated page thumbnail PNGs."""
    upload_dir = data_root(settings) / "uploads" / company_id / doc_id
    if upload_dir.exists():
        shutil.rmtree(upload_dir, ignore_errors=True)

    for image_id in image_ids or []:
        img_path = resolve_page_image_path(
            company_id=company_id, image_id=image_id, settings=settings
        )
        if img_path is not None and img_path.exists():
            img_path.unlink(missing_ok=True)
