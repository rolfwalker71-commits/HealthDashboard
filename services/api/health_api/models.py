import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, MetaData, String, Text,
    UniqueConstraint, Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def utcnow() -> datetime:
    return datetime.now(UTC)


def _ts(**kw: Any):
    return mapped_column(DateTime(timezone=True), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16), default="member")  # admin | member
    locale: Mapped[str] = mapped_column(String(8), default="de-CH")
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Zurich")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    updated_at: Mapped[datetime] = _ts(default=utcnow, onupdate=utcnow)


class Family(Base):
    __tablename__ = "families"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = _ts(default=utcnow)


class FamilyMember(Base):
    __tablename__ = "family_members"
    family_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("families.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner | member
    created_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (Index("ix_family_members_user_id", "user_id"),)


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(16), default="member")
    family_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("families.id", ondelete="SET NULL"), nullable=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime] = _ts()
    accepted_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)


class Device(Base):
    __tablename__ = "devices"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    platform: Mapped[str] = mapped_column(String(16))  # ios | web | other
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    last_seen_at: Mapped[datetime | None] = _ts(nullable=True)
    revoked_at: Mapped[datetime | None] = _ts(nullable=True)
    __table_args__ = (Index("ix_devices_user_id", "user_id"),)


class Session(Base):
    """Eine Zeile pro Refresh-Token. `chain_id` verbindet rotierte Tokens einer Anmeldung."""

    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    chain_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="CASCADE"), nullable=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    expires_at: Mapped[datetime] = _ts()
    revoked_at: Mapped[datetime | None] = _ts(nullable=True)
    __table_args__ = (
        Index("ix_sessions_chain_id", "chain_id"),
        Index("ix_sessions_user_id", "user_id"),
    )


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = _ts()
    used_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (Index("ix_password_resets_user_id", "user_id"),)


class AuditEvent(Base):
    """Enthält bewusst keine Gesundheitsdaten, nur Metadaten zu Aktionen."""

    __tablename__ = "audit_events"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64))
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (
        Index("ix_audit_events_created_at", "created_at"),
        Index("ix_audit_events_user_id", "user_id"),
    )


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = _ts(default=utcnow, onupdate=utcnow)


class HealthSample(Base):
    """Ein HealthKit-Sample (Quantity oder Category). Eindeutig pro Benutzer über die HealthKit-UUID."""

    __tablename__ = "health_samples"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    hk_uuid: Mapped[uuid.UUID] = mapped_column(Uuid)
    type: Mapped[str] = mapped_column(String(96))
    start_at: Mapped[datetime] = _ts()
    end_at: Mapped[datetime] = _ts()
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    origin: Mapped[str] = mapped_column(String(16), default="apple_health", server_default="apple_health")
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)  # nur Health Connect
    source_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_bundle: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_device: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sample_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON, nullable=True)
    upload_device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (
        UniqueConstraint("user_id", "hk_uuid", name="uq_health_samples_user_hk"),
        Index("ix_health_samples_user_type_start", "user_id", "type", "start_at"),
        Index("ix_health_samples_user_record", "user_id", "source_record_id"),
    )


class SyncState(Base):
    """Bestätigter Synchronisationsstand je Gerät und Datentyp."""

    __tablename__ = "sync_states"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    data_type: Mapped[str] = mapped_column(String(96))
    anchor: Mapped[str | None] = mapped_column(Text, nullable=True)
    history_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    sample_count: Mapped[int] = mapped_column(BigInteger, default=0)
    deleted_count: Mapped[int] = mapped_column(BigInteger, default=0)
    last_synced_at: Mapped[datetime | None] = _ts(nullable=True)
    __table_args__ = (UniqueConstraint("device_id", "data_type", name="uq_sync_states_device_type"),)


class SyncBatch(Base):
    """Idempotenzschlüssel: die vom Client erzeugte Batch-ID wird genau einmal verarbeitet."""

    __tablename__ = "sync_batches"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    data_type: Mapped[str] = mapped_column(String(96))
    received_at: Mapped[datetime] = _ts(default=utcnow)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    inserted_count: Mapped[int] = mapped_column(Integer, default=0)
    deleted_count: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_sync_batches_user_id", "user_id"),)


class SyncDeletion(Base):
    __tablename__ = "sync_deletions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    hk_uuid: Mapped[uuid.UUID] = mapped_column(Uuid)
    data_type: Mapped[str] = mapped_column(String(96))
    deleted_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (Index("ix_sync_deletions_user_id", "user_id"),)


class SyncError(Base):
    """Vom Client gemeldete Fehler. Enthält nur technische Meldungen, keine Gesundheitswerte."""

    __tablename__ = "sync_errors"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("devices.id", ondelete="SET NULL"), nullable=True
    )
    data_type: Mapped[str | None] = mapped_column(String(96), nullable=True)
    message: Mapped[str] = mapped_column(String(500))
    occurred_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (Index("ix_sync_errors_user_id", "user_id"),)


class DailyAggregate(Base):
    """Reproduzierbare Tagesaggregation aus den Rohdaten (siehe aggregate.py). Tag = Kalendertag in der Benutzerzeitzone."""

    __tablename__ = "daily_aggregates"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(96))
    day: Mapped[date] = mapped_column(Date)
    count: Mapped[int] = mapped_column(Integer)
    sum: Mapped[float | None] = mapped_column(Float, nullable=True)
    min: Mapped[float | None] = mapped_column(Float, nullable=True)
    max: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    primary_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    origins: Mapped[str | None] = mapped_column(String(40), nullable=True)  # kommagetrennt, siehe origin.py
    scope: Mapped[str] = mapped_column(String(16), default="all", server_default="all")  # siehe platform_filter.py
    __table_args__ = (UniqueConstraint("user_id", "type", "day", "scope", name="uq_daily_aggregates_user_type_day"),)


class Dashboard(Base):
    __tablename__ = "dashboards"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    updated_at: Mapped[datetime] = _ts(default=utcnow, onupdate=utcnow)
    __table_args__ = (Index("ix_dashboards_user_id", "user_id"),)


class DashboardWidget(Base):
    __tablename__ = "dashboard_widgets"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    dashboard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dashboards.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)
    width: Mapped[int] = mapped_column(Integer, default=1)
    height: Mapped[int] = mapped_column(Integer, default=1)
    __table_args__ = (Index("ix_dashboard_widgets_dashboard_id", "dashboard_id"),)


class Workout(Base):
    __tablename__ = "workouts"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    hk_uuid: Mapped[uuid.UUID] = mapped_column(Uuid)
    activity_type: Mapped[int] = mapped_column(Integer)
    activity_name: Mapped[str] = mapped_column(String(64))
    start_at: Mapped[datetime] = _ts()
    end_at: Mapped[datetime] = _ts()
    duration_s: Mapped[float] = mapped_column(Float)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    elevation_gain_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    indoor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_device: Mapped[str | None] = mapped_column(String(120), nullable=True)
    workout_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON, nullable=True)
    has_route: Mapped[bool] = mapped_column(Boolean, default=False)
    origin: Mapped[str] = mapped_column(String(16), default="apple_health", server_default="apple_health")
    source_record_id: Mapped[str | None] = mapped_column(String(128), nullable=True)  # nur Health Connect
    created_at: Mapped[datetime] = _ts(default=utcnow)
    __table_args__ = (
        UniqueConstraint("user_id", "hk_uuid", name="uq_workouts_user_hk"),
        Index("ix_workouts_user_start", "user_id", "start_at"),
    )

    @property
    def origins(self) -> list[str]:
        """Plattformen dieses Trainings; mehrere, wenn `origin.merge_workouts` Doppelte zusammengefasst hat."""
        return getattr(self, "merged_origins", None) or [self.origin or "apple_health"]


class WorkoutStatistic(Base):
    __tablename__ = "workout_statistics"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    workout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workouts.id", ondelete="CASCADE"))
    stat_type: Mapped[str] = mapped_column(String(96))
    sum: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    min: Mapped[float | None] = mapped_column(Float, nullable=True)
    max: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    __table_args__ = (Index("ix_workout_statistics_workout_id", "workout_id"),)


class WorkoutRoute(Base):
    """GPS-Route eines Workouts. Besonders sensibel: nie automatisch freigegeben."""

    __tablename__ = "workout_routes"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    workout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workouts.id", ondelete="CASCADE"), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    point_count: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_workout_routes_user_id", "user_id"),)


class RoutePoint(Base):
    __tablename__ = "route_points"
    route_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workout_routes.id", ondelete="CASCADE"), primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    t: Mapped[datetime] = _ts()
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    alt: Mapped[float | None] = mapped_column(Float, nullable=True)
    h_acc: Mapped[float | None] = mapped_column(Float, nullable=True)
    v_acc: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    course: Mapped[float | None] = mapped_column(Float, nullable=True)


class ActivitySummary(Base):
    __tablename__ = "activity_summaries"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    active_energy_kcal: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_energy_goal: Mapped[float | None] = mapped_column(Float, nullable=True)
    exercise_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    exercise_goal: Mapped[float | None] = mapped_column(Float, nullable=True)
    stand_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    stand_goal: Mapped[float | None] = mapped_column(Float, nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_activity_summaries_user_day"),)


class EcgRecord(Base):
    __tablename__ = "ecg_records"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    hk_uuid: Mapped[uuid.UUID] = mapped_column(Uuid)
    start_at: Mapped[datetime] = _ts()
    sampling_frequency: Mapped[float | None] = mapped_column(Float, nullable=True)
    classification: Mapped[str | None] = mapped_column(String(64), nullable=True)
    average_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    symptoms: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    voltages_uv: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "hk_uuid", name="uq_ecg_records_user_hk"),)


class UserPreference(Base):
    __tablename__ = "user_preferences"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


def as_utc(dt: datetime) -> datetime:
    """SQLite liefert naive Zeitstempel; intern ist alles UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# Weitere Tabellen liegen in eigenen Modulen; Import hier, damit Base.metadata (Alembic, Tests) alle Tabellen kennt.
from . import models_ai, models_insights, models_notify, models_reports, models_share  # noqa: E402,F401

