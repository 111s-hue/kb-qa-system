from fastapi import APIRouter
from sqlalchemy import select

from app.core.auth import CsrfProtected, CurrentUser, DbSession
from app.core.errors import AppError
from app.models import CitationClick, Conversation, Feedback, Message
from app.schemas.common import StatusResponse
from app.schemas.feedback import CitationClickCreate, FeedbackRead, FeedbackUpsert


router = APIRouter(prefix="/api/messages", tags=["feedback"])


async def _owned_assistant_message(
    message_id: int, user_id: int, db: DbSession
) -> Message:
    message = await db.get(Message, message_id)
    if message is None or message.role != "assistant":
        raise AppError(404, "回答不存在")
    conversation = await db.get(Conversation, message.conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise AppError(404, "回答不存在")
    return message


@router.put("/{message_id}/feedback", response_model=FeedbackRead)
async def upsert_feedback(
    message_id: int,
    payload: FeedbackUpsert,
    user: CurrentUser,
    _csrf: CsrfProtected,
    db: DbSession,
) -> FeedbackRead:
    await _owned_assistant_message(message_id, user.id, db)
    feedback = await db.scalar(
        select(Feedback).where(
            Feedback.message_id == message_id, Feedback.user_id == user.id
        )
    )
    if feedback is None:
        feedback = Feedback(message_id=message_id, user_id=user.id)
        db.add(feedback)
    feedback.rating = payload.rating
    feedback.comment = payload.comment
    await db.commit()
    return FeedbackRead(rating=feedback.rating, comment=feedback.comment)


@router.post(
    "/{message_id}/citation-clicks", response_model=StatusResponse, status_code=201
)
async def record_citation_click(
    message_id: int,
    payload: CitationClickCreate,
    user: CurrentUser,
    _csrf: CsrfProtected,
    db: DbSession,
) -> StatusResponse:
    message = await _owned_assistant_message(message_id, user.id, db)
    citations = message.citations or []
    if payload.citation_index >= len(citations):
        raise AppError(422, "引用序号不存在")
    expected_chunk = citations[payload.citation_index].get("chunk_id")
    if payload.chunk_id is not None and payload.chunk_id != expected_chunk:
        raise AppError(422, "引用片段不匹配")
    db.add(
        CitationClick(
            message_id=message_id,
            user_id=user.id,
            chunk_id=expected_chunk,
            citation_index=payload.citation_index,
        )
    )
    await db.commit()
    return StatusResponse(status="ok")
