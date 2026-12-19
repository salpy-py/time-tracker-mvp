from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1)
    timezone: str = "UTC"


class AdminUserCreate(BaseModel):
    email: str
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1)
    role: Literal["worker", "manager", "admin"] = "worker"
    timezone: str = "UTC"


class UserOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    role: str
    timezone: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1)
    client_name: str | None = None
    hourly_rate: Decimal = Decimal("0.00")


class ProjectUpdate(BaseModel):
    name: str | None = None
    client_name: str | None = None
    hourly_rate: Decimal | None = None
    is_active: bool | None = None


class ProjectOut(BaseModel):
    id: UUID
    name: str
    client_name: str | None
    hourly_rate: Decimal
    is_active: bool