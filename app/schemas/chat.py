from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str = Field(default="新对话", min_length=1, max_length=255)


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    status: str
    citations: list | None
    is_rejected: bool
    latency_ms: int | None
    feedback_rating: Literal["helpful", "wrong"] | None = None
    feedback_comment: str | None = None
    created_at: datetime


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
