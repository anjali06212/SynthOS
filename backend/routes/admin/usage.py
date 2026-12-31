import math
from typing import Any, cast

from fastapi import APIRouter, Depends

from config.auth import require_admin
from database.db import get_supabase

router = APIRouter()


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return round(ordered[idx], 1)


@router.get(
    "/usage/llm",
    summary="Aggregate per-user LLM token usage (Gemini + Mistral)",
)
async def get_llm_usage(_: dict = Depends(require_admin)):
    db = get_supabase()

    users_result = db.table("users").select("id, username").execute()
    username_by_id = {u["id"]: u["username"] for u in cast(list[Any], users_result.data)}

    usage_result = (
        db.table("llm_usage")
        .select("user_id, provider, prompt_tokens, completion_tokens, total_tokens")
        .order("created_at", desc=True)
        .limit(10000)
        .execute()
    )

    per_user: dict[str, dict[str, Any]] = {}
    for row in cast(list[dict[str, Any]], usage_result.data):
        uid = row["user_id"]
        bucket = per_user.setdefault(
            uid,
            {
                "user_id": uid,
                "username": username_by_id.get(uid, "Unknown"),
                "gemini_calls": 0,
                "gemini_tokens": 0,
                "mistral_calls": 0,
                "mistral_tokens": 0,
                "total_calls": 0,
                "total_tokens": 0,
            },
        )
        provider = row["provider"]
        tokens = row.get("total_tokens", 0) or 0
        bucket[f"{provider}_calls"] += 1
        bucket[f"{provider}_tokens"] += tokens
        bucket["total_calls"] += 1
        bucket["total_tokens"] += tokens

    rows = sorted(per_user.values(), key=lambda r: r["total_tokens"], reverse=True)
    return {"users": rows}


@router.get(
    "/usage/search",
    summary="Aggregate per-user search engine usage (Tavily + Exa)",
)
async def get_search_usage(_: dict = Depends(require_admin)):
    db = get_supabase()

    users_result = db.table("users").select("id, username").execute()
    username_by_id = {u["id"]: u["username"] for u in cast(list[Any], users_result.data)}

    usage_result = (
        db.table("search_usage")
        .select("user_id, engine, num_results, credits")
        .order("created_at", desc=True)
        .limit(10000)
        .execute()
    )

    per_user: dict[str, dict[str, Any]] = {}
    for row in cast(list[dict[str, Any]], usage_result.data):
        uid = row["user_id"]
        bucket = per_user.setdefault(
            uid,
            {
                "user_id": uid,
                "username": username_by_id.get(uid, "Unknown"),
                "tavily_calls": 0,
                "tavily_credits": 0,
                "exa_calls": 0,
                "exa_credits": 0,
                "total_calls": 0,
                "total_credits": 0,
            },
        )
        engine = row["engine"]
        credits = row.get("credits", 1) or 1
        bucket[f"{engine}_calls"] += 1
        bucket[f"{engine}_credits"] += credits
        bucket["total_calls"] += 1
        bucket["total_credits"] += credits

    rows = sorted(per_user.values(), key=lambda r: r["total_credits"], reverse=True)
    return {"users": rows}


@router.get(
    "/usage/observability",
    summary="P95 latency, negative feedback rate, tokens per query, and user activation funnel",
)
async def get_observability(_: dict = Depends(require_admin)):
    db = get_supabase()

    # Users & Activation Funnel
    users_res = db.table("users").select("id").execute()
    total_users = len(cast(list[Any], users_res.data))

    projects_res = db.table("projects").select("id, user_id").execute()
    projects = cast(list[dict[str, Any]], projects_res.data)
    user_by_project = {p["id"]: p["user_id"] for p in projects}

    collections_res = db.table("collections").select("id, project_id").execute()
    collections = cast(list[dict[str, Any]], collections_res.data)
    project_by_collection = {c["id"]: c["project_id"] for c in collections}

    items_res = db.table("collection_items").select("collection_id").execute()
    upload_users = {
        user_by_project[project_by_collection[r["collection_id"]]]
        for r in cast(list[dict[str, Any]], items_res.data)
        if r.get("collection_id") in project_by_collection
        and project_by_collection[r["collection_id"]] in user_by_project
    }

    chats_res = db.table("chats").select("id, project_id").execute()
    project_by_chat = {c["id"]: c["project_id"] for c in cast(list[dict[str, Any]], chats_res.data)}

    messages_res = db.table("messages").select("chat_id, role").limit(10000).execute()
    messages = cast(list[dict[str, Any]], messages_res.data)
    query_users = {
        user_by_project[project_by_chat[m["chat_id"]]]
        for m in messages
        if m.get("role") == "user"
        and m.get("chat_id") in project_by_chat
        and project_by_chat[m["chat_id"]] in user_by_project
    }
    total_queries = sum(1 for m in messages if m.get("role") == "user")

    notes_res = db.table("notes").select("project_id").execute()
    note_users = {
        user_by_project[n["project_id"]]
        for n in cast(list[dict[str, Any]], notes_res.data)
        if n.get("project_id") in user_by_project
    }

    def _pct(count: int) -> float:
        return round((count / total_users) * 100.0, 1) if total_users > 0 else 0.0

    funnel = [
        {"stage": "Signup", "count": total_users, "conversion_rate": 100.0 if total_users > 0 else 0.0},
        {"stage": "Collection Upload", "count": len(upload_users), "conversion_rate": _pct(len(upload_users))},
        {"stage": "First Query", "count": len(query_users), "conversion_rate": _pct(len(query_users))},
        {"stage": "Note Created", "count": len(note_users), "conversion_rate": _pct(len(note_users))},
    ]

    # Token usage per query
    llm_res = db.table("llm_usage").select("total_tokens").limit(10000).execute()
    total_tokens = sum((r.get("total_tokens") or 0) for r in cast(list[dict[str, Any]], llm_res.data))
    avg_tokens_per_query = round(total_tokens / total_queries, 1) if total_queries > 0 else 0.0

    # Query latency (gracefully handle missing table)
    latencies: list[float] = []
    try:
        qm_res = db.table("query_metrics").select("latency_ms").order("created_at", desc=True).limit(5000).execute()
        latencies = [float(r["latency_ms"]) for r in cast(list[dict[str, Any]], qm_res.data) if r.get("latency_ms") is not None]
    except Exception:
        latencies = []

    p95_latency_ms = _percentile(latencies, 95)
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    # User feedback (gracefully handle missing table)
    positive_feedback = 0
    negative_feedback = 0
    try:
        fb_res = db.table("message_feedback").select("rating").limit(5000).execute()
        for r in cast(list[dict[str, Any]], fb_res.data):
            if r.get("rating") == 1:
                positive_feedback += 1
            elif r.get("rating") == -1:
                negative_feedback += 1
    except Exception:
        pass

    total_feedback = positive_feedback + negative_feedback
    negative_feedback_rate = (
        round((negative_feedback / total_feedback) * 100.0, 1) if total_feedback > 0 else 0.0
    )

    return {
        "p95_latency_ms": p95_latency_ms,
        "avg_latency_ms": avg_latency_ms,
        "total_queries": total_queries,
        "total_tokens": total_tokens,
        "avg_tokens_per_query": avg_tokens_per_query,
        "total_feedback": total_feedback,
        "positive_feedback": positive_feedback,
        "negative_feedback": negative_feedback,
        "negative_feedback_rate": negative_feedback_rate,
        "funnel": funnel,
    }
