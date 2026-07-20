"""基于 evals/retrieval_eval.jsonl 校准拒识阈值并报告 Top-5 召回。"""

import asyncio
import json
from pathlib import Path

from sqlalchemy import select

from app.core.database import session_scope
from app.models import Document
from app.services.embedding import EmbeddingClient
from app.services.vector_store import VectorStore


async def main() -> None:
    cases = [
        json.loads(line)
        for line in Path("evals/retrieval_eval.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    embedding, store = EmbeddingClient(), VectorStore()
    observations = []
    try:
        for case in cases:
            hits = await store.search(
                await embedding.embed_query(case["query"]), top_k=5
            )
            document_ids = {hit.document_id for hit in hits}
            async with session_scope() as db:
                docs = (
                    await db.scalars(
                        select(Document).where(Document.id.in_(document_ids))
                    )
                ).all()
            titles = {doc.id: doc.title for doc in docs}
            observations.append(
                {
                    "case": case,
                    "hits": [
                        (hit.score, titles.get(hit.document_id, "")) for hit in hits
                    ],
                }
            )
    finally:
        await embedding.close()
        await store.close()

    best = None
    for value in range(20, 81):
        threshold = value / 100
        tp = fn = fp = tn = 0
        for row in observations:
            case, hits = row["case"], row["hits"]
            accepted = [title for score, title in hits if score >= threshold]
            if case["answerable"]:
                matched = case["expected_document"] in accepted
                tp += int(matched)
                fn += int(not matched)
            else:
                fp += int(bool(accepted))
                tn += int(not accepted)
        false_accept_rate = fp / max(1, fp + tn)
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        f1 = 2 * precision * recall / max(1e-9, precision + recall)
        candidate = (f1, recall, -threshold, threshold, false_accept_rate)
        if false_accept_rate <= 0.05 and (best is None or candidate > best):
            best = candidate
    if best is None:
        raise SystemExit("没有阈值能满足不可回答误接收率 <= 5%，需改进语料或检索")
    _, recall, _, threshold, false_accept_rate = best
    print(f"建议 RETRIEVAL_MIN_SCORE={threshold:.2f}")
    print(f"Top-5 召回率={recall:.1%}，不可回答误接收率={false_accept_rate:.1%}")
    if recall < 0.90:
        raise SystemExit("Top-5 召回率未达到 90%")


if __name__ == "__main__":
    asyncio.run(main())
