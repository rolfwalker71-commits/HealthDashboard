"""Tabellen für Berichte. Basis und Hilfen kommen aus models.py."""
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base, _ts, utcnow


class Report(Base):
    """Ein berechneter Bericht (Kennzahlen als JSON). Enthält nie GPS-Koordinaten."""

    __tablename__ = "reports"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))  # weekly | monthly | custom
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="ready")
    title: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ai_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_as_of: Mapped[datetime | None] = _ts(nullable=True)
    # Nur bei automatisch erzeugten Berichten gesetzt ("<kind>:<start>:<end>"): erzwingt einen Bericht je Periode.
    auto_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    __table_args__ = (
        UniqueConstraint("user_id", "auto_key", name="uq_reports_user_auto_key"),
        Index("ix_reports_user_created", "user_id", "created_at"),
    )


class ReportSchedule(Base):
    __tablename__ = "report_schedules"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)  # weekly | monthly
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    include_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    last_run_at: Mapped[datetime | None] = _ts(nullable=True)
