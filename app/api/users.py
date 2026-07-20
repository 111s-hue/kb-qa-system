from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.core.auth import AdminUser, CsrfProtected, DbSession
from app.core.errors import AppError
from app.core.security import hash_password
from app.models import User
from app.schemas.common import Page, StatusResponse
from app.schemas.user import PasswordReset, UserCreate, UserRead, UserUpdate


router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=201)
async def create_user(
    payload: UserCreate, _admin: AdminUser, _csrf: CsrfProtected, db: DbSession
):
    if await db.scalar(select(User.id).where(User.username == payload.username)):
        raise AppError(409, "用户名已存在")
    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.get("", response_model=Page[UserRead])
async def list_users(
    _admin: AdminUser,
    db: DbSession,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    total = await db.scalar(select(func.count()).select_from(User)) or 0
    items = (
        await db.scalars(
            select(User)
            .order_by(User.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(items=list(items), total=total, page=page, page_size=page_size)


@router.patch("/{user_id}", response_model=UserRead)
async def update_user(
    user_id: int,
    payload: UserUpdate,
    admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "用户不存在")
    if user.id == admin.id and payload.is_active is False:
        raise AppError(409, "不能停用当前登录账号")
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    await db.commit()
    await db.refresh(user)
    return user


@router.put("/{user_id}/password", response_model=StatusResponse)
async def reset_password(
    user_id: int,
    payload: PasswordReset,
    _admin: AdminUser,
    _csrf: CsrfProtected,
    db: DbSession,
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(404, "用户不存在")
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return StatusResponse(status="ok")
