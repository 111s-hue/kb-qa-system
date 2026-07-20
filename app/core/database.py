from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。Alembic 通过它的 metadata 感知全部表定义。"""


engine = create_async_engine(
    get_settings().database_url,
    pool_size=10,  # 常驻连接数——还记得选型时说 PG 让你学会连接池吗，就是这里
    max_overflow=5,  # 高峰期可临时多开的连接
    pool_pre_ping=True,  # 取连接前先探活，防止拿到已被数据库掐掉的死连接
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：每个请求一个会话，请求结束自动归还连接。"""
    async with SessionLocal() as session:
        yield session


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """Worker/CLI 使用的事务会话。异常时回滚，正常时提交。"""
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
