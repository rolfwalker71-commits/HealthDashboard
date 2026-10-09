import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    platform: str = Field(pattern="^(ios|web|other)$")
    model: str | None = Field(default=None, max_length=64)
    app_version: str | None = Field(default=None, max_length=32)


class DeviceOut(ORM):
    id: uuid.UUID
    name: str
    platform: str
    model: str | None
    app_version: str | None
    created_at: datetime
    last_seen_at: datetime | None
    revoked_at: datetime | None


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    device: DeviceIn | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    device_id: uuid.UUID | None = None


class UserOut(ORM):
    id: uuid.UUID
    email: str
    display_name: str
    role: str
    locale: str
    timezone: str
    is_active: bool
    created_at: datetime


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    locale: str | None = Field(default=None, pattern="^(de-CH|en)$")
    timezone: str | None = Field(default=None, max_length=64)


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(max_length=256)


class InvitationIn(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(admin|member)$")
    family_id: uuid.UUID | None = None


class InvitationOut(ORM):
    id: uuid.UUID
    email: str
    role: str
    family_id: uuid.UUID | None
    expires_at: datetime
    accepted_at: datetime | None


class InvitationCreated(InvitationOut):
    token: str  # wird nur einmal bei der Erstellung ausgegeben


class AcceptInvitationIn(BaseModel):
    token: str
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(max_length=256)


class PasswordResetCreated(BaseModel):
    token: str
    expires_at: datetime


class PasswordResetConfirmIn(BaseModel):
    token: str
    new_password: str = Field(max_length=256)


class FamilyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class FamilyOut(ORM):
    id: uuid.UUID
    name: str
    created_at: datetime


class AdminUserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(admin|member)$")
    is_active: bool | None = None
