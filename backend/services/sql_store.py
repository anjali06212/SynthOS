"""SQLite-backed tabular store for CSV/Excel ingestion and strict read-only Text-to-SQL."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_SQL_DB_PATH = Path(os.getenv("SYNTHOS_SQL_DB_PATH", "sql_database/synthos_tables.db"))
MAX_SQL_ROWS = 100

_FORBIDDEN_SQL_RE = re.compile(
    r"\b("
    r"INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|ATTACH|DETACH|"
    r"PRAGMA|VACUUM|REINDEX|GRANT|REVOKE|MERGE|EXEC|EXECUTE|LOAD_EXTENSION"
    r")\b",
    re.IGNORECASE,
)

_COMMENT_RE = re.compile(r"(--|/\*|\*/)")
_LIMIT_RE = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)
_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9_]+")


def _get_db_path(db_path: Path | None = None) -> Path:
    path = db_path or DEFAULT_SQL_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _sanitize_identifier(raw: str, fallback: str = "col") -> str:
    cleaned = _SAFE_IDENT_RE.sub("_", raw.strip().lower()).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned[:60]


def _ensure_meta_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS _synthos_tables (
            table_name TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            collection_id TEXT NOT NULL,
            item_id TEXT NOT NULL,
            source_name TEXT NOT NULL,
            columns_json TEXT NOT NULL,
            row_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def make_table_name(source_name: str, item_id: str) -> str:
    stem = Path(source_name).stem
    base = _sanitize_identifier(stem, fallback="table")
    suffix = _sanitize_identifier(item_id.replace("-", "")[:8], fallback="tbl")
    return f"{base}_{suffix}"


def _read_tabular_bytes(raw_bytes: bytes, source_type: str) -> pd.DataFrame:
    if source_type == "csv":
        return pd.read_csv(io.BytesIO(raw_bytes))
    if source_type == "xlsx":
        return pd.read_excel(io.BytesIO(raw_bytes))
    raise ValueError(f"Unsupported tabular source_type: {source_type}")


def ingest_tabular_file(
    *,
    project_id: str,
    collection_id: str,
    item_id: str,
    filename: str,
    source_type: str,
    raw_bytes: bytes,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Ingest a CSV or XLSX file into SQLite and return schema metadata + text summary."""
    df = _read_tabular_bytes(raw_bytes, source_type)
    if df.empty and len(df.columns) == 0:
        raise ValueError("The uploaded spreadsheet contains no rows or columns.")

    # Normalize column names uniquely for clean SQL generation
    seen: dict[str, int] = {}
    new_cols: list[str] = []
    for i, col in enumerate(df.columns):
        base = _sanitize_identifier(str(col), fallback=f"col_{i}")
        count = seen.get(base, 0)
        seen[base] = count + 1
        new_cols.append(f"{base}_{count}" if count > 0 else base)
    df.columns = new_cols

    table_name = make_table_name(filename, item_id)
    columns_meta = [{"name": col, "dtype": str(df[col].dtype)} for col in df.columns]
    row_count = int(len(df))

    path = _get_db_path(db_path)
    with sqlite3.connect(str(path)) as conn:
        _ensure_meta_table(conn)
        df.to_sql(table_name, conn, if_exists="replace", index=False)
        conn.execute(
            """
            INSERT OR REPLACE INTO _synthos_tables
                (table_name, project_id, collection_id, item_id, source_name, columns_json, row_count)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                table_name,
                project_id,
                collection_id,
                item_id,
                filename,
                json.dumps(columns_meta),
                row_count,
            ),
        )
        conn.commit()

    sample_md = df.head(5).to_string(index=False) if row_count > 0 else "(0 rows)"
    col_desc = ", ".join(f"{c['name']} ({c['dtype']})" for c in columns_meta)
    summary_text = (
        f"Tabular dataset: {filename}\n"
        f"SQL table name: {table_name}\n"
        f"Row count: {row_count}\n"
        f"Columns: {col_desc}\n"
        f"Sample rows:\n{sample_md}"
    )

    return {
        "table_name": table_name,
        "columns": columns_meta,
        "row_count": row_count,
        "summary_text": summary_text,
    }


def list_project_tables(project_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    path = db_path or DEFAULT_SQL_DB_PATH
    if not path.exists():
        return []
    try:
        with sqlite3.connect(str(path)) as conn:
            conn.row_factory = sqlite3.Row
            _ensure_meta_table(conn)
            rows = conn.execute(
                """
                SELECT table_name, collection_id, item_id, source_name, columns_json, row_count
                FROM _synthos_tables
                WHERE project_id = ?
                ORDER BY created_at DESC
                """,
                (project_id,),
            ).fetchall()
    except sqlite3.Error as exc:
        logger.warning("list_project_tables failed: %s", exc)
        return []

    tables: list[dict[str, Any]] = []
    for r in rows:
        tables.append(
            {
                "table_name": r["table_name"],
                "collection_id": r["collection_id"],
                "item_id": r["item_id"],
                "source_name": r["source_name"],
                "columns": json.loads(r["columns_json"]),
                "row_count": r["row_count"],
            }
        )
    return tables


def get_schema_summary(tables: list[dict[str, Any]]) -> str:
    if not tables:
        return "(no tabular tables available)"
    lines = []
    for t in tables:
        cols = ", ".join(f"{c['name']} {c['dtype']}" for c in t.get("columns", []))
        lines.append(
            f"- Table `{t['table_name']}` (source: {t['source_name']}, rows: {t['row_count']}): ({cols})"
        )
    return "\n".join(lines)


def delete_table_for_item(item_id: str, db_path: Path | None = None) -> None:
    path = db_path or DEFAULT_SQL_DB_PATH
    if not path.exists():
        return
    with sqlite3.connect(str(path)) as conn:
        _ensure_meta_table(conn)
        rows = conn.execute(
            "SELECT table_name FROM _synthos_tables WHERE item_id = ?",
            (item_id,),
        ).fetchall()
        for (table_name,) in rows:
            safe_name = _sanitize_identifier(table_name)
            conn.execute(f'DROP TABLE IF EXISTS "{safe_name}"')
        conn.execute("DELETE FROM _synthos_tables WHERE item_id = ?", (item_id,))
        conn.commit()


def validate_readonly_sql(sql: str, max_rows: int = MAX_SQL_ROWS) -> str:
    """
    Strictly validate that a SQL query is a single read-only SELECT (or WITH ... SELECT)
    statement with no DDL/DML keywords, no comments, and an enforced LIMIT cap.
    """
    if not sql or not sql.strip():
        raise ValueError("SQL query is empty.")

    cleaned = sql.strip()
    # Strip markdown code fences if an LLM wrapped the output
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    # Allow a single trailing semicolon, reject multi-statement semicolons
    if cleaned.endswith(";"):
        cleaned = cleaned[:-1].strip()
    if ";" in cleaned:
        raise ValueError("Only a single SELECT statement is allowed.")

    if _COMMENT_RE.search(cleaned):
        raise ValueError("SQL comments are not permitted.")

    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("Only read-only SELECT queries are permitted.")

    forbidden_match = _FORBIDDEN_SQL_RE.search(cleaned)
    if forbidden_match:
        raise ValueError(f"Disallowed SQL keyword detected: {forbidden_match.group(1).upper()}.")

    limit_match = _LIMIT_RE.search(cleaned)
    if limit_match:
        requested = int(limit_match.group(1))
        if requested > max_rows:
            cleaned = _LIMIT_RE.sub(f"LIMIT {max_rows}", cleaned, count=1)
    else:
        cleaned = f"{cleaned} LIMIT {max_rows}"

    return cleaned


def execute_readonly_sql(
    sql: str,
    *,
    allowed_tables: set[str] | None = None,
    max_rows: int = MAX_SQL_ROWS,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and execute a read-only SELECT query against SQLite."""
    safe_sql = validate_readonly_sql(sql, max_rows=max_rows)
    path = db_path or DEFAULT_SQL_DB_PATH
    if not path.exists():
        raise FileNotFoundError("No tabular database has been created yet.")

    if allowed_tables is not None:
        lower_sql = safe_sql.lower()
        if not any(t.lower() in lower_sql for t in allowed_tables):
            raise ValueError("Query does not reference any authorized project table.")

    # Open in read-only URI mode for defense-in-depth
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=5.0) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(safe_sql)
        columns = [desc[0] for desc in (cursor.description or [])]
        raw_rows = cursor.fetchmany(max_rows)
        rows = [[row[col] for col in columns] for row in raw_rows]

    return {
        "sql": safe_sql,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
    }


def format_rows_as_markdown(columns: list[str], rows: list[list[Any]], max_display: int = 25) -> str:
    if not columns:
        return "(no columns returned)"
    header = "| " + " | ".join(str(c) for c in columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    body_rows = rows[:max_display]
    lines = [header, sep]
    for r in body_rows:
        lines.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    if len(rows) > max_display:
        lines.append(f"\n*(Showing first {max_display} of {len(rows)} rows.)*")
    return "\n".join(lines)
