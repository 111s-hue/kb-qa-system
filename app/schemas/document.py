from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    filename: str
    file_type: str
    mime_type: str | None
    file_size: int
    tags: list[str]
    category: str | None
    status: str
    error_message: str | None
    chunk_count: int
    revision: int
    uploader_id: int
    created_at: datetime
    updated_at: datetime


class DocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    tags: list[str] | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=64)


class ChunkRead(BaseModel):
    id: int
    document_id: int
    document_title: str
    content: str
    heading_path: str | None
    page_number: int | None
    start_line: int | None
    end_line: int | None
    previous_content: str | None = None
    next_content: str | None = None
