"""Data Sources, Excel/CSV-to-Parquet DuckDB onboarding, Encrypted DB Vault,
Business Glossary (`source_aliases`), and Guarded SQL execution (`POST /sources/query`).
"""

from __future__ import annotations

import ipaddress
import shutil
import socket
import uuid
from pathlib import Path

import duckdb
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas import (
    DatabaseSourceCreateRequest,
    DataSourcePublic,
    SourceAliasCreateRequest,
    SourceAliasPublic,
    SourceStatusUpdate,
    SourceTestResponse,
    SQLQueryRequest,
    SQLQueryResponse,
    TabularDatasetPublic,
)
from app.core.config import get_settings
from app.core.crypto import SecretVault, mask_hint
from app.core.logging import sanitize_error
from app.core.permissions import require_chat, require_manage_sources
from app.db.session import get_db
from app.db.tables import DataSource, SourceAlias, SourceCredential, TabularDataset, User
from app.services.audit import extract_client_ip, record_audit_event
from app.services.chart_generator import build_chart_spec
from app.services.duckdb_executor import execute_duckdb_query
from app.services.sql_safety import SQLSafetyError
from app.services.storage import data_root, read_upload_limited, sanitize_filename
from app.services.tabular_loader import compile_spreadsheet_to_parquet
from app.services.url_importer import URLImportError, _validate_ip_address

router = APIRouter(prefix="/sources", tags=["sources"])

_ALLOWED_DB_BACKENDS = frozenset({"postgresql", "mysql", "mariadb", "mssql", "oracle"})


def _require_admin_for_db_source(actor: User) -> None:
    if actor.role not in {"admin", "super_admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can connect or test external database sources.",
        )


def _validate_database_connection_url(conn_url: str, *, resolve_dns: bool) -> None:
    """Block SQLite local files, localhost, and non-public/RFC1918 targets (SSRF defense)."""
    try:
        url = make_url(conn_url.strip())
    except ArgumentError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid database connection URL.",
        ) from exc

    backend = (url.get_backend_name() or "").lower()
    if backend not in _ALLOWED_DB_BACKENDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported or disallowed database driver '{backend}'. SQLite/local file connectors are blocked.",
        )

    host = (url.host or "").strip().lower()
    if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Database host must be a non-local remote hostname or public IP.",
        )

    # Check literal IP immediately
    parsed_ip = None
    try:
        parsed_ip = ipaddress.ip_address(host)
    except ValueError:
        parsed_ip = None

    if parsed_ip is not None:
        try:
            _validate_ip_address(host)
        except URLImportError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return

    if resolve_dns:
        port = url.port or 5432
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Could not resolve database hostname '{host}'.",
            ) from exc
        if not infos:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Database hostname '{host}' did not resolve to any IP.",
            )
        for info in infos:
            if info[4]:
                try:
                    _validate_ip_address(str(info[4][0]))
                except URLImportError as exc:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                    ) from exc


def _to_source_public(db: Session, src: DataSource) -> DataSourcePublic:
    cred = db.scalar(select(SourceCredential).where(SourceCredential.source_id == src.source_id))
    datasets = list(
        db.scalars(
            select(TabularDataset)
            .where(TabularDataset.source_id == src.source_id)
            .order_by(TabularDataset.id.asc())
        ).all()
    )
    return DataSourcePublic(
        source_id=src.source_id,
        company_id=src.company_id,
        name=src.name,
        source_type=src.source_type,
        status=src.status,
        credential_hint=cred.hint if cred is not None else None,
        discovered_schema=src.discovered_schema or {},
        datasets=[TabularDatasetPublic.model_validate(d) for d in datasets],
        created_at=src.created_at,
        updated_at=src.updated_at,
    )


def _get_scoped_source(db: Session, actor: User, source_id: str) -> DataSource:
    src = db.scalar(
        select(DataSource).where(
            DataSource.source_id == source_id,
            DataSource.company_id == actor.company_id,
        )
    )
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found.")
    return src


@router.get("", response_model=list[DataSourcePublic])
def list_sources(
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> list[DataSourcePublic]:
    """List all connected spreadsheets, databases, and APIs for the actor's company."""
    rows = list(
        db.scalars(
            select(DataSource)
            .where(DataSource.company_id == actor.company_id)
            .order_by(DataSource.created_at.desc(), DataSource.id.desc())
        ).all()
    )
    return [_to_source_public(db, src) for src in rows]


@router.post(
    "/spreadsheet",
    response_model=DataSourcePublic,
    status_code=status.HTTP_201_CREATED,
)
async def upload_spreadsheet(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> DataSourcePublic:
    """Clean uploaded `.csv`/`.xlsx`, compile sheets to Parquet, and register for DuckDB."""
    settings = get_settings()
    safe_name = sanitize_filename(file.filename or "dataset.csv")
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await read_upload_limited(
        file, max_bytes=max_bytes, max_mb_label=settings.max_upload_size_mb
    )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded spreadsheet is empty."
        )

    source_id = f"src_{uuid.uuid4().hex[:16]}"
    try:
        sheets = compile_spreadsheet_to_parquet(
            filename=safe_name,
            content=content,
            company_id=actor.company_id,
            source_id=source_id,
            settings=settings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    existing_tables = set(
        db.scalars(
            select(TabularDataset.table_name).where(TabularDataset.company_id == actor.company_id)
        ).all()
    )

    discovered_tables: dict[str, object] = {}
    src = DataSource(
        company_id=actor.company_id,
        source_id=source_id,
        name=(name or Path(safe_name).stem).strip()[:255],
        source_type="tabular",
        status="active",
        config={"original_filename": safe_name},
        discovered_schema={},
    )
    db.add(src)
    db.flush()

    for sheet in sheets:
        table_name = sheet.table_name
        if table_name in existing_tables:
            table_name = f"{table_name}_{uuid.uuid4().hex[:6]}"
        existing_tables.add(table_name)

        ds = TabularDataset(
            company_id=actor.company_id,
            dataset_id=f"ds_{uuid.uuid4().hex[:16]}",
            source_id=source_id,
            table_name=table_name,
            original_sheet=sheet.original_sheet,
            parquet_path=sheet.parquet_path,
            row_count=sheet.row_count,
            columns=sheet.columns,
        )
        db.add(ds)
        discovered_tables[table_name] = {
            "row_count": sheet.row_count,
            "columns": sheet.columns,
        }

    src.discovered_schema = {"tables": discovered_tables}

    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="source.spreadsheet.upload",
        resource_type="data_source",
        resource_id=source_id,
        details={"filename": safe_name, "tables": list(discovered_tables.keys())},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(src)
    return _to_source_public(db, src)


@router.post(
    "/database",
    response_model=DataSourcePublic,
    status_code=status.HTTP_201_CREATED,
)
def connect_database(
    payload: DatabaseSourceCreateRequest,
    request: Request,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> DataSourcePublic:
    """Register an external read-only SQL database with Fernet-encrypted credentials."""
    _require_admin_for_db_source(actor)
    _validate_database_connection_url(payload.connection_url, resolve_dns=False)
    settings = get_settings()
    vault = SecretVault.from_settings(settings)
    encrypted_secret = vault.encrypt_json({"connection_url": payload.connection_url})
    hint = mask_hint(payload.connection_url, prefix_len=4, suffix_len=4)

    source_id = f"src_{uuid.uuid4().hex[:16]}"
    src = DataSource(
        company_id=actor.company_id,
        source_id=source_id,
        name=payload.name.strip(),
        source_type="database",
        status="active",
        config={"dialect": payload.dialect, "read_only": True},
        discovered_schema={},
    )
    db.add(src)
    db.flush()

    cred = SourceCredential(
        source_id=source_id,
        auth_type="connection_url",
        scheme="fernet_v1",
        secret=encrypted_secret,
        hint=hint,
    )
    db.add(cred)

    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="source.database.connect",
        resource_type="data_source",
        resource_id=source_id,
        details={"name": src.name, "dialect": payload.dialect, "hint": hint},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()
    db.refresh(src)
    return _to_source_public(db, src)


@router.post("/{source_id}/test", response_model=SourceTestResponse)
def test_source(
    source_id: str,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> SourceTestResponse:
    """Verify connectivity / Parquet readability for a registered data source."""
    src = _get_scoped_source(db, actor, source_id)

    if src.source_type == "tabular":
        datasets = list(
            db.scalars(
                select(TabularDataset).where(TabularDataset.source_id == src.source_id)
            ).all()
        )
        discovered: list[str] = []
        con = duckdb.connect(":memory:")
        try:
            for ds in datasets:
                if not Path(ds.parquet_path).is_file():
                    return SourceTestResponse(
                        source_id=source_id,
                        ok=False,
                        detail=f"Parquet file missing for table '{ds.table_name}'.",
                    )
                escaped = ds.parquet_path.replace("'", "''")
                con.execute(f"SELECT COUNT(*) FROM read_parquet('{escaped}')").fetchone()
                discovered.append(ds.table_name)
        finally:
            con.close()
        return SourceTestResponse(
            source_id=source_id,
            ok=True,
            detail=f"Verified {len(discovered)} Parquet dataset(s) via DuckDB.",
            tables_discovered=discovered,
        )

    if src.source_type == "database":
        _require_admin_for_db_source(actor)
        cred = db.scalar(
            select(SourceCredential).where(SourceCredential.source_id == src.source_id)
        )
        if cred is None:
            return SourceTestResponse(
                source_id=source_id, ok=False, detail="Missing encrypted credential."
            )
        vault = SecretVault.from_settings(get_settings())
        secret_data = vault.decrypt_json(cred.secret)
        conn_url = str(secret_data["connection_url"])
        _validate_database_connection_url(conn_url, resolve_dns=True)
        parsed_url = make_url(conn_url)
        connect_args: dict[str, object] = {}
        if parsed_url.get_backend_name() == "postgresql":
            connect_args = {
                "connect_timeout": 5,
                "options": "-c default_transaction_read_only=on -c statement_timeout=5000",
            }
        elif parsed_url.get_backend_name() in {"mysql", "mariadb"}:
            connect_args = {"connect_timeout": 5}
        engine = create_engine(conn_url, pool_pre_ping=True, connect_args=connect_args)
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return SourceTestResponse(
                source_id=source_id, ok=True, detail="Read-only database connection verified."
            )
        except (SQLAlchemyError, OSError) as exc:
            return SourceTestResponse(
                source_id=source_id,
                ok=False,
                detail=f"Connection failed: {sanitize_error(exc)}",
            )
        finally:
            engine.dispose()

    return SourceTestResponse(source_id=source_id, ok=True, detail="Source registered.")


@router.patch("/{source_id}/status", response_model=DataSourcePublic)
def update_source_status(
    source_id: str,
    payload: SourceStatusUpdate,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> DataSourcePublic:
    src = _get_scoped_source(db, actor, source_id)
    src.status = payload.status
    db.commit()
    db.refresh(src)
    return _to_source_public(db, src)


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(
    source_id: str,
    request: Request,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> None:
    """Purge data source, encrypted credentials, Parquet files, and business aliases."""
    src = _get_scoped_source(db, actor, source_id)
    parquet_dir = data_root(get_settings()) / "parquet" / actor.company_id / src.source_id
    if parquet_dir.exists():
        shutil.rmtree(parquet_dir, ignore_errors=True)

    db.delete(src)
    record_audit_event(
        db,
        company_id=actor.company_id,
        actor_user_id=actor.id,
        actor_email=actor.email,
        action="source.delete",
        resource_type="data_source",
        resource_id=source_id,
        details={"name": src.name, "source_type": src.source_type},
        ip_address=extract_client_ip(request),
        commit=False,
    )
    db.commit()


# --- Business Glossary (`source_aliases`) ---


@router.get("/{source_id}/aliases", response_model=list[SourceAliasPublic])
def list_aliases(
    source_id: str,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> list[SourceAlias]:
    src = _get_scoped_source(db, actor, source_id)
    return list(
        db.scalars(
            select(SourceAlias)
            .where(SourceAlias.source_id == src.source_id)
            .order_by(SourceAlias.id.asc())
        ).all()
    )


@router.post(
    "/{source_id}/aliases",
    response_model=SourceAliasPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_alias(
    source_id: str,
    payload: SourceAliasCreateRequest,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> SourceAlias:
    src = _get_scoped_source(db, actor, source_id)
    alias_row = SourceAlias(
        company_id=actor.company_id,
        source_id=src.source_id,
        table_or_operation=payload.table_or_operation.strip(),
        alias=payload.alias.strip(),
        description=payload.description.strip(),
    )
    db.add(alias_row)
    db.commit()
    db.refresh(alias_row)
    return alias_row


@router.delete("/{source_id}/aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alias(
    source_id: str,
    alias_id: int,
    actor: User = Depends(require_manage_sources),
    db: Session = Depends(get_db),
) -> None:
    src = _get_scoped_source(db, actor, source_id)
    alias_row = db.scalar(
        select(SourceAlias).where(
            SourceAlias.id == alias_id,
            SourceAlias.source_id == src.source_id,
        )
    )
    if alias_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alias not found.")
    db.delete(alias_row)
    db.commit()


# --- Guarded Analytical SQL Execution (`POST /sources/query`) ---


@router.post("/query", response_model=SQLQueryResponse)
def run_guarded_sql(
    payload: SQLQueryRequest,
    actor: User = Depends(require_chat),
    db: Session = Depends(get_db),
) -> SQLQueryResponse:
    """Execute a 5-gate `sqlglot`-validated read-only SQL query over active tenant Parquet tables."""
    datasets = list(
        db.scalars(
            select(TabularDataset)
            .join(DataSource, DataSource.source_id == TabularDataset.source_id)
            .where(
                TabularDataset.company_id == actor.company_id,
                DataSource.status == "active",
            )
        ).all()
    )
    table_map = {ds.table_name: ds.parquet_path for ds in datasets}
    if not table_map:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active tabular datasets available for this company.",
        )

    try:
        result = execute_duckdb_query(
            raw_sql=payload.sql,
            table_parquet_map=table_map,
            max_rows=payload.max_rows,
        )
    except SQLSafetyError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except duckdb.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"SQL execution error: {exc}",
        ) from exc

    chart_spec = build_chart_spec(columns=result.columns, rows=result.rows)
    return SQLQueryResponse(
        sql=result.sql,
        referenced_tables=result.referenced_tables,
        columns=result.columns,
        rows=result.rows,
        row_count=result.row_count,
        chart_spec=chart_spec,
    )
