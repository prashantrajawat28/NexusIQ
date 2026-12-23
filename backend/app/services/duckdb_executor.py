"""Isolated per-tenant DuckDB Parquet executor with 5-gate AST validation
and V2 Self-Healing SQL retry loop.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb

from app.services.sql_safety import SQLSafetyError, validate_sql


@dataclass(frozen=True)
class SQLExecutionResult:
    sql: str
    referenced_tables: list[str]
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    retry_count: int = 0
    error_history: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.error_history is None:
            object.__setattr__(self, "error_history", [])


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def execute_duckdb_query(
    *,
    raw_sql: str,
    table_parquet_map: dict[str, str],
    max_rows: int = 500,
    timeout_seconds: float = 5.0,
) -> SQLExecutionResult:
    """Validate SQL through `sqlglot` AST gates and execute inside a locked-down DuckDB sandbox."""
    allowed_tables = set(table_parquet_map.keys())
    validated = validate_sql(
        raw_sql,
        allowed_tables=allowed_tables,
        dialect="duckdb",
        max_rows=max_rows,
    )

    con = duckdb.connect(":memory:")
    timer: threading.Timer | None = None
    try:
        loaded_tables: set[str] = set()
        for table_name in validated.referenced_tables:
            parquet_path = table_parquet_map.get(table_name)
            if not parquet_path or not Path(parquet_path).is_file():
                raise SQLSafetyError(
                    f"Dataset file for table '{table_name}' is unavailable on disk. Please re-upload the spreadsheet."
                )
            escaped_path = str(parquet_path).replace("'", "''")
            escaped_table = table_name.replace('"', '""')
            con.execute(
                f'CREATE TABLE "{escaped_table}" AS SELECT * FROM read_parquet(\'{escaped_path}\')'
            )
            loaded_tables.add(table_name)

        # Lock down DuckDB BEFORE running validated SQL: zero filesystem/network access + resource caps
        con.execute("SET memory_limit = '64MB'")
        con.execute("SET threads = 1")
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")

        timer = threading.Timer(timeout_seconds, con.interrupt)
        timer.daemon = True
        timer.start()

        cursor = con.execute(validated.sql)
        col_names = [desc[0] for desc in (cursor.description or [])]
        raw_rows = cursor.fetchall()
        rows = [
            {col: _json_safe(val) for col, val in zip(col_names, r, strict=False)}
            for r in raw_rows
        ]
        return SQLExecutionResult(
            sql=validated.sql,
            referenced_tables=validated.referenced_tables,
            columns=col_names,
            rows=rows,
            row_count=len(rows),
            retry_count=0,
            error_history=[],
        )
    finally:
        if timer is not None:
            timer.cancel()
        con.close()


def execute_with_self_heal(
    *,
    sql_generator: Callable[[str | None, int], str],
    table_parquet_map: dict[str, str],
    max_retries: int = 3,
    max_rows: int = 500,
) -> SQLExecutionResult:
    """V2 Self-Healing SQL Loop: feeds AST or DuckDB errors back up to `max_retries` times."""
    error_history: list[str] = []
    last_error: str | None = None

    for attempt in range(max_retries + 1):
        candidate_sql = sql_generator(last_error, attempt)
        try:
            res = execute_duckdb_query(
                raw_sql=candidate_sql,
                table_parquet_map=table_parquet_map,
                max_rows=max_rows,
            )
            return SQLExecutionResult(
                sql=res.sql,
                referenced_tables=res.referenced_tables,
                columns=res.columns,
                rows=res.rows,
                row_count=res.row_count,
                retry_count=attempt,
                error_history=list(error_history),
            )
        except (SQLSafetyError, duckdb.Error) as exc:
            last_error = str(exc)
            error_history.append(f"Attempt {attempt + 1}: {last_error}")

    raise SQLSafetyError(
        f"SQL execution failed after {max_retries + 1} attempts. Last error: {last_error}"
    )
