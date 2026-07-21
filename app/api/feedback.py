from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from app.core.auth import AdminUser, CsrfProtected, CurrentUser, DbSession
from app.core.errors import AppError
from app.models import CitationClick, Conversation, Feedback, Message, User
from app.schemas.common import Page, StatusResponse
from app.schemas.feedback import (
    CitationClickCreate,
    FeedbackAdminRead,
    FeedbackRead,
    FeedbackSummary,
    FeedbackUpsert,
)


router = APIRouter(prefix="/api/messages", tags=["feedback"])
admin_router = APIRouter(prefix="/api/feedback", tags=["feedback-admin"])


@admin_router.get("/summary", response_model=FeedbackSummary)
async def feedback_summary(_admin: AdminUser, db: DbSession) -> FeedbackSummary:
    total, helpful, wrong = (
        await db.execute(
            select(
                func.count(Feedback.id),
                func.count(Feedback.id).filter(Feedback.rating == "helpful"),
                func.count(Feedback.id).filter(Feedback.rating == "wrong"),
            )
        )
    ).one()
    total = int(total or 0)
    helpful = int(helpful or 0)
    wrong = int(wrong or 0)
    return FeedbackSummary(
        total=total,
        helpful=helpful,
        wrong=wrong,
        helpful_rate=round(helpful / total * 100, 1) if total else 0,
    )


@admin_router.get("", response_model=Page[FeedbackAdminRead])
async def list_feedback(
    _admin: AdminUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    rating: str | None = Query(default=None, pattern=r"^(helpful|wrong)$"),
    keyword: str | None = Query(default=None, max_length=100),
) -> Page[FeedbackAdminRead]:
    answer = aliased(Message)
    question = aliased(Message)
    question_text = (
        select(question.content)
        .where(
            question.conversation_id == answer.conversation_id,
            question.role == "user",
            question.id < answer.id,
        )
        .order_by(question.id.desc())
        .limit(1)
        .correlate(answer)
        .scalar_subquery()
    )

    conditions = []
    if rating:
        conditions.append(Feedback.rating == rating)
    normalized_keyword = (keyword or "").strip()
    if normalized_keyword:
        pattern = f"%{normalized_keyword}%"
        conditions.append(
            or_(
                User.username.ilike(pattern),
                Feedback.comment.ilike(pattern),
                answer.content.ilike(pattern),
                question_text.ilike(pattern),
            )
        )

    joins = (
        (answer, answer.id == Feedback.message_id),
        (Conversation, Conversation.id == answer.conversation_id),
        (User, User.id == Feedback.user_id),
    )
    count_query = select(func.count(Feedback.id)).select_from(Feedback)
    data_query = select(
        Feedback,
        answer,
        Conversation.title,
        User.username,
        question_text.label("question"),
    ).select_from(Feedback)
    for target, on_clause in joins:
        count_query = count_query.join(target, on_clause)
        data_query = data_query.join(target, on_clause)
    if conditions:
        count_query = count_query.where(*conditions)
        data_query = data_query.where(*conditions)

    total = int(await db.scalar(count_query) or 0)
    rows = (
        await db.execute(
            data_query.order_by(Feedback.updated_at.desc(), Feedback.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [
        FeedbackAdminRead(
            id=item.id,
            message_id=item.message_id,
            conversation_id=message.conversation_id,
            conversation_title=conversation_title,
            user_id=item.user_id,
            username=username,
            rating=item.rating,
            comment=item.comment,
            question=question_content or "",
            answer=message.content,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item, message, conversation_title, username, question_content in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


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
