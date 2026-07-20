import asyncio
from dataclasses import dataclass
from pathlib import Path
import uuid

from loguru import logger

from app.config import get_settings
from app.services.chunking import Chunk, Chunker
from app.services.embedding import EmbeddingClient
from app.services.parsing.base import DocumentParser
from app.services.parsing.docx_parser import DocxParser
from app.services.parsing.markdown_parser import MarkdownParser
from app.services.parsing.pdf_parser import PdfParser
from app.services.vector_store import VectorStore


class UnsupportedFileTypeError(ValueError):
    pass


@dataclass
class PreparedIngestion:
    chunks: list[Chunk]
    vectors: list[list[float]]


class IngestionService:
    PARSERS: dict[str, DocumentParser] = {
        ".md": MarkdownParser(),
        ".pdf": PdfParser(),
        ".docx": DocxParser(),
    }

    def __init__(self, embedding: EmbeddingClient, store: VectorStore):
        self._embedding = embedding
        self._store = store

    async def prepare(self, file_path: Path) -> PreparedIngestion:
        parser = self.PARSERS.get(file_path.suffix.lower())
        if parser is None:
            raise UnsupportedFileTypeError(
                f"不支持的文件类型: {file_path.suffix.lower()}"
            )
        blocks = await asyncio.to_thread(parser.parse, file_path)
        settings = get_settings()
        chunks = Chunker(
            max_chars=settings.chunk_max_chars,
            overlap=settings.chunk_overlap_chars,
        ).split(blocks)
        if not chunks:
            raise ValueError(f"文档解析后无有效内容: {file_path.name}")
        vectors = await self._embedding.embed_texts([chunk.content for chunk in chunks])
        return PreparedIngestion(chunks=chunks, vectors=vectors)

    async def ingest(self, file_path: Path, document_id: int) -> int:
        """调试/冒烟入口；生产入库由 Taskiq worker 同时维护 PG。"""
        prepared = await self.prepare(file_path)
        await self._store.delete_by_document(document_id)
        ids = [str(uuid.uuid4()) for _ in prepared.chunks]
        await self._store.add_chunks(
            ids,
            prepared.vectors,
            [chunk.content for chunk in prepared.chunks],
            [
                {
                    "document_id": document_id,
                    "chunk_id": index,
                    "heading_path": chunk.heading_path,
                    "page_number": chunk.page_number,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                }
                for index, chunk in enumerate(prepared.chunks)
            ],
            active=True,
        )
        logger.info("文档冒烟入库完成: document_id={} chunks={}", document_id, len(ids))
        return len(ids)
