from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Organizations ----------
class OrganizationOut(ORMModel):
    id: str
    name: str
    slug: str
    industry: str | None
    website: str | None
    contact_email: str | None
    is_active: bool
    created_at: datetime


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=300)
    contact_email: EmailStr | None = None


class OrganizationAdminOut(OrganizationOut):
    user_count: int = 0
    chatbot_count: int = 0


class OrganizationStatusUpdate(BaseModel):
    is_active: bool


# ---------- Users ----------
class UserOut(ORMModel):
    id: str
    email: EmailStr
    full_name: str
    role: UserRole
    organization_id: str | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.ORG_MEMBER


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: UserRole | None = None
    is_active: bool | None = None


# ---------- Auth ----------
class RegisterRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=200)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=300)
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut
    organization: OrganizationOut | None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str


# ---------- Audit ----------
class AuditLogOut(ORMModel):
    id: str
    organization_id: str | None
    user_id: str | None
    action: str
    target_type: str | None
    target_id: str | None
    details: dict | None
    created_at: datetime
