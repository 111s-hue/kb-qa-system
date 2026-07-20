from typing import Literal

from pydantic import BaseModel, Field


class FeedbackUpsert(BaseModel):
    rating: str = Field(pattern=r"^(helpful|wrong)$")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackRead(BaseModel):
    status: str = "ok"
    rating: Literal["helpful", "wrong"]
    comment: str | None = None


class CitationClickCreate(BaseModel):
    citation_index: int = Field(ge=0)
    chunk_id: int | None = None
