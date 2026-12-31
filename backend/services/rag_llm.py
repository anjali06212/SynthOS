from typing import Any

from config.models import get_gemini_response
from config.prompts import (
    GENERATION_PROMPT,
    REFINE_QUERY_PROMPT,
    ROUTER_PROMPT,
    VALIDATION_PROMPT,
)


def _format_history(history: list[dict[str, Any]]) -> str:
    if not history:
        return "(no prior conversation)"
    lines = []
    for msg in history:
        speaker = "User" if msg["role"] == "user" else "Assistant"
        lines.append(f"{speaker}: {msg['content']}")
    return "\n".join(lines)


def _format_context(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "(no context retrieved)"
    parts = []
    for i, chunk in enumerate(chunks, start=1):
        source = chunk.get("source_name", "unknown source")
        parts.append(f"[{i}] (Source: {source})\n{chunk['content']}")
    return "\n\n".join(parts)


def _ask(prompt: str, temperature: float = 0.0, user_id: str | None = None) -> str:
    """One-shot LLM call for meta-tasks (routing/refining/validating) — no chat history threading."""
    response = get_gemini_response([{"role": "user", "content": prompt}], temperature=temperature, user_id=user_id)
    return response.strip()


def _format_sql_tables(sql_tables: list[dict[str, Any]] | None) -> str:
    if not sql_tables:
        return "(none)"
    parts = []
    for t in sql_tables:
        cols = ", ".join(c["name"] for c in t.get("columns", []))
        parts.append(f"{t['table_name']} ({t.get('source_name', '')}: {cols})")
    return "; ".join(parts)


def decide_route(
    history: list[dict[str, Any]],
    query: str,
    user_id: str | None = None,
    sql_tables: list[dict[str, Any]] | None = None,
) -> str:
    """Return one of 'sql', 'retrieve', or 'direct'."""
    prompt = ROUTER_PROMPT.format(
        history_text=_format_history(history),
        query=query,
        sql_tables_text=_format_sql_tables(sql_tables),
    )
    answer = _ask(prompt, user_id=user_id).upper()
    if answer.startswith("SQL") and sql_tables:
        return "sql"
    if answer.startswith("RETRIEVE"):
        return "retrieve"
    return "direct"


def decide_retrieval(history: list[dict[str, Any]], query: str, user_id: str | None = None) -> bool:
    return decide_route(history, query, user_id=user_id) == "retrieve"


def refine_query(history: list[dict[str, Any]], query: str, user_id: str | None = None) -> str:
    prompt = REFINE_QUERY_PROMPT.format(history_text=_format_history(history), query=query)
    refined = _ask(prompt, temperature=0.2, user_id=user_id)
    return refined or query


def validate_context(
    query: str, context_chunks: list[dict[str, Any]], user_id: str | None = None
) -> tuple[bool, str | None]:
    """
    Returns (passed, missing_query). When insufficient, missing_query is a
    short, self-contained follow-up query describing what's still missing —
    fed back into retrieval/reranking for another round. Falls back to the
    original query if the model doesn't follow the expected response format.
    """
    prompt = VALIDATION_PROMPT.format(query=query, context_text=_format_context(context_chunks))
    answer = _ask(prompt, user_id=user_id).strip()
    upper = answer.upper()

    if upper.startswith("SUFFICIENT"):
        return True, None

    if upper.startswith("INSUFFICIENT"):
        _, _, missing = answer.partition(":")
        missing = missing.strip()
        return False, (missing or query)

    return False, query


def generate_answer(
    history: list[dict[str, Any]],
    query: str,
    context_chunks: list[dict[str, Any]],
    user_id: str | None = None,
) -> str:
    """
    Final answer generation. The retrieved context + question are folded into
    one final "user" turn appended after the real chat history, so role
    alternation (user/model) stays valid for the Gemini SDK.
    """
    context_text = (
        _format_context(context_chunks)
        if context_chunks
        else "(no additional context — answer from the conversation and general knowledge)"
    )
    prompt = GENERATION_PROMPT.format(context_text=context_text, query=query)
    messages = list(history) + [{"role": "user", "content": prompt}]
    return get_gemini_response(messages, temperature=0.7, user_id=user_id)
