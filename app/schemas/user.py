from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_.-]+$", min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=256)
    role: str = Field(default="member", pattern=r"^(admin|member)$")


class UserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern=r"^(admin|member)$")
    is_active: bool | None = None


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=10, max_length=256)
