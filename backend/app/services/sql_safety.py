"""5-Gate `sqlglot` AST SQL Guardrail for Zero-Trust Read-Only Text-to-SQL.

Gates enforced deterministically before ANY SQL reaches DuckDB or external SQL:
  1. Single statement only; root must be SELECT / UNION (optional WITH CTEs).
  2. Zero DDL/DML/system nodes anywhere in the AST (no DROP, DELETE, UPDATE,
     INSERT, ALTER, CREATE, COPY, ATTACH, PRAGMA, GRANT, or file-read functions).
  3. Strict table allowlist: every referenced table (excluding declared CTEs)
     must belong to this tenant's active allowlist; system/app_meta schemas blocked.
  4. Join safety: reject unconditional CROSS JOINs (Cartesian explosions).
  5. Automatic LIMIT enforcement/clamping (`max_rows`, default 500).
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

_FORBIDDEN_NODE_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Command,
    exp.Grant,
    exp.Revoke,
    exp.Merge,
    exp.Copy,
    exp.Pragma,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Attach,
    exp.Detach,
    exp.LoadData,
)

_FORBIDDEN_SCHEMAS = frozenset({"app_meta", "pg_catalog", "information_schema", "sys", "mysql"})

# DuckDB table-valued file/system functions that could read host disk if abused
_FORBIDDEN_FUNCTIONS = frozenset(
    {
        "read_csv",
        "read_csv_auto",
        "read_parquet",
        "read_json",
        "read_json_auto",
        "read_text",
        "read_blob",
        "glob",
        "duckdb_settings",
        "duckdb_secrets",
        "pg_read_file",
    }
)


class SQLSafetyError(ValueError):
    """Raised whenever a generated or user SQL query violates a guardrail gate."""


@dataclass(frozen=True)
class ValidatedSQL:
    sql: str
    referenced_tables: list[str]
    limit_applied: int


def validate_sql(
    raw_sql: str,
    *,
    allowed_tables: set[str] | frozenset[str],
    dialect: str = "duckdb",
    max_rows: int = 500,
) -> ValidatedSQL:
    """Parse and validate SQL through all 5 AST gates, returning safe transpiled SQL."""
    cleaned = raw_sql.strip()
    if not cleaned:
        raise SQLSafetyError("SQL query is empty.")

    try:
        statements = [stmt for stmt in sqlglot.parse(cleaned, read=dialect) if stmt is not None]
    except ParseError as exc:
        raise SQLSafetyError(f"SQL syntax error: {exc}") from exc

    # Gate 1: Single statement, strictly SELECT / UNION
    if len(statements) != 1:
        raise SQLSafetyError("Only a single read-only SQL statement is allowed.")

    ast = statements[0]
    if not isinstance(ast, (exp.Select, exp.Union)):
        raise SQLSafetyError(
            f"Only read-only SELECT queries are permitted (got {type(ast).__name__})."
        )

    # Gate 2: Reject any DDL/DML/system node or host-file function anywhere in tree
    for forbidden in _FORBIDDEN_NODE_TYPES:
        if ast.find(forbidden) is not None:
            raise SQLSafetyError(f"Forbidden SQL operation detected: {forbidden.__name__}.")

    for func_node in ast.find_all(exp.Anonymous):
        if func_node.name.lower() in _FORBIDDEN_FUNCTIONS:
            raise SQLSafetyError(f"Forbidden SQL function detected: '{func_node.name}'.")
    for func_node in ast.find_all(exp.Func):
        if func_node.sql_name().lower() in _FORBIDDEN_FUNCTIONS:
            raise SQLSafetyError(f"Forbidden SQL function detected: '{func_node.sql_name()}'.")

    # Gate 3: Strict Table Allowlist (excluding CTE aliases declared inside WITH)
    cte_names = {cte.alias_or_name.lower() for cte in ast.find_all(exp.CTE) if cte.alias_or_name}
    allowed_lower = {t.lower() for t in allowed_tables}
    referenced: list[str] = []

    for table in ast.find_all(exp.Table):
        schema_name = (table.db or "").strip().lower()
        if schema_name in _FORBIDDEN_SCHEMAS:
            raise SQLSafetyError(f"Access to restricted schema '{schema_name}' is forbidden.")

        table_name = (table.name or "").strip().lower()
        if not table_name:
            continue
        if table_name in cte_names:
            continue
        if table_name not in allowed_lower:
            raise SQLSafetyError(
                f"Table '{table.name}' is not in this tenant's authorized allowlist."
            )
        if table_name not in referenced:
            referenced.append(table_name)

    if not referenced:
        raise SQLSafetyError("Query must reference at least one authorized table.")

    # Gate 4: Join Safety — block unconditional CROSS JOINs
    for join in ast.find_all(exp.Join):
        kind = (join.args.get("kind") or "").upper()
        has_condition = bool(join.args.get("on") or join.args.get("using"))
        if kind == "CROSS" or (not has_condition and kind != "NATURAL"):
            raise SQLSafetyError("Unconditional CROSS JOIN is blocked to prevent row explosion.")

    # Gate 5: Automatic LIMIT injection or clamping
    existing_limit = ast.args.get("limit")
    applied_limit = max_rows
    if existing_limit is not None and isinstance(existing_limit.expression, exp.Literal):
        try:
            requested = int(existing_limit.expression.this)
            if requested <= 0:
                raise SQLSafetyError("LIMIT must be a positive integer.")
            if requested > max_rows:
                ast.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
                applied_limit = max_rows
            else:
                applied_limit = requested
        except ValueError:
            ast.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
            applied_limit = max_rows
    else:
        ast.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        applied_limit = max_rows

    safe_sql = ast.sql(dialect=dialect)
    return ValidatedSQL(
        sql=safe_sql,
        referenced_tables=referenced,
        limit_applied=applied_limit,
    )
