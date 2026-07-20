from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    VectorParams,
)

from app.config import get_settings


@dataclass
class RetrievedChunk:
    vector_id: str
    chunk_id: int
    content: str
    score: float
    document_id: int
    heading_path: str
    page_number: int | None = None
    start_line: int | None = None
    end_line: int | None = None


class VectorStore:
    """Qdrant Server 异步仓储。所有检索只返回 is_active=true 的向量。"""

    DIMENSION = 1024

    def __init__(self) -> None:
        settings = get_settings()
        self.collection = settings.qdrant_collection
        self._client = AsyncQdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=30,
        )
        self._initialized = False

    async def ensure_collection(self) -> None:
        if self._initialized:
            return
        if not await self._client.collection_exists(self.collection):
            await self._client.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=self.DIMENSION, distance=Distance.COSINE
                ),
            )
        await self._client.create_payload_index(
            self.collection, "document_id", PayloadSchemaType.INTEGER, wait=True
        )
        await self._client.create_payload_index(
            self.collection, "is_active", PayloadSchemaType.BOOL, wait=True
        )
        self._initialized = True

    async def add_chunks(
        self,
        vector_ids: list[str],
        vectors: list[list[float]],
        contents: list[str],
        metadatas: list[dict],
        *,
        active: bool = False,
    ) -> None:
        sizes = {len(vector_ids), len(vectors), len(contents), len(metadatas)}
        if len(sizes) != 1 or not vector_ids:
            raise ValueError("向量 ID、向量、正文和元数据数量必须一致且非空")
        if any(len(vector) != self.DIMENSION for vector in vectors):
            raise ValueError(f"向量维度必须为 {self.DIMENSION}")
        await self.ensure_collection()
        points = [
            PointStruct(
                id=vector_id,
                vector=vector,
                payload={"content": content, "is_active": active, **metadata},
            )
            for vector_id, vector, content, metadata in zip(
                vector_ids, vectors, contents, metadatas, strict=True
            )
        ]
        await self._client.upsert(
            collection_name=self.collection, points=points, wait=True
        )

    async def activate_by_document(self, document_id: int) -> None:
        await self.ensure_collection()
        await self._client.set_payload(
            collection_name=self.collection,
            payload={"is_active": True},
            points=Filter(
                must=[
                    FieldCondition(
                        key="document_id", match=MatchValue(value=document_id)
                    )
                ]
            ),
            wait=True,
        )

    async def search(
        self, query_vector: list[float], top_k: int = 5
    ) -> list[RetrievedChunk]:
        if len(query_vector) != self.DIMENSION:
            raise ValueError(f"查询向量维度必须为 {self.DIMENSION}")
        await self.ensure_collection()
        hits = (
            await self._client.query_points(
                collection_name=self.collection,
                query=query_vector,
                query_filter=Filter(
                    must=[FieldCondition(key="is_active", match=MatchValue(value=True))]
                ),
                limit=top_k,
            )
        ).points
        return [
            RetrievedChunk(
                vector_id=str(hit.id),
                chunk_id=int(hit.payload["chunk_id"]),
                content=str(hit.payload["content"]),
                score=hit.score,
                document_id=int(hit.payload["document_id"]),
                heading_path=str(hit.payload.get("heading_path", "")),
                page_number=hit.payload.get("page_number"),
                start_line=hit.payload.get("start_line"),
                end_line=hit.payload.get("end_line"),
            )
            for hit in hits
        ]

    async def delete_by_document(self, document_id: int) -> None:
        await self.ensure_collection()
        await self._client.delete(
            collection_name=self.collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="document_id", match=MatchValue(value=document_id)
                    )
                ]
            ),
            wait=True,
        )

    async def count(self) -> int:
        await self.ensure_collection()
        return (await self._client.count(self.collection)).count

    async def health(self) -> bool:
        await self._client.get_collections()
        return True

    async def close(self) -> None:
        await self._client.close()
