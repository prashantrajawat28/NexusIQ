"""Excel (.xlsx) and CSV auto-cleaner compiling sheets into Parquet for DuckDB."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.core.config import Settings, get_settings
from app.services.storage import data_root

_IDENT_RE = re.compile(r"[^a-z0-9]+")
_MAX_SPREADSHEET_SHEETS = 10
_MAX_SPREADSHEET_ROWS = 100_000


@dataclass(frozen=True)
class CompiledSheet:
    table_name: str
    original_sheet: str
    parquet_path: str
    row_count: int
    columns: list[dict[str, str]]


def sanitize_identifier(raw: str, *, fallback: str = "col") -> str:
    """Convert any messy spreadsheet header or filename into a safe snake_case SQL identifier."""
    cleaned = _IDENT_RE.sub("_", raw.strip().lower()).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned[:64]


def _dedupe_headers(raw_headers: list[Any]) -> list[str]:
    seen: dict[str, int] = {}
    result: list[str] = []
    for idx, val in enumerate(raw_headers, start=1):
        base = sanitize_identifier(str(val or ""), fallback=f"col_{idx}")
        count = seen.get(base, 0)
        seen[base] = count + 1
        result.append(base if count == 0 else f"{base}_{count + 1}")
    return result


def _coerce_cell(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (int, float, bool)):
        return val
    text = str(val).strip()
    if text == "":
        return None
    # Try clean numeric coercion (strips commas / currency signs for financial sheets)
    numeric_candidate = text.replace(",", "")
    numeric_candidate = numeric_candidate.removeprefix("$")
    try:
        if "." in numeric_candidate:
            return float(numeric_candidate)
        return int(numeric_candidate)
    except ValueError:
        return text


def _write_rows_to_parquet(
    *,
    headers: list[str],
    rows: list[list[Any]],
    parquet_path: Path,
) -> tuple[int, list[dict[str, str]]]:
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    # Write clean normalized CSV to a temp buffer and let DuckDB infer types & write Parquet
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        padded = list(row[: len(headers)]) + [None] * max(0, len(headers) - len(row))
        writer.writerow(["" if v is None else v for v in padded])

    temp_csv = parquet_path.with_suffix(".tmp.csv")
    temp_csv.write_text(csv_buf.getvalue(), encoding="utf-8", newline="\n")

    try:
        con = duckdb.connect(":memory:")
        try:
            escaped_csv = str(temp_csv).replace("'", "''")
            escaped_parquet = str(parquet_path).replace("'", "''")
            con.execute(
                f"CREATE TABLE staged AS SELECT * FROM read_csv_auto("
                f"'{escaped_csv}', header=true, delim=',', quote='\"')"
            )
            con.execute(f"COPY staged TO '{escaped_parquet}' (FORMAT PARQUET)")
            row_count = int(con.execute("SELECT COUNT(*) FROM staged").fetchone()[0])
            desc = con.execute("DESCRIBE staged").fetchall()
            columns = [{"name": str(col[0]), "type": str(col[1])} for col in desc]
            return row_count, columns
        finally:
            con.close()
    finally:
        temp_csv.unlink(missing_ok=True)


def compile_spreadsheet_to_parquet(
    *,
    filename: str,
    content: bytes,
    company_id: str,
    source_id: str,
    settings: Settings | None = None,
) -> list[CompiledSheet]:
    """Parse `.csv` or `.xlsx` bytes, clean rows/headers, and emit Parquet files."""
    cfg = settings or get_settings()
    suffix = Path(filename).suffix.lower()
    base_name = sanitize_identifier(Path(filename).stem, fallback="dataset")
    out_dir = data_root(cfg) / "parquet" / company_id / source_id

    try:
        if suffix == ".csv":
            return _compile_csv(content=content, base_name=base_name, out_dir=out_dir)
        if suffix == ".xlsx":
            return _compile_xlsx(content=content, base_name=base_name, out_dir=out_dir)
    except (zipfile.BadZipFile, InvalidFileException, duckdb.Error, OSError, KeyError) as exc:
        raise ValueError(f"Could not parse '{filename}' as a valid spreadsheet: {exc}") from exc
    raise ValueError(f"Unsupported spreadsheet format '{suffix}'. Supported: .csv, .xlsx.")


def _compile_csv(*, content: bytes, base_name: str, out_dir: Path) -> list[CompiledSheet]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = list(csv.reader(io.StringIO(text)))
    non_empty = [row for row in reader if any(str(cell).strip() for cell in row)]
    if len(non_empty) < 2:
        raise ValueError("CSV file must contain a header row and at least one data row.")

    headers = _dedupe_headers(non_empty[0])
    if len(non_empty) - 1 > _MAX_SPREADSHEET_ROWS:
        raise ValueError(f"CSV exceeds maximum row limit ({_MAX_SPREADSHEET_ROWS:,} rows).")
    data_rows = [[_coerce_cell(c) for c in row] for row in non_empty[1:]]
    parquet_path = out_dir / f"{base_name}.parquet"
    row_count, columns = _write_rows_to_parquet(
        headers=headers, rows=data_rows, parquet_path=parquet_path
    )
    return [
        CompiledSheet(
            table_name=base_name,
            original_sheet="csv",
            parquet_path=str(parquet_path),
            row_count=row_count,
            columns=columns,
        )
    ]


def _compile_xlsx(*, content: bytes, base_name: str, out_dir: Path) -> list[CompiledSheet]:
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    compiled: list[CompiledSheet] = []
    try:
        sheet_names = wb.sheetnames[:_MAX_SPREADSHEET_SHEETS]
        multi_sheet = len(sheet_names) > 1
        for sheet_name in sheet_names:
            ws = wb[sheet_name]
            raw_rows: list[list[Any]] = []
            for row in ws.iter_rows(values_only=True):
                if any(cell is not None and str(cell).strip() != "" for cell in row):
                    raw_rows.append(list(row))
                    if len(raw_rows) > _MAX_SPREADSHEET_ROWS + 1:
                        raise ValueError(
                            f"Sheet '{sheet_name}' exceeds maximum row limit ({_MAX_SPREADSHEET_ROWS:,} rows)."
                        )
            if len(raw_rows) < 2:
                continue

            headers = _dedupe_headers(raw_rows[0])
            data_rows = [[_coerce_cell(c) for c in row] for row in raw_rows[1:]]
            sheet_slug = sanitize_identifier(sheet_name, fallback="sheet")
            table_name = f"{base_name}_{sheet_slug}" if multi_sheet else base_name
            parquet_path = out_dir / f"{table_name}.parquet"
            row_count, columns = _write_rows_to_parquet(
                headers=headers, rows=data_rows, parquet_path=parquet_path
            )
            compiled.append(
                CompiledSheet(
                    table_name=table_name,
                    original_sheet=sheet_name,
                    parquet_path=str(parquet_path),
                    row_count=row_count,
                    columns=columns,
                )
            )
    finally:
        wb.close()

    if not compiled:
        raise ValueError("Excel workbook contains no sheets with header + data rows.")
    return compiled
