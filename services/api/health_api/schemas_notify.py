import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["sync_problem", "import_error", "report_ready", "goal_progress", "goal_achieved", "trend", "admin_message", "weekly_summary", "checkup", "checkup_report"]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    title: str
    body: str
    data: dict[str, Any]
    created_at: datetime
    read_at: datetime | None


class UnreadCount(BaseModel):
    count: int


class KindSetting(BaseModel):
    kind: Kind
    enabled: bool = True
    push: bool = True


class SettingsIn(BaseModel):
    kinds: list[KindSetting]


class SettingsOut(BaseModel):
    kinds: list[KindSetting]
    subscriptions: int = 0


class AdminMessageIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=2000)
    user_ids: list[uuid.UUID] | None = None  # None = alle aktiven Benutzer


class AdminMessageOut(BaseModel):
    sent: int
    skipped: int


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=255)
    auth: str = Field(min_length=1, max_length=64)


class SubscribeIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1024, pattern=r"^https://")
    keys: PushKeys
    user_agent: str | None = Field(default=None, max_length=255)


class UnsubscribeIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1024)


class VapidKeyOut(BaseModel):
    public_key: str


class PushTestOut(BaseModel):
    subscriptions: int
    delivered: int


class GoalIn(BaseModel):
    metric: str = Field(min_length=1, max_length=96)
    period: Literal["day", "week", "month"]
    target: float = Field(gt=0, lt=1e9)
    comparison: Literal["gte", "lte"] = "gte"
    enabled: bool = True


class GoalUpdate(BaseModel):
    period: Literal["day", "week", "month"] | None = None
    target: float | None = Field(default=None, gt=0, lt=1e9)
    comparison: Literal["gte", "lte"] | None = None
    enabled: bool | None = None


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    metric: str
    period: str
    target: float
    comparison: str
    enabled: bool
    created_at: datetime
