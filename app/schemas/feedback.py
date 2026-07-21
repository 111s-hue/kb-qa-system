from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class FeedbackUpsert(BaseModel):
    rating: str = Field(pattern=r"^(helpful|wrong)$")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackRead(BaseModel):
    status: str = "ok"
    rating: Literal["helpful", "wrong"]
    comment: str | None = None


class FeedbackAdminRead(BaseModel):
    id: int
    message_id: int
    conversation_id: int
    conversation_title: str
    user_id: int
    username: str
    rating: Literal["helpful", "wrong"]
    comment: str | None = None
    question: str
    answer: str
    created_at: datetime
    updated_at: datetime


class FeedbackSummary(BaseModel):
    total: int
    helpful: int
    wrong: int
    helpful_rate: float


class CitationClickCreate(BaseModel):
    citation_index: int = Field(ge=0)
    chunk_id: int | None = None
