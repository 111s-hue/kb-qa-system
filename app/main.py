from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, chat, documents, feedback, health, users
from app.config import get_settings
from app.core.errors import RequestIDMiddleware, install_error_handlers
from app.core.logging import setup_logging
from app.tasks.broker import broker

settings = get_settings()
setup_logging(debug=settings.debug)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    await broker.startup()
    try:
        yield
    finally:
        await broker.shutdown()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url="/docs",  # Swagger 自动文档地址
    lifespan=lifespan,
)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
)
install_error_handlers(app)

# 路由挂载：以后每个新模块（documents/chat/...）都在这里 include
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(documents.router)
app.include_router(documents.sources_router)
app.include_router(chat.router)
app.include_router(feedback.router)
app.include_router(feedback.admin_router)
