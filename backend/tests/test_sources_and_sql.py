"""Tests for Sprint 3: Excel/CSV->Parquet->DuckDB, 5-Gate sqlglot AST Guardrails,
Fernet DB Credential Vault, rapidfuzz Value Grounding, Self-Healing SQL, and Auto-Charting.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.db.tables import User
from app.services.chart_generator import build_chart_spec
from app.services.duckdb_executor import execute_with_self_heal
from app.services.sql_safety import SQLSafetyError, validate_sql
from app.services.value_grounding import ground_filter_value


def _bearer(client: TestClient, email: str, password: str = "StrongPass!123") -> dict[str, str]:
    resp = client.post("/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Q3 Sales"
    ws.append(["Region", "Quarter", "Revenue ($)", "Late Deliveries"])
    ws.append(["APAC", "2026-07-01", "$120,000", 4])
    ws.append(["EMEA", "2026-08-01", "$95,500", 2])
    ws.append(["NA", "2026-09-01", "$150,000", 6])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_sqlglot_five_gate_ast_guardrails() -> None:
    allowed = {"sales", "orders"}

    # Safe SELECT with a column named `drop_off_rate` (proves AST > naive regex!)
    ok = validate_sql(
        "SELECT region, SUM(drop_off_rate) AS rate FROM sales GROUP BY region",
        allowed_tables=allowed,
    )
    assert ok.referenced_tables == ["sales"]
    assert "LIMIT 500" in ok.sql.upper()

    # CTEs are allowed without tripping the table allowlist
    cte_ok = validate_sql(
        "WITH top_sales AS (SELECT region, revenue FROM sales) SELECT * FROM top_sales LIMIT 10",
        allowed_tables=allowed,
    )
    assert cte_ok.referenced_tables == ["sales"]
    assert cte_ok.limit_applied == 10

    # Gate 1 & 2: Reject DROP, DELETE, stacked multi-statement, DuckDB file reads
    for bad_sql in (
        "DROP TABLE sales",
        "DELETE FROM sales WHERE region = 'APAC'",
        "SELECT * FROM sales; DROP TABLE sales",
        "SELECT * FROM read_parquet('/etc/passwd')",
    ):
        with pytest.raises(SQLSafetyError):
            validate_sql(bad_sql, allowed_tables=allowed)

    # Gate 3: Reject unlisted table & app_meta system schema probe
    with pytest.raises(SQLSafetyError, match="restricted schema"):
        validate_sql("SELECT * FROM app_meta.users", allowed_tables=allowed)
    with pytest.raises(SQLSafetyError, match="allowlist"):
        validate_sql("SELECT * FROM secret_payroll", allowed_tables=allowed)

    # Gate 4: Reject unconditional CROSS JOIN
    with pytest.raises(SQLSafetyError, match="CROSS JOIN"):
        validate_sql("SELECT * FROM sales CROSS JOIN orders", allowed_tables=allowed)

    # Gate 5: Clamp overly large LIMIT to max_rows
    clamped = validate_sql("SELECT * FROM sales LIMIT 999999", allowed_tables=allowed, max_rows=200)
    assert clamped.limit_applied == 200
    assert "LIMIT 200" in clamped.sql.upper()


def test_rapidfuzz_value_grounding_and_auto_chart_spec() -> None:
    matched, score = ground_filter_value("bengalru", ["Bengaluru", "Mumbai", "Delhi"])
    assert matched == "Bengaluru"
    assert score >= 75.0

    no_match, _ = ground_filter_value("zzzzzz", ["Bengaluru", "Mumbai"])
    assert no_match is None

    bar_spec = build_chart_spec(
        columns=["region", "total_revenue"],
        rows=[{"region": "APAC", "total_revenue": 120000}, {"region": "EMEA", "total_revenue": 95500}],
    )
    assert bar_spec is not None
    assert bar_spec["type"] == "bar"
    assert bar_spec["xKey"] == "region"
    assert bar_spec["yKeys"] == ["total_revenue"]

    line_spec = build_chart_spec(
        columns=["quarter", "revenue"],
        rows=[
            {"quarter": "2026-07-01", "revenue": 120000},
            {"quarter": "2026-08-01", "revenue": 140000},
        ],
    )
    assert line_spec is not None
    assert line_spec["type"] == "line"


def test_spreadsheet_upload_duckdb_query_tenant_isolation_and_self_heal(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    _ = seeded_users
    member_h = _bearer(client, "member@acme.test")
    viewer_h = _bearer(client, "viewer@acme.test")
    globex_viewer_h = _bearer(client, "viewer@globex.test")

    # Viewer blocked from uploading sources (RBAC)
    xlsx_bytes = _make_xlsx_bytes()
    assert (
        client.post(
            "/sources/spreadsheet",
            headers=viewer_h,
            files={
                "file": (
                    "sales_2026.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        ).status_code
        == 403
    )

    # Member uploads Excel -> auto-cleaned to Parquet + DuckDB table `sales_2026`
    up = client.post(
        "/sources/spreadsheet",
        headers=member_h,
        files={
            "file": (
                "sales_2026.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert up.status_code == 201, up.text
    src = up.json()
    source_id = src["source_id"]
    assert len(src["datasets"]) == 1
    table_name = src["datasets"][0]["table_name"]
    assert table_name == "sales_2026"
    assert src["datasets"][0]["row_count"] == 3

    # Test Parquet readability endpoint
    test_resp = client.post(f"/sources/{source_id}/test", headers=member_h)
    assert test_resp.status_code == 200
    assert test_resp.json()["ok"] is True

    # Add a business glossary alias
    alias_resp = client.post(
        f"/sources/{source_id}/aliases",
        headers=member_h,
        json={
            "table_or_operation": table_name,
            "alias": "Q3 Revenue",
            "description": "Total regional revenue in USD",
        },
    )
    assert alias_resp.status_code == 201

    # Viewer in SAME company runs guarded SQL -> gets exact math + bar chart_spec!
    q_resp = client.post(
        "/sources/query",
        headers=viewer_h,
        json={
            "sql": (
                "SELECT region, SUM(revenue) AS total_revenue "
                "FROM sales_2026 GROUP BY region ORDER BY total_revenue DESC"
            )
        },
    )
    assert q_resp.status_code == 200, q_resp.text
    q_data = q_resp.json()
    assert q_data["row_count"] == 3
    assert q_data["rows"][0]["region"] == "NA"
    assert q_data["rows"][0]["total_revenue"] == 150000
    assert q_data["chart_spec"]["type"] == "bar"

    # Prompt-injected DROP or app_meta.users query is blocked with 400
    assert (
        client.post(
            "/sources/query",
            headers=viewer_h,
            json={"sql": "SELECT * FROM app_meta.users"},
        ).status_code
        == 400
    )

    # Globex viewer CANNOT query Acme's table (strict tenant isolation)
    assert (
        client.post(
            "/sources/query",
            headers=globex_viewer_h,
            json={"sql": "SELECT * FROM sales_2026"},
        ).status_code
        == 400
    )

    # Self-Healing SQL Loop test: attempt 0 uses wrong column `rev`, attempt 1 heals to `revenue`!
    parquet_path = (
        client.get("/sources", headers=member_h).json()[0]["datasets"][0]["dataset_id"]
    )
    assert parquet_path  # dataset persisted
    # Directly verify execute_with_self_heal using the compiled Parquet on disk
    from app.db.tables import TabularDataset

    assert TabularDataset is not None
    # Verify via a quick synthetic generator that fails on attempt 0 and succeeds on attempt 1
    from pathlib import Path

    from app.core.config import get_settings

    parquet_files = list(Path(get_settings().data_dir).rglob("*.parquet"))
    assert len(parquet_files) == 1

    def _mock_llm_sql_gen(error_feedback: str | None, attempt: int) -> str:
        if attempt == 0:
            return "SELECT SUM(rev) AS total FROM sales_2026"
        assert error_feedback is not None and "rev" in error_feedback.lower()
        return "SELECT SUM(revenue) AS total FROM sales_2026"

    healed = execute_with_self_heal(
        sql_generator=_mock_llm_sql_gen,
        table_parquet_map={"sales_2026": str(parquet_files[0])},
    )
    assert healed.retry_count == 1
    assert len(healed.error_history) == 1
    assert healed.rows[0]["total"] == 365500


def test_database_source_encrypts_credentials_with_fernet_vault(
    client: TestClient,
    seeded_users: dict[str, User],
) -> None:
    _ = seeded_users
    member_h = _bearer(client, "member@acme.test")
    secret_url = "postgresql+psycopg://readonly_user:SuperSecretPass99@erp.acme.internal:5432/erp"

    resp = client.post(
        "/sources/database",
        headers=member_h,
        json={"name": "Acme ERP Read-Only", "connection_url": secret_url, "dialect": "postgresql"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert "SuperSecretPass99" not in resp.text
    assert body["credential_hint"] is not None
    assert "••••••••" in body["credential_hint"]
