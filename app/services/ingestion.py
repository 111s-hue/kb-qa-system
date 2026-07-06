import uuid
from pathlib import Path

from loguru import logger

from app.services.chunking import Chunker
from app.services.embedding import EmbeddingClient
from app.services.parsing.base import DocumentParser
from app.services.parsing.docx_parser import DocxParser
from app.services.parsing.markdown_parser import MarkdownParser
from app.services.parsing.pdf_parser import PdfParser
from app.services.vector_store import VectorStore


class UnsupportedFileTypeError(ValueError):
    """扩展名不在支持列表——自定义异常类型，上层 API 才能精确翻译成 400 而不是笼统 500。"""


class IngestionService:
    """入库服务：文件 -> 片段 -> 向量 -> 向量库，一条龙。

    设计约束（每条都是前面用血换来的）：
    1. 幂等性：同一 document_id 重复入库，结果必须与入库一次等价（先删后写）；
    2. 失败要响：任何环节异常向上抛，由调用方决定标记 failed——本服务不吞异常；
    3. 无状态：不持有 PG 连接，documents 表的状态流转是上层的事，
       本服务只对"解析到向量库"这一段负责（单一职责）。
    """

    PARSERS: dict[str, DocumentParser] = {
        ".md": MarkdownParser(),
        ".pdf": PdfParser(),
        ".docx": DocxParser(),
    }

    def __init__(self, embedding: EmbeddingClient, store: VectorStore):
        # 依赖注入而不是内部 new：测试时可以塞假的 embedding/store，
        # 不花真钱、不碰真库就能测本类逻辑
        self._embedding = embedding
        self._store = store

    async def ingest(self, file_path: Path, document_id: int) -> int:
        """入库一份文档，返回片段数。"""
        # 1. 按扩展名选 parser
        suffix = file_path.suffix.lower()
        parser = self.PARSERS.get(suffix)
        if parser is None:
            raise UnsupportedFileTypeError(f"不支持的文件类型: {suffix}")

        # 2. 解析 -> 分块
        blocks = parser.parse(file_path)
        chunks = Chunker().split(blocks)
        if len(chunks) == 0:
            raise ValueError(f"文档解析后无有效内容: {file_path}")
        # 3. 幂等保证：先删旧向量。
        #    权衡说明：删除放在嵌入前,意味着嵌入期间该文档在向量库中为空、
        #    且嵌入失败时旧数据已丢（需重试才能恢复）。之所以可接受：
        #    documents 状态机在重新入库期间处于 parsing 状态,产品语义上
        #    本就不可检索,空窗被设计许可;换来的收益是每次 ingest 从白纸开始,
        #    无论上次以何种方式失败,本次结果都确定。
        #    若未来要求更新期间旧版本持续可检索(零停机更新),再改为
        #    "嵌入完成后删除+写入相邻执行"的顺序,甚至引入版本号双写。
        self._store.delete_by_document(document_id)

        # 4. 批量嵌入
        contents = [c.content for c in chunks]
        vectors = await self._embedding.embed_texts(contents)

        # 5. 组装并写入 store
        vector_ids = [str(uuid.uuid4()) for _ in chunks]
        metadatas = [
            {"document_id": document_id, "heading_path": c.heading_path} for c in chunks
        ]
        self._store.add_chunks(
            vector_ids=vector_ids,
            vectors=vectors,
            contents=contents,
            metadatas=metadatas,
        )

        # 6. 日志 + 返回
        logger.info(
            "文档入库完成: document_id={}, 片段数={}, 文件={}",
            document_id,
            len(chunks),
            file_path.name,
        )
        return len(chunks)
