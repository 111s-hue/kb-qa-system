import pytest

from app.services.ingestion import IngestionService, UnsupportedFileTypeError


# ========== Fake 对象 ==========


class FakeEmbedding:
    """假嵌入：返回固定维度（8维）的假向量，不调真 API。"""

    DIM = 8

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        # 每个文本返回一个 [0.1, 0.2, ..., 0.8] 的假向量
        return [[(i + 1) * 0.1 for i in range(self.DIM)] for _ in texts]


class FakeStore:
    """假向量库：用内存 list 记录所有调用，方便测试断言。"""

    def __init__(self):
        self.calls: list[dict] = []  # 记录每次方法调用
        self._data: dict[str, dict] = {}  # vector_id -> {vector, content, metadata}

    async def delete_by_document(self, document_id: int) -> None:
        self.calls.append({"method": "delete_by_document", "document_id": document_id})
        # 实际删除
        to_delete = [
            vid
            for vid, meta in self._data.items()
            if meta["metadata"]["document_id"] == document_id
        ]
        for vid in to_delete:
            del self._data[vid]

    async def add_chunks(
        self, vector_ids, vectors, contents, metadatas, *, active=False
    ) -> None:
        self.calls.append(
            {
                "method": "add_chunks",
                "count": len(vector_ids),
                "vector_ids": vector_ids,
                "document_ids": [m["document_id"] for m in metadatas],
            }
        )
        for vid, vec, content, meta in zip(vector_ids, vectors, contents, metadatas):
            self._data[vid] = {"vector": vec, "content": content, "metadata": meta}

    def count_by_document(self, document_id: int) -> int:
        return sum(
            1
            for meta in self._data.values()
            if meta["metadata"]["document_id"] == document_id
        )

    def count(self) -> int:
        return len(self._data)


# ========== 测试夹具 ==========


@pytest.fixture
def fake_embedding():
    return FakeEmbedding()


@pytest.fixture
def fake_store():
    return FakeStore()


@pytest.fixture
def service(fake_embedding, fake_store):
    return IngestionService(embedding=fake_embedding, store=fake_store)


# ========== 测试用例 ==========


class TestIngestionService:
    """测试 IngestionService，不花真钱、不碰真库。"""

    @pytest.mark.asyncio
    async def test_unsupported_file_type_raises(self, service, tmp_path):
        """测试 (a): 不支持的扩展名抛出 UnsupportedFileTypeError"""
        # 创建一个 .txt 文件（不在 PARSERS 支持列表里）
        bad_file = tmp_path / "test.txt"
        bad_file.write_text("hello")

        with pytest.raises(UnsupportedFileTypeError) as exc_info:
            await service.ingest(bad_file, document_id=1)

        assert "不支持的文件类型" in str(exc_info.value)
        assert ".txt" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_double_ingest_is_idempotent(self, service, fake_store, tmp_path):
        """测试 (b): 同一 document_id 连续 ingest 两次，delete 被调两次，数据不重复。

        需要准备一个真实的 .md 文件，但内容无所谓——FakeEmbedding 会返回假向量。
        """
        # 准备一个最小的 markdown 文件（Chunker 能处理的）
        md_file = tmp_path / "test_doc.md"
        md_file.write_text(
            "# 标题\n\n正文内容 " * 20, encoding="utf-8"
        )  # 足够长让 Chunker 分块

        doc_id = 42

        # 第一次入库
        count1 = await service.ingest(md_file, doc_id)
        assert count1 > 0, "应该产生至少 1 个片段"

        # 验证 store 里有数据
        assert fake_store.count_by_document(doc_id) == count1

        # 第二次入库（同一 document_id）
        count2 = await service.ingest(md_file, doc_id)

        # 断言 1: delete_by_document 被调了 2 次
        delete_calls = [
            c
            for c in fake_store.calls
            if c["method"] == "delete_by_document" and c["document_id"] == doc_id
        ]
        assert len(delete_calls) == 2, (
            f"期望 delete_by_document({doc_id}) 被调用 2 次，"
            f"实际 {len(delete_calls)} 次"
        )

        # 断言 2: 最终数据不重复（与第一次入库后的数量相同）
        final_count = fake_store.count_by_document(doc_id)
        assert final_count == count2, (
            f"数据不应重复: 期望 {count2} 条，实际 {final_count} 条"
        )
        # 由于文件内容相同，两次 ingest 的 chunk 数应该相同
        assert count1 == count2, "同一文件两次解析应该得到相同数量的 chunk"

        # 断言 3: 总数据量也只有 count2 条（没有残留旧数据）
        assert fake_store.count() == count2, (
            f"总数据量应为 {count2}，实际 {fake_store.count()}"
        )
