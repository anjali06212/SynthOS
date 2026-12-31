"""LangGraph node for safe, read-only Text-to-SQL over uploaded CSV/Excel tables."""

from __future__ import annotations

import logging
from typing import Any

from config.models import get_gemini_response
from graph.state import RAGState
from services.sql_store import (
    execute_readonly_sql,
    format_rows_as_markdown,
    get_schema_summary,
    list_project_tables,
    validate_readonly_sql,
)

logger = logging.getLogger(__name__)

SQL_GEN_PROMPT = """You are the Text-to-SQL generator for SynthOS.
Generate a single SQLite read-only SELECT query that accurately answers the user's question using ONLY the tables and columns listed below.

Available tables:
{schema}

Rules:
- Output ONLY the SQL query (no explanation, no markdown fences).
- Must be a single SELECT (or WITH ... SELECT) statement.
- Never use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, PRAGMA, or comments.
- Always qualify column names accurately and include LIMIT 100 at most.

User question:
{query}"""


def sql_node(state: RAGState) -> dict[str, Any]:
    project_id = state["project_id"]
    query = state["query"]
    user_id = state.get("user_id")

    tables = list_project_tables(project_id)
    if not tables:
        logger.info("sql_node: no tabular tables found for project %s", project_id)
        return {
            "needs_retrieval": True,
            "route": "retrieve",
            "sql_result": None,
        }

    schema_text = get_schema_summary(tables)
    allowed_tables = {t["table_name"] for t in tables}

    prompt = SQL_GEN_PROMPT.format(schema=schema_text, query=query)
    try:
        raw_sql = get_gemini_response(
            [{"role": "user", "content": prompt}],
            temperature=0.0,
            user_id=user_id,
        )
        safe_sql = validate_readonly_sql(raw_sql)
        result = execute_readonly_sql(safe_sql, allowed_tables=allowed_tables)
        logger.info(
            "sql_node: executed SQL (%d rows): %s",
            result["row_count"],
            result["sql"],
        )

        # Build a synthetic context chunk so generate_node cites the SQL result cleanly
        markdown_table = format_rows_as_markdown(result["columns"], result["rows"])
        primary_table = tables[0]
        sql_chunk = {
            "source_name": primary_table["source_name"],
            "collection_id": primary_table.get("collection_id"),
            "item_id": primary_table.get("item_id"),
            "content": (
                f"SQL Query executed: {result['sql']}\n"
                f"Row count: {result['row_count']}\n\n"
                f"{markdown_table}"
            ),
            "source_type": "sql",
        }
        return {
            "sql_query": result["sql"],
            "sql_result": result,
            "context_chunks": [sql_chunk],
            "needs_retrieval": False,
            "validation_passed": True,
        }
    except Exception as exc:
        logger.warning("sql_node: failed (%s); falling back to document retrieval", exc)
        return {
            "sql_result": {"error": str(exc), "columns": [], "rows": [], "row_count": 0, "sql": None},
            "needs_retrieval": True,
            "route": "retrieve",
        }
