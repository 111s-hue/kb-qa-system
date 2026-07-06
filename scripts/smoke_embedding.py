"""冒烟测试：验证 API key 有效、能拿到向量。用法: uv run python scripts/smoke_embedding.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from openai import OpenAI

from app.config import get_settings

settings = get_settings()
client = OpenAI(
    api_key=settings.siliconflow_api_key,
    base_url=settings.siliconflow_base_url,
)

resp = client.embeddings.create(model="BAAI/bge-m3", input=["你好，知识库"])
vec = resp.data[0].embedding
print(f"拿到向量，维度: {len(vec)}，前5个值: {vec[:5]}")
print(f"token 消耗: {resp.usage.total_tokens}")
