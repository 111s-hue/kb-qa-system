from fastapi import FastAPI

from app.api import health
from app.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()
setup_logging(debug=settings.debug)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url="/docs",  # Swagger 自动文档地址
)

# 路由挂载：以后每个新模块（documents/chat/...）都在这里 include
app.include_router(health.router)
