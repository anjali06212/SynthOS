import logging

from database.db import get_supabase
from graph.state import RAGState
from services.rag_llm import decide_route
from services.sql_store import list_project_tables

logger = logging.getLogger(__name__)


def _project_has_active_sources(project_id: str) -> bool:
    """Fast check to bypass the extra LLM router call when a project has no sources."""
    try:
        db = get_supabase()
        cols = db.table("collections").select("id").eq("project_id", project_id).execute()
        col_ids = [c["id"] for c in (cols.data or [])]
        if not col_ids:
            return False
        items = (
            db.table("collection_items")
            .select("id")
            .in_("collection_id", col_ids)
            .eq("is_active", True)
            .eq("status", "ready")
            .limit(1)
            .execute()
        )
        return bool(items.data)
    except Exception:
        return False


def router_node(state: RAGState) -> dict:
    project_id = state["project_id"]
    tables = list_project_tables(project_id)
    has_sources = _project_has_active_sources(project_id)

    # Fast path: skip the extra router LLM call completely when there are no sources or tables.
    if not tables and not has_sources:
        logger.info("router_node: fast-path direct (no active sources or SQL tables)")
        return {"route": "direct", "needs_retrieval": False}

    route = decide_route(
        state.get("history", []),
        state["query"],
        user_id=state["user_id"],
        sql_tables=tables,
    )
    if route == "sql" and not tables:
        route = "retrieve"

    needs_retrieval = route == "retrieve"
    logger.info("router_node: route = %s, needs_retrieval = %s", route, needs_retrieval)
    return {"route": route, "needs_retrieval": needs_retrieval}
