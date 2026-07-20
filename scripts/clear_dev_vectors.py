"""显式清空开发 Qdrant collection。必须传 --yes，避免误删。"""

import argparse
import asyncio

from qdrant_client import AsyncQdrantClient

from app.config import get_settings


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    if not args.yes:
        raise SystemExit("拒绝执行：请确认是开发环境后传入 --yes")
    settings = get_settings()
    if settings.environment == "production":
        raise SystemExit("拒绝在 production 环境执行")
    client = AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    try:
        if await client.collection_exists(settings.qdrant_collection):
            await client.delete_collection(settings.qdrant_collection)
            print(f"已删除 collection: {settings.qdrant_collection}")
        else:
            print("collection 不存在，无需清理")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
