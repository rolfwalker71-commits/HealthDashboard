import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReportCreate(BaseModel):
    kind: Literal["weekly", "monthly", "custom"]
    start: date | None = None
    end: date | None = None
    include_ai: bool = False


class ReportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    kind: str
    title: str
    period_start: date
    period_end: date
    created_at: datetime
    status: str
    data_as_of: datetime | None
    has_ai_comment: bool = False
    automatic: bool = False


class ReportOut(ReportSummary):
    data: dict[str, Any]
    ai_comment: str | None = None


class ScheduleItem(BaseModel):
    kind: Literal["weekly", "monthly"]
    enabled: bool = False
    include_ai: bool = False
    last_run_at: datetime | None = Field(default=None)


class SchedulesIn(BaseModel):
    schedules: list[ScheduleItem]


class SchedulesOut(BaseModel):
    schedules: list[ScheduleItem]
