"""端到端冒烟：解析 -> 分块 -> 嵌入 -> 入库 -> 检索。
用法: uv run python scripts/smoke_pipeline.py docs/PRD.md "拒识的策略是什么"
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.embedding import EmbeddingClient
from app.services.ingestion import IngestionService
from app.services.vector_store import VectorStore


async def main() -> None:
    path, question = Path(sys.argv[1]), sys.argv[2]

    # 构造真实依赖
    embedding = EmbeddingClient()
    store = VectorStore()

    # 通过 IngestionService 入库
    service = IngestionService(embedding=embedding, store=store)
    chunk_count = await service.ingest(path, document_id=0)
    print(f"[1/3] 解析分块入库完成: {chunk_count} 个片段")

    # 嵌入查询问题
    q_vec = await embedding.embed_query(question)
    print("[2/3] 查询嵌入完成")

    # 检索
    results = await store.search(q_vec, top_k=3)
    print("[3/3] 检索 top3:")
    for r in results:
        print(f"  score={r.score:.4f} | [{r.heading_path}] | {r.content[:60]}…")
    await embedding.close()
    await store.close()


if __name__ == "__main__":
    asyncio.run(main())
