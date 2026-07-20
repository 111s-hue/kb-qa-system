import asyncio
from pathlib import Path
import uuid

from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import delete

from app.config import get_settings
from app.core.database import session_scope
from app.models import Document, DocumentStatus, KnowledgeChunk
from app.services.embedding import EmbeddingClient
from app.services.ingestion import IngestionService
from app.services.vector_store import VectorStore
from app.tasks.broker import broker


async def _mark_failed(document_id: int, message: str) -> None:
    async with session_scope() as db:
        document = await db.get(Document, document_id)
        if document:
            document.status = DocumentStatus.FAILED
            document.error_message = message[:2000]
            document.chunk_count = 0


async def _run_ingestion(document_id: int, revision: int) -> None:
    store = VectorStore()
    embedding = EmbeddingClient()
    try:
        async with session_scope() as db:
            document = await db.get(Document, document_id)
            if document is None or document.revision != revision:
                logger.info(
                    "忽略过期入库任务: document_id={} revision={}",
                    document_id,
                    revision,
                )
                return
            document.status = DocumentStatus.PARSING
            document.error_message = None
            file_path = Path(document.file_path)

        await store.delete_by_document(document_id)
        async with session_scope() as db:
            await db.execute(
                delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id)
            )

        prepared = await IngestionService(embedding, store).prepare(file_path)
        vector_ids = [str(uuid.uuid4()) for _ in prepared.chunks]

        async with session_scope() as db:
            rows = [
                KnowledgeChunk(
                    document_id=document_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    heading_path=chunk.heading_path or None,
                    page_number=chunk.page_number,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    vector_id=vector_id,
                )
                for chunk, vector_id in zip(prepared.chunks, vector_ids, strict=True)
            ]
            db.add_all(rows)
            await db.flush()
            metadatas = [
                {
                    "document_id": document_id,
                    "chunk_id": row.id,
                    "heading_path": row.heading_path or "",
                    "page_number": row.page_number,
                    "start_line": row.start_line,
                    "end_line": row.end_line,
                }
                for row in rows
            ]

        await store.add_chunks(
            vector_ids,
            prepared.vectors,
            [chunk.content for chunk in prepared.chunks],
            metadatas,
            active=False,
        )
        await store.activate_by_document(document_id)

        async with session_scope() as db:
            document = await db.get(Document, document_id)
            if document is None or document.revision != revision:
                await store.delete_by_document(document_id)
                return
            document.status = DocumentStatus.PUBLISHED
            document.chunk_count = len(prepared.chunks)
            document.error_message = None
        logger.info(
            "文档入库完成: document_id={} chunks={}", document_id, len(prepared.chunks)
        )
    finally:
        await embedding.close()
        await store.close()


@broker.task(task_name="ingest_document")
async def ingest_document(document_id: int, revision: int) -> None:
    redis = Redis.from_url(get_settings().redis_url)
    lock = redis.lock(f"kbqa:ingest:{document_id}", timeout=900, blocking_timeout=30)
    acquired = await lock.acquire()
    if not acquired:
        raise RuntimeError(f"无法获得文档 {document_id} 的入库锁")
    try:
        last_error: Exception | None = None
        for attempt, delay in enumerate((0, 10, 30), start=1):
            if delay:
                await asyncio.sleep(delay)
            try:
                await _run_ingestion(document_id, revision)
                return
            except Exception as exc:
                last_error = exc
                logger.exception(
                    "入库失败，准备重试: document_id={} attempt={}",
                    document_id,
                    attempt,
                )
                if attempt < 3:
                    cleanup_store = VectorStore()
                    try:
                        await cleanup_store.delete_by_document(document_id)
                    except Exception:
                        logger.exception(
                            "重试前清理向量失败: document_id={}", document_id
                        )
                    finally:
                        await cleanup_store.close()
        if last_error is None:
            raise RuntimeError("入库任务异常结束")
        await _mark_failed(document_id, str(last_error))
        raise last_error
    finally:
        try:
            await lock.release()
        finally:
            await redis.aclose()
