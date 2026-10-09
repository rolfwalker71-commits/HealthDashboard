"""Workouts, GPS-Routen, Aktivitätsringe, EKG, Benutzereinstellungen

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-09
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def _fk(name, col, ref, ondelete="CASCADE"):
    return sa.ForeignKeyConstraint([col], [ref], name=name, ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "workouts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("hk_uuid", sa.Uuid(), nullable=False),
        sa.Column("activity_type", sa.Integer(), nullable=False),
        sa.Column("activity_name", sa.String(64), nullable=False),
        sa.Column("start_at", TS, nullable=False),
        sa.Column("end_at", TS, nullable=False),
        sa.Column("duration_s", sa.Float(), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=True),
        sa.Column("energy_kcal", sa.Float(), nullable=True),
        sa.Column("elevation_gain_m", sa.Float(), nullable=True),
        sa.Column("avg_hr", sa.Float(), nullable=True),
        sa.Column("max_hr", sa.Float(), nullable=True),
        sa.Column("indoor", sa.Boolean(), nullable=True),
        sa.Column("source_name", sa.String(120), nullable=True),
        sa.Column("source_device", sa.String(120), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("has_route", sa.Boolean(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        _fk("fk_workouts_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_workouts"),
        sa.UniqueConstraint("user_id", "hk_uuid", name="uq_workouts_user_hk"),
    )
    op.create_index("ix_workouts_user_start", "workouts", ["user_id", "start_at"])
    op.create_table(
        "workout_statistics",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workout_id", sa.Uuid(), nullable=False),
        sa.Column("stat_type", sa.String(96), nullable=False),
        sa.Column("sum", sa.Float(), nullable=True),
        sa.Column("avg", sa.Float(), nullable=True),
        sa.Column("min", sa.Float(), nullable=True),
        sa.Column("max", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(32), nullable=True),
        _fk("fk_workout_statistics_workout_id_workouts", "workout_id", "workouts.id"),
        sa.PrimaryKeyConstraint("id", name="pk_workout_statistics"),
    )
    op.create_index("ix_workout_statistics_workout_id", "workout_statistics", ["workout_id"])
    op.create_table(
        "workout_routes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workout_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("point_count", sa.Integer(), nullable=False),
        _fk("fk_workout_routes_workout_id_workouts", "workout_id", "workouts.id"),
        _fk("fk_workout_routes_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_workout_routes"),
        sa.UniqueConstraint("workout_id", name="uq_workout_routes_workout_id"),
    )
    op.create_index("ix_workout_routes_user_id", "workout_routes", ["user_id"])
    op.create_table(
        "route_points",
        sa.Column("route_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("t", TS, nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("alt", sa.Float(), nullable=True),
        sa.Column("h_acc", sa.Float(), nullable=True),
        sa.Column("v_acc", sa.Float(), nullable=True),
        sa.Column("speed", sa.Float(), nullable=True),
        sa.Column("course", sa.Float(), nullable=True),
        _fk("fk_route_points_route_id_workout_routes", "route_id", "workout_routes.id"),
        sa.PrimaryKeyConstraint("route_id", "seq", name="pk_route_points"),
    )
    op.create_table(
        "activity_summaries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("active_energy_kcal", sa.Float(), nullable=True),
        sa.Column("active_energy_goal", sa.Float(), nullable=True),
        sa.Column("exercise_min", sa.Float(), nullable=True),
        sa.Column("exercise_goal", sa.Float(), nullable=True),
        sa.Column("stand_hours", sa.Float(), nullable=True),
        sa.Column("stand_goal", sa.Float(), nullable=True),
        _fk("fk_activity_summaries_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_activity_summaries"),
        sa.UniqueConstraint("user_id", "day", name="uq_activity_summaries_user_day"),
    )
    op.create_table(
        "ecg_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("hk_uuid", sa.Uuid(), nullable=False),
        sa.Column("start_at", TS, nullable=False),
        sa.Column("sampling_frequency", sa.Float(), nullable=True),
        sa.Column("classification", sa.String(64), nullable=True),
        sa.Column("average_hr", sa.Float(), nullable=True),
        sa.Column("symptoms", sa.JSON(), nullable=True),
        sa.Column("voltages_uv", sa.JSON(), nullable=True),
        _fk("fk_ecg_records_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("id", name="pk_ecg_records"),
        sa.UniqueConstraint("user_id", "hk_uuid", name="uq_ecg_records_user_hk"),
    )
    op.create_table(
        "user_preferences",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        _fk("fk_user_preferences_user_id_users", "user_id", "users.id"),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_preferences"),
    )


def downgrade() -> None:
    for t in ("user_preferences", "ecg_records", "activity_summaries", "route_points", "workout_routes",
              "workout_statistics", "workouts"):
        op.drop_table(t)
