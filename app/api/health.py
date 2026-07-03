from fastapi import APIRouter

from app.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/api/health")
async def health_check() -> dict:
    """健康检查：负载均衡器 / 容器编排靠它判断服务是否存活。"""
    settings = get_settings()
    return {"status": "ok", "version": settings.app_version}
