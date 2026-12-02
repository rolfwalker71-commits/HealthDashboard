import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DeviceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    platform: str = Field(pattern="^(ios|android|web|other)$")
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
    source_record_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, str | int | float | bool] | None = None


RecordIds = list[Annotated[str, Field(min_length=1, max_length=128)]]


class BatchIn(BaseModel):
    batch_id: uuid.UUID
    device_id: uuid.UUID
    data_type: str = Field(max_length=96)
    samples: list[SampleIn] = Field(default_factory=list, max_length=5000)
    deleted_uuids: list[uuid.UUID] = Field(default_factory=list, max_length=5000)
    # Health Connect: Records können sich ändern oder verschwinden; ein Record ergibt mehrere Samples.
    replaced_record_ids: RecordIds = Field(default_factory=list, max_length=5000)
    deleted_record_ids: RecordIds = Field(default_factory=list, max_length=5000)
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
    platform: str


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
    origins: list[str] = []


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
    origins: list[str] = []


class LatestOut(BaseModel):
    type: str
    value: float | None
    unit: str | None
    category_value: int | None
    at: datetime
    source_name: str | None
    origin: str


class RawSample(BaseModel):
    start: datetime
    end: datetime
    value: float | None
    category_value: int | None
    source_name: str | None
    origin: str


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


# ---------- Workouts, Routen, Aktivitätsringe, EKG ----------
class WorkoutStatIn(BaseModel):
    type: str = Field(max_length=96)
    sum: float | None = None
    avg: float | None = None
    min: float | None = None
    max: float | None = None
    unit: str | None = Field(default=None, max_length=32)


class WorkoutIn(BaseModel):
    hk_uuid: uuid.UUID
    activity_type: int
    activity_name: str = Field(max_length=64)
    start: datetime
    end: datetime
    duration_s: float = Field(ge=0)
    distance_m: float | None = Field(default=None, ge=0)
    energy_kcal: float | None = Field(default=None, ge=0)
    elevation_gain_m: float | None = None
    avg_hr: float | None = None
    max_hr: float | None = None
    indoor: bool | None = None
    source_name: str | None = Field(default=None, max_length=120)
    source_device: str | None = Field(default=None, max_length=120)
    metadata: dict[str, str | int | float | bool] | None = None
    statistics: list[WorkoutStatIn] = Field(default_factory=list, max_length=60)
    source_record_id: str | None = Field(default=None, max_length=128)


class WorkoutBatchIn(BaseModel):
    batch_id: uuid.UUID
    device_id: uuid.UUID
    workouts: list[WorkoutIn] = Field(default_factory=list, max_length=200)
    deleted_uuids: list[uuid.UUID] = Field(default_factory=list, max_length=5000)
    replaced_record_ids: RecordIds = Field(default_factory=list, max_length=500)
    deleted_record_ids: RecordIds = Field(default_factory=list, max_length=5000)
    anchor: str | None = Field(default=None, max_length=100_000)
    history_complete: bool = False


class RoutePointIn(BaseModel):
    t: datetime
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    alt: float | None = None
    h_acc: float | None = None
    v_acc: float | None = None
    speed: float | None = None
    course: float | None = None


class RouteChunkIn(BaseModel):
    device_id: uuid.UUID
    offset: int = Field(ge=0)
    points: list[RoutePointIn] = Field(max_length=5000)


class ActivitySummaryIn(BaseModel):
    day: date
    active_energy_kcal: float | None = None
    active_energy_goal: float | None = None
    exercise_min: float | None = None
    exercise_goal: float | None = None
    stand_hours: float | None = None
    stand_goal: float | None = None


class ActivityBatchIn(BaseModel):
    batch_id: uuid.UUID
    device_id: uuid.UUID
    summaries: list[ActivitySummaryIn] = Field(default_factory=list, max_length=2000)
    anchor: str | None = Field(default=None, max_length=100_000)
    history_complete: bool = False


class EcgIn(BaseModel):
    hk_uuid: uuid.UUID
    start: datetime
    sampling_frequency: float | None = None
    classification: str | None = Field(default=None, max_length=64)
    average_hr: float | None = None
    symptoms: list[str] = Field(default_factory=list, max_length=20)
    voltages_uv: list[float] | None = Field(default=None, max_length=40_000)


class EcgBatchIn(BaseModel):
    batch_id: uuid.UUID
    device_id: uuid.UUID
    records: list[EcgIn] = Field(default_factory=list, max_length=50)
    deleted_uuids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    anchor: str | None = Field(default=None, max_length=100_000)
    history_complete: bool = False


# ---------- Auswertungen ----------
class WorkoutSummary(ORM):
    id: uuid.UUID
    activity_type: int
    activity_name: str
    start_at: datetime
    end_at: datetime
    duration_s: float
    distance_m: float | None
    energy_kcal: float | None
    elevation_gain_m: float | None
    avg_hr: float | None
    max_hr: float | None
    indoor: bool | None
    source_name: str | None
    has_route: bool
    origins: list[str]


class ZoneOut(BaseModel):
    zone: int
    label: str
    from_bpm: int
    to_bpm: int | None
    seconds: float


class WorkoutStatOut(ORM):
    stat_type: str
    sum: float | None
    avg: float | None
    min: float | None
    max: float | None
    unit: str | None


class WorkoutDetail(WorkoutSummary):
    statistics: list[WorkoutStatOut]
    zones: list[ZoneOut]
    max_hr_setting: int


class PreferencesIn(BaseModel):
    max_hr: int | None = Field(default=None, ge=100, le=240)
