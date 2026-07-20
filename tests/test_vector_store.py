import pytest

from app.services.vector_store import VectorStore


@pytest.mark.asyncio
async def test_vector_store_rejects_mismatched_batch_before_network():
    store = VectorStore()
    try:
        with pytest.raises(ValueError, match="数量必须一致"):
            await store.add_chunks(["id"], [], ["content"], [{}])
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_vector_store_rejects_wrong_dimension_before_network():
    store = VectorStore()
    try:
        with pytest.raises(ValueError, match="向量维度"):
            await store.add_chunks(["id"], [[0.1] * 8], ["content"], [{}])
    finally:
        await store.close()
