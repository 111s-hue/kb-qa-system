import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text

from app.config import get_settings
from app.core.database import SessionLocal
from app.services.vector_store import VectorStore

router = APIRouter(tags=["system"])


@router.get("/api/health")
async def health_check() -> dict:
    """健康检查：负载均衡器 / 容器编排靠它判断服务是否存活。"""
    settings = get_settings()
    return {"status": "ok", "version": settings.app_version}


@router.get("/api/health/live")
async def liveness() -> dict:
    return {"status": "ok"}


async def _postgres_ready() -> None:
    async with SessionLocal() as session:
        await session.execute(text("SELECT 1"))


async def _redis_ready() -> None:
    client = Redis.from_url(get_settings().redis_url)
    try:
        await client.ping()
    finally:
        await client.aclose()


async def _qdrant_ready() -> None:
    store = VectorStore()
    try:
        await store.health()
    finally:
        await store.close()


@router.get("/api/health/ready")
async def readiness():
    checks = await asyncio.gather(
        _postgres_ready(), _redis_ready(), _qdrant_ready(), return_exceptions=True
    )
    names = ("postgres", "redis", "qdrant")
    details = {
        name: "ok" if not isinstance(result, Exception) else "unavailable"
        for name, result in zip(names, checks, strict=True)
    }
    ready = all(value == "ok" for value in details.values())
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ok" if ready else "not_ready", "checks": details},
    )
