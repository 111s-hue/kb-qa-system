from pathlib import Path

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import delete, func, or_, select

from app.config import get_settings
from app.core.auth import AdminUser, CsrfProtected, CurrentUser, DbSession
from app.core.errors import AppError
from app.models import Document, DocumentStatus, KnowledgeChunk
from app.schemas.common import Page
from app.schemas.document import ChunkRead, DocumentRead, DocumentUpdate
from app.services.file_storage import parse_tags, save_upload
from app.services.vector_store import VectorStore
from app.tasks.ingestion import ingest_document


router = APIRouter(prefix="/api/documents", tags=["documents"])
sources_router = APIRouter(prefix="/api/chunks", tags=["sources"])


async def _enqueue(document: Document) -> None:
    try:
        await ingest_document.kiq(document.id, document.revision)
    except Exception as exc:
        raise AppError(503, "后台任务队列暂不可用") from exc


@router.post("", response_model=DocumentRead, status_code=202)
async def upload_document(
    admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=255),
    tags: str | None = Form(None),
    category: str | None = Form(None, max_length=64),
):
    mime_type = file.content_type
    path, filename, size, content_hash, file_type = await save_upload(file)
    document = Document(
        title=title,
        filename=filename,
        file_type=file_type,
        mime_type=mime_type,
        file_path=str(path),
        file_size=size,
        content_hash=content_hash,
        tags=parse_tags(tags),
        category=category or None,
        uploader_id=admin.id,
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    try:
        await _enqueue(document)
    except AppError:
        document.status = DocumentStatus.FAILED
        document.error_message = "后台任务队列暂不可用，请稍后替换文件重试"
        await db.commit()
        raise
    return document


@router.get("", response_model=Page[DocumentRead])
async def list_documents(
    _user: CurrentUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: DocumentStatus | None = None,
    tag: str | None = None,
    keyword: str | None = None,
):
    query = select(Document)
    if status is not None:
        query = query.where(Document.status == status)
    if tag:
        query = query.where(Document.tags.contains([tag]))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.where(
            or_(Document.title.ilike(pattern), Document.filename.ilike(pattern))
        )
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = (
        await db.scalars(
            query.order_by(Document.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(items=list(items), total=total, page=page, page_size=page_size)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: int, _user: CurrentUser, db: DbSession):
    document = await db.get(Document, document_id)
    if document is None:
        raise AppError(404, "文档不存在")
    return document


@router.patch("/{document_id}", response_model=DocumentRead)
async def update_document(
    document_id: int,
    payload: DocumentUpdate,
    _admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
):
    document = await db.get(Document, document_id)
    if document is None:
        raise AppError(404, "文档不存在")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(document, key, value)
    await db.commit()
    await db.refresh(document)
    return document


@router.put("/{document_id}/file", response_model=DocumentRead, status_code=202)
async def replace_document_file(
    document_id: int,
    _admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
    file: UploadFile = File(...),
):
    document = await db.get(Document, document_id)
    if document is None:
        raise AppError(404, "文档不存在")
    if document.status in {DocumentStatus.PENDING, DocumentStatus.PARSING}:
        raise AppError(409, "文档正在处理中，不能替换")
    mime_type = file.content_type
    new_path, filename, size, content_hash, file_type = await save_upload(file)
    old_path = Path(document.file_path)
    store = VectorStore()
    try:
        await store.delete_by_document(document.id)
    except Exception:
        new_path.unlink(missing_ok=True)
        raise AppError(503, "向量库暂不可用，未替换原文件")
    finally:
        await store.close()
    await db.execute(
        delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)
    )
    document.filename = filename
    document.file_type = file_type
    document.mime_type = mime_type
    document.file_path = str(new_path)
    document.file_size = size
    document.content_hash = content_hash
    document.revision += 1
    document.status = DocumentStatus.PENDING
    document.error_message = None
    document.chunk_count = 0
    await db.commit()
    await db.refresh(document)
    old_path.unlink(missing_ok=True)
    try:
        await _enqueue(document)
    except AppError:
        document.status = DocumentStatus.FAILED
        document.error_message = "后台任务队列暂不可用，请再次替换文件重试"
        await db.commit()
        raise
    return document


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: int,
    _admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
) -> Response:
    document = await db.get(Document, document_id)
    if document is None:
        raise AppError(404, "文档不存在")
    if document.status in {DocumentStatus.PENDING, DocumentStatus.PARSING}:
        raise AppError(409, "文档正在处理中，暂不能删除")
    store = VectorStore()
    try:
        await store.delete_by_document(document.id)
    except Exception as exc:
        raise AppError(503, "向量删除失败，文档未删除") from exc
    finally:
        await store.close()
    path = Path(document.file_path)
    await db.delete(document)
    await db.commit()
    path.unlink(missing_ok=True)
    return Response(status_code=204)


@router.get("/{document_id}/file")
async def download_document(document_id: int, _user: CurrentUser, db: DbSession):
    document = await db.get(Document, document_id)
    if document is None:
        raise AppError(404, "文档不存在")
    path = Path(document.file_path).resolve()
    root = get_settings().upload_dir.resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise AppError(404, "原始文件不存在")
    return FileResponse(
        path,
        filename=document.filename,
        media_type=document.mime_type,
        content_disposition_type="inline"
        if document.file_type == "pdf"
        else "attachment",
    )


@sources_router.get("/{chunk_id}", response_model=ChunkRead)
async def get_chunk_context(chunk_id: int, _user: CurrentUser, db: DbSession):
    chunk = await db.get(KnowledgeChunk, chunk_id)
    if chunk is None:
        raise AppError(404, "知识片段不存在")
    document = await db.get(Document, chunk.document_id)
    previous = await db.scalar(
        select(KnowledgeChunk.content).where(
            KnowledgeChunk.document_id == chunk.document_id,
            KnowledgeChunk.chunk_index == chunk.chunk_index - 1,
        )
    )
    following = await db.scalar(
        select(KnowledgeChunk.content).where(
            KnowledgeChunk.document_id == chunk.document_id,
            KnowledgeChunk.chunk_index == chunk.chunk_index + 1,
        )
    )
    return ChunkRead(
        id=chunk.id,
        document_id=chunk.document_id,
        document_title=document.title if document else "已删除文档",
        content=chunk.content,
        heading_path=chunk.heading_path,
        page_number=chunk.page_number,
        start_line=chunk.start_line,
        end_line=chunk.end_line,
        previous_content=previous,
        next_content=following,
    )
