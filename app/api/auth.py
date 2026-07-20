from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.config import get_settings
from app.core.auth import CsrfProtected, CurrentUser, DbSession
from app.core.errors import AppError
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    create_access_token,
    create_csrf_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas.auth import CsrfResponse, LoginRequest, PasswordChange
from app.schemas.common import StatusResponse
from app.schemas.user import UserRead


router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookies(response: Response, token: str, csrf_token: str) -> None:
    settings = get_settings()
    max_age = settings.jwt_expire_minutes * 60
    common = {
        "max_age": max_age,
        "secure": settings.cookie_secure,
        "samesite": "lax",
        "domain": settings.cookie_domain,
        "path": "/",
    }
    response.set_cookie(settings.auth_cookie_name, token, httponly=True, **common)
    response.set_cookie(settings.csrf_cookie_name, csrf_token, httponly=False, **common)


@router.post("/login", response_model=UserRead)
async def login(
    payload: LoginRequest, request: Request, response: Response, db: DbSession
):
    key = request.client.host if request.client else "unknown"
    login_rate_limiter.check(key)
    user = await db.scalar(select(User).where(User.username == payload.username))
    if (
        user is None
        or not user.is_active
        or not verify_password(payload.password, user.password_hash)
    ):
        raise AppError(401, "用户名或密码错误")
    login_rate_limiter.reset(key)
    _set_auth_cookies(response, create_access_token(user.id), create_csrf_token())
    return user


@router.post("/logout", response_model=StatusResponse)
async def logout(
    response: Response, _user: CurrentUser, _csrf: CsrfProtected
) -> StatusResponse:
    settings = get_settings()
    response.delete_cookie(
        settings.auth_cookie_name, path="/", domain=settings.cookie_domain
    )
    response.delete_cookie(
        settings.csrf_cookie_name, path="/", domain=settings.cookie_domain
    )
    return StatusResponse(status="ok")


@router.get("/me", response_model=UserRead)
async def me(user: CurrentUser) -> User:
    return user


@router.get("/csrf", response_model=CsrfResponse)
async def csrf(response: Response, user: CurrentUser) -> CsrfResponse:
    del user
    token = create_csrf_token()
    settings = get_settings()
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        domain=settings.cookie_domain,
        path="/",
        max_age=settings.jwt_expire_minutes * 60,
    )
    return CsrfResponse(csrf_token=token)


@router.put("/password", response_model=StatusResponse)
async def change_password(
    payload: PasswordChange, user: CurrentUser, _csrf: CsrfProtected, db: DbSession
) -> StatusResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise AppError(400, "当前密码错误")
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return StatusResponse(status="ok")
