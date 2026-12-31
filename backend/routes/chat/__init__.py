from fastapi import APIRouter

from routes.chat import crud, feedback, messages, send

router = APIRouter(tags=["Chats"])

router.include_router(crud.router)
router.include_router(messages.router)
router.include_router(send.router)
router.include_router(feedback.router)
