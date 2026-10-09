import uuid
from datetime import date, datetime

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


class WebTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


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


# ---------- Synchronisation ----------
class SampleIn(BaseModel):
    hk_uuid: uuid.UUID
    start: datetime
    end: datetime
    value: float | None = None
    unit: str | None = Field(default=None, max_length=32)
    category_value: int | None = None
    source_name: str | None = Field(default=None, max_length=120)
    source_bundle: str | None = Field(default=None, max_length=160)
    source_device: str | None = Field(default=None, max_length=120)
    metadata: dict[str, str | int | float | bool] | None = None


class BatchIn(BaseModel):
    batch_id: uuid.UUID
    device_id: uuid.UUID
    data_type: str = Field(max_length=96)
    samples: list[SampleIn] = Field(default_factory=list, max_length=5000)
    deleted_uuids: list[uuid.UUID] = Field(default_factory=list, max_length=5000)
    anchor: str | None = Field(default=None, max_length=100_000)
    history_complete: bool = False


class BatchOut(BaseModel):
    batch_id: uuid.UUID
    duplicate: bool
    received: int
    inserted: int
    deleted: int


class SyncStateOut(ORM):
    data_type: str
    anchor: str | None
    history_complete: bool
    sample_count: int
    deleted_count: int
    last_synced_at: datetime | None


class SyncErrorIn(BaseModel):
    device_id: uuid.UUID | None = None
    data_type: str | None = Field(default=None, max_length=96)
    message: str = Field(min_length=1, max_length=500)


class SyncErrorOut(ORM):
    id: uuid.UUID
    device_id: uuid.UUID | None
    data_type: str | None
    message: str
    occurred_at: datetime


class DeviceSyncOut(BaseModel):
    device_id: uuid.UUID
    name: str
    last_synced_at: datetime | None
    sample_count: int


class SyncStatusOut(BaseModel):
    total_samples: int
    last_synced_at: datetime | None
    types_with_data: int
    states: list[SyncStateOut]
    devices: list[DeviceSyncOut]
    last_error: SyncErrorOut | None


# ---------- Daten ----------
class TypeSummary(BaseModel):
    type: str
    count: int
    first_at: datetime
    last_at: datetime


class SeriesPoint(BaseModel):
    bucket: date
    count: int
    days: int
    sum: float | None
    min: float | None
    max: float | None
    avg: float | None
    duration_s: float | None


class SeriesOut(BaseModel):
    type: str
    unit: str | None
    aggregation: str
    bucket: str
    points: list[SeriesPoint]


class LatestOut(BaseModel):
    type: str
    value: float | None
    unit: str | None
    category_value: int | None
    at: datetime
    source_name: str | None


class RawSample(BaseModel):
    start: datetime
    end: datetime
    value: float | None
    category_value: int | None
    source_name: str | None


# ---------- Dashboards ----------
class WidgetIn(BaseModel):
    id: uuid.UUID | None = None
    kind: str = Field(pattern="^(metric|trend|bar|number|sleep|workouts|goal|activity_rings|text)$")
    title: str | None = Field(default=None, max_length=120)
    config: dict[str, str | int | float | bool | None] = Field(default_factory=dict)
    width: int = Field(default=1, ge=1, le=3)
    height: int = Field(default=1, ge=1, le=3)


class WidgetOut(WidgetIn):
    id: uuid.UUID
    position: int


class DashboardIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    widgets: list[WidgetIn] = Field(default_factory=list, max_length=60)


class DashboardOut(BaseModel):
    id: uuid.UUID
    name: str
    position: int
    widgets: list[WidgetOut]
