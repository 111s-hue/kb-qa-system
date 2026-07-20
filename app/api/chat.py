from time import monotonic

from fastapi import APIRouter, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import and_, func, select

from app.core.auth import CsrfProtected, CurrentUser, DbSession
from app.core.errors import AppError
from app.models import Conversation, Feedback, Message
from app.schemas.chat import (
    ConversationCreate,
    ConversationRead,
    MessageRead,
    QuestionRequest,
)
from app.schemas.common import Page
from app.services.chat import ChatService


router = APIRouter(prefix="/api/conversations", tags=["conversations"])


async def _owned_conversation(
    conversation_id: int, user_id: int, db: DbSession
) -> Conversation:
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise AppError(404, "会话不存在")
    return conversation


@router.post("", response_model=ConversationRead, status_code=201)
async def create_conversation(
    payload: ConversationCreate,
    user: CurrentUser,
    _csrf: CsrfProtected,
    db: DbSession,
):
    conversation = Conversation(user_id=user.id, title=payload.title)
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.get("", response_model=Page[ConversationRead])
async def list_conversations(
    user: CurrentUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    base = select(Conversation).where(Conversation.user_id == user.id)
    total = (
        await db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.user_id == user.id)
        )
        or 0
    )
    items = (
        await db.scalars(
            base.order_by(Conversation.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(items=list(items), total=total, page=page, page_size=page_size)


@router.get("/{conversation_id}/messages", response_model=Page[MessageRead])
async def list_messages(
    conversation_id: int,
    user: CurrentUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
):
    await _owned_conversation(conversation_id, user.id, db)
    total = (
        await db.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.conversation_id == conversation_id)
        )
        or 0
    )
    rows = (
        await db.execute(
            select(Message, Feedback.rating, Feedback.comment)
            .outerjoin(
                Feedback,
                and_(
                    Feedback.message_id == Message.id,
                    Feedback.user_id == user.id,
                ),
            )
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        MessageRead.model_validate(message).model_copy(
            update={"feedback_rating": rating, "feedback_comment": comment}
        )
        for message, rating, comment in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/{conversation_id}/messages")
async def ask_question(
    conversation_id: int,
    payload: QuestionRequest,
    user: CurrentUser,
    _csrf: CsrfProtected,
):
    started_at = monotonic()
    service = ChatService()
    message_id = await service.create_streaming_message(
        conversation_id, user.id, payload.question.strip()
    )
    return StreamingResponse(
        service.stream(
            conversation_id=conversation_id,
            message_id=message_id,
            question=payload.question.strip(),
            started_at=started_at,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: int,
    user: CurrentUser,
    _csrf: CsrfProtected,
    db: DbSession,
) -> Response:
    conversation = await _owned_conversation(conversation_id, user.id, db)
    await db.delete(conversation)
    await db.commit()
    return Response(status_code=204)
