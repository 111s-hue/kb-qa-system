from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import csrf_tokens_match, decode_access_token
from app.models import User


DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(request: Request, db: DbSession) -> User:
    token = request.cookies.get(get_settings().auth_cookie_name)
    user_id = decode_access_token(token) if token else None
    if user_id is None:
        raise AppError(401, "登录已失效，请重新登录")
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppError(401, "用户不存在或已停用")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise AppError(403, "需要管理员权限")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


async def require_csrf(request: Request) -> None:
    settings = get_settings()
    if not csrf_tokens_match(
        request.cookies.get(settings.csrf_cookie_name),
        request.headers.get("X-CSRF-Token"),
    ):
        raise AppError(403, "CSRF 校验失败")


CsrfProtected = Annotated[None, Depends(require_csrf)]
