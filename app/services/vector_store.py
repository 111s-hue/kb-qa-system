from dataclasses import dataclass

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app.config import get_settings


@dataclass
class RetrievedChunk:
    """检索结果：向量库返回的最小信息集。"""

    vector_id: str
    content: str
    score: float  # 相似度，越大越相关（Qdrant cosine 直接返回相似度）
    document_id: int
    heading_path: str


class VectorStore:
    """Qdrant 本地模式仓储（自 chromadb 迁移，原因见 docs/troubleshooting.md）。

    职责边界：本仓储只负责向量的存、查、删；
    嵌入计算由 EmbeddingClient 负责，向量永远由调用方显式传入。
    业务代码只准 import 本类，不准直接 import qdrant_client——
    这条纪律就是"可换后端"的全部含义（chromadb -> qdrant 的迁移已验证了它的价值）。
    """

    COLLECTION = "kb_chunks"
    DIMENSION = 1024  # bge-m3 的向量维度

    def __init__(self):
        settings = get_settings()
        # path 模式：纯本地文件存储，无需服务进程，纯 Python 实现、无原生扩展
        self._client = QdrantClient(path=settings.qdrant_persist_dir)
        if not self._client.collection_exists(self.COLLECTION):
            self._client.create_collection(
                collection_name=self.COLLECTION,
                vectors_config=VectorParams(
                    size=self.DIMENSION, distance=Distance.COSINE
                ),
            )

    def add_chunks(
        self,
        vector_ids: list[str],
        vectors: list[list[float]],
        contents: list[str],
        metadatas: list[dict],  # 每条: {"document_id": int, "heading_path": str}
    ) -> None:
        points = [
            PointStruct(
                id=vid,  # 必须是 uuid 字符串或整数，我们用 uuid4
                vector=vec,
                payload={"content": content, **meta},
            )
            for vid, vec, content, meta in zip(vector_ids, vectors, contents, metadatas)
        ]
        self._client.upsert(collection_name=self.COLLECTION, points=points)

    def search(self, query_vector: list[float], top_k: int = 5) -> list[RetrievedChunk]:
        hits = self._client.query_points(
            collection_name=self.COLLECTION, query=query_vector, limit=top_k
        ).points
        return [
            RetrievedChunk(
                vector_id=str(h.id),
                content=h.payload["content"],
                score=h.score,
                document_id=h.payload["document_id"],
                heading_path=h.payload.get("heading_path", ""),
            )
            for h in hits
        ]

    def delete_by_document(self, document_id: int) -> None:
        """按文档删除全部向量——architecture part2 1.4 节'先删向量后删记录'的执行者。"""
        self._client.delete(
            collection_name=self.COLLECTION,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="document_id", match=MatchValue(value=document_id)
                    )
                ]
            ),
        )

    def count(self) -> int:
        return self._client.count(self.COLLECTION).count
