import json
import logging
import threading
import time
from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from config.auth import get_current_user
from config.settings import get_settings
from database.db import get_supabase
from graph.graph import get_rag_graph
from models.chat import ChatMessageRequest, ChatMessageResponse
from routes.chat._shared import _own_chat
from services.quota import DailyQuotaExceeded, enforce_daily_quota

logger = logging.getLogger(__name__)
router = APIRouter()


def _record_query_metric(
    db: Any,
    user_id: str,
    chat_id: str,
    route: str | None,
    latency_ms: int,
    verification_score: float | None,
) -> None:
    """Asynchronous best-effort query telemetry; never blocks the chat response."""
    def _write() -> None:
        try:
            db.table("query_metrics").insert(
                {
                    "user_id": user_id,
                    "chat_id": chat_id,
                    "route": route or "retrieve",
                    "latency_ms": latency_ms,
                    "verification_score": verification_score,
                }
            ).execute()
        except Exception as exc:
            logger.debug("query_metrics insert skipped: %s", exc)

    threading.Thread(target=_write, daemon=True).start()


@router.post("/chats/{chat_id}/message", response_model=ChatMessageResponse)
async def send_message(
    chat_id: str,
    body: ChatMessageRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    1. Fetch existing history (before inserting the new message).
    2. Persist the user message.
    3. Run the agentic RAG/SQL graph.
    4. Persist the assistant reply and return metadata.
    """
    chat = _own_chat(chat_id, current_user["sub"])
    db = get_supabase()
    settings = get_settings()

    try:
        enforce_daily_quota(current_user["sub"], current_user.get("role"))
    except DailyQuotaExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "quota_exceeded",
                "message": exc.user_message,
                "used": exc.used,
                "limit": exc.limit,
                "reset_at": exc.reset_at.isoformat(),
            },
        ) from exc

    hist = (
        db.table("messages")
        .select("role, content")
        .eq("chat_id", chat_id)
        .order("created_at", desc=True)
        .limit(settings.llm_context_limit)
        .execute()
    )
    history = cast(list[dict[str, Any]], list(reversed(hist.data)))

    db.table("messages").insert({"chat_id": chat_id, "role": "user", "content": body.message}).execute()

    t0 = time.perf_counter()
    try:
        graph = get_rag_graph()
        result = graph.invoke(
            {
                "project_id": chat["project_id"],
                "chat_id": chat_id,
                "user_id": current_user["sub"],
                "query": body.message,
                "history": history,
                "retrieval_mode": body.retrieval_mode,
                "retrieval_attempts": 0,
                "route": "retrieve",
                "needs_retrieval": False,
                "validation_passed": False,
                "context_chunks": [],
                "retrieved_pool": [],
            }
        )
        reply = result.get("answer") or "⚠️ The model did not return a response."
        sources = result.get("sources", [])
        sql_result = result.get("sql_result")
        verification = result.get("verification")
        route = result.get("route")
    except Exception as exc:
        print(f"[RAG] /message error: {exc}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    latency_ms = int((time.perf_counter() - t0) * 1000)
    ins = (
        db.table("messages")
        .insert({"chat_id": chat_id, "role": "assistant", "content": reply, "sources": sources})
        .execute()
    )
    message_id = ins.data[0]["id"] if ins.data else None
    _record_query_metric(
        db,
        current_user["sub"],
        chat_id,
        route,
        latency_ms,
        verification.get("score") if isinstance(verification, dict) else None,
    )

    return ChatMessageResponse(
        response=reply,
        sources=sources,
        sql_result=sql_result,
        verification=verification,
        latency_ms=latency_ms,
        message_id=message_id,
    )


@router.post("/chats/{chat_id}/message/stream")
async def send_message_stream(
    chat_id: str,
    body: ChatMessageRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Same as /message, but streams Server-Sent Events as each graph node finishes.
    """
    chat = _own_chat(chat_id, current_user["sub"])
    db = get_supabase()
    settings = get_settings()

    try:
        enforce_daily_quota(current_user["sub"], current_user.get("role"))
    except DailyQuotaExceeded as exc:
        payload = {
            "type": "error",
            "code": "quota_exceeded",
            "detail": exc.user_message,
            "used": exc.used,
            "limit": exc.limit,
            "reset_at": exc.reset_at.isoformat(),
        }

        def quota_error_stream():
            yield f"data: {json.dumps(payload)}\n\n"

        return StreamingResponse(quota_error_stream(), media_type="text/event-stream")

    hist = (
        db.table("messages")
        .select("role, content")
        .eq("chat_id", chat_id)
        .order("created_at", desc=True)
        .limit(settings.llm_context_limit)
        .execute()
    )
    history = cast(list[dict[str, Any]], list(reversed(hist.data)))

    db.table("messages").insert({"chat_id": chat_id, "role": "user", "content": body.message}).execute()

    initial_state = {
        "project_id": chat["project_id"],
        "chat_id": chat_id,
        "user_id": current_user["sub"],
        "query": body.message,
        "history": history,
        "retrieval_mode": body.retrieval_mode,
        "retrieval_attempts": 0,
        "route": "retrieve",
        "needs_retrieval": False,
        "validation_passed": False,
        "context_chunks": [],
        "retrieved_pool": [],
    }

    def event_stream():
        graph = get_rag_graph()
        answer = "⚠️ The model did not return a response."
        sources: list[dict[str, Any]] = []
        sql_result: dict[str, Any] | None = None
        verification: dict[str, Any] | None = None
        route: str | None = None
        t0 = time.perf_counter()
        try:
            for update in graph.stream(initial_state, stream_mode="updates"):
                node_name = next(iter(update))
                node_output = update[node_name] or {}
                print(f"[RAG] stream: {node_name} finished")
                yield f"data: {json.dumps({'type': 'node', 'node': node_name})}\n\n"
                if "route" in node_output:
                    route = node_output["route"]
                if "answer" in node_output:
                    answer = node_output["answer"]
                if "sources" in node_output:
                    sources = node_output["sources"]
                if "sql_result" in node_output:
                    sql_result = node_output["sql_result"]
                if "verification" in node_output:
                    verification = node_output["verification"]
        except Exception as exc:
            print(f"[RAG] stream error: {exc}")
            yield f"data: {json.dumps({'type': 'error', 'detail': 'The assistant encountered an error processing your request.'})}\n\n"
            return

        latency_ms = int((time.perf_counter() - t0) * 1000)
        ins = (
            db.table("messages")
            .insert({"chat_id": chat_id, "role": "assistant", "content": answer, "sources": sources})
            .execute()
        )
        message_id = ins.data[0]["id"] if ins.data else None
        _record_query_metric(
            db,
            current_user["sub"],
            chat_id,
            route,
            latency_ms,
            verification.get("score") if isinstance(verification, dict) else None,
        )

        done_payload = {
            "type": "done",
            "answer": answer,
            "sources": sources,
            "sql_result": sql_result,
            "verification": verification,
            "latency_ms": latency_ms,
            "message_id": message_id,
        }
        yield f"data: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
