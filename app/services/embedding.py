import asyncio

from loguru import logger
from openai import APIStatusError, AsyncOpenAI, RateLimitError

from app.config import get_settings


class EmbeddingClient:
    """硅基流动 bge-m3 的封装。

    生产要点（每一条都对应一个真实故障场景）：
    1. 异步客户端：FastAPI 是异步框架，同步调用会卡住事件循环；
    2. 批量接口：入库时几百个 chunk 逐条调用又慢又容易触发限流，
       必须分批打包（每批 <= batch_size 条）；
    3. 限流重试：免费档 429 是常态而非异常，指数退避重试；
    4. 失败要响：重试耗尽必须抛出，让上层把 document 标为 failed，
       静默吞掉异常 = 用户看到"已发布"但实际检索不到 = 数据不一致。
    """

    MODEL = "BAAI/bge-m3"
    DIMENSION = 1024

    def __init__(self, batch_size: int = 32, max_retries: int = 3):
        settings = get_settings()
        self._client = AsyncOpenAI(
            api_key=settings.siliconflow_api_key,
            base_url=settings.siliconflow_base_url,
        )
        self.batch_size = batch_size
        self.max_retries = max_retries

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量文本 -> 批量向量，顺序与输入一致。"""
        vectors: list[list[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            vectors.extend(await self._embed_batch(batch))
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        """单条查询的便捷方法（检索时用）。"""
        return (await self._embed_batch([text]))[0]

    async def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = await self._client.embeddings.create(
                    model=self.MODEL, input=batch
                )
                # API 返回顺序理论上与输入一致，但按 index 排序是防御性编程
                return [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]
            except RateLimitError:
                wait = 2**attempt  # 指数退避: 2s, 4s, 8s
                logger.warning(
                    "Embedding 限流(429)，第{}次重试，等待{}s", attempt, wait
                )
                await asyncio.sleep(wait)
            except APIStatusError as e:
                logger.error(
                    "Embedding API 错误: status={} body={}", e.status_code, e.body
                )
                raise
        raise RuntimeError(f"Embedding 重试 {self.max_retries} 次后仍限流，放弃")
