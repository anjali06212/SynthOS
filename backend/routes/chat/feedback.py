"""Endpoint to record thumbs-up / thumbs-down feedback on assistant messages."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from config.auth import get_current_user
from database.db import get_supabase
from models.chat import MessageFeedbackRequest
from routes.chat._shared import _own_chat

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/chats/{chat_id}/messages/{message_id}/feedback")
async def submit_message_feedback(
    chat_id: str,
    message_id: str,
    body: MessageFeedbackRequest,
    current_user: dict = Depends(get_current_user),
):
    _own_chat(chat_id, current_user["sub"])
    db = get_supabase()

    msg_res = (
        db.table("messages")
        .select("id, chat_id, role")
        .eq("id", message_id)
        .eq("chat_id", chat_id)
        .limit(1)
        .execute()
    )
    if not msg_res.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found in this chat.",
        )

    payload = {
        "message_id": message_id,
        "chat_id": chat_id,
        "user_id": current_user["sub"],
        "rating": body.rating,
        "comment": body.comment.strip() if body.comment else None,
    }
    try:
        db.table("message_feedback").upsert(payload, on_conflict="message_id,user_id").execute()
    except Exception as exc:
        logger.warning("Failed to upsert message feedback (table may need migration): %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Feedback storage is unavailable. Ensure the latest supabase_schema.sql migration has been applied.",
        ) from exc

    return {"status": "ok", "message_id": message_id, "rating": body.rating}
