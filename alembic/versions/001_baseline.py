"""001_baseline

Revision ID: 001_baseline
Revises:
Create Date: 2026-12-02 14:35:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("user_id", sa.BigInteger(), primary_key=True),
            sa.Column("first_name", sa.String(100), nullable=True),
            sa.Column("last_name", sa.String(100), nullable=True),
            sa.Column("username", sa.String(100), nullable=True),
            sa.Column("gender", sa.String(10), nullable=True),
            sa.Column("dob", sa.Date(), nullable=True),
            sa.Column("zodiac_sign", sa.String(20), nullable=True),
            sa.Column("registration_date", sa.DateTime(), nullable=True),
            sa.Column("trial_forecasts_left", sa.Integer(), default=3),
            sa.Column("stars_balance", sa.Integer(), default=0),
            sa.Column("is_max_subscriber", sa.Boolean(), default=False),
            sa.Column("max_expires_at", sa.DateTime(), nullable=True),
            sa.Column("free_uses_left", sa.Integer(), default=3),
            sa.Column("free_period_start", sa.DateTime(), nullable=True),
            sa.Column("last_free_reset", sa.DateTime(), nullable=True),
            sa.Column("last_forecast_date", sa.Date(), nullable=True),
            sa.Column("last_forecast_sign", sa.String(20), nullable=True),
            sa.Column("last_dob_change", sa.DateTime(), nullable=True),
            sa.Column("dob_change_count", sa.Integer(), default=0),
            sa.Column("subscription_tier", sa.Integer(), default=0),
            sa.Column("sub_expires_at", sa.DateTime(), nullable=True),
            sa.Column("unlocked_matrix", sa.Boolean(), default=False),
            sa.Column("unlocked_compatibility", sa.Boolean(), default=False),
            sa.Column("notification_time", sa.String(5), default="19:00"),
            sa.Column("notifications_enabled", sa.Boolean(), default=True),
            sa.Column("referred_by", sa.BigInteger(), nullable=True),
            sa.Column("is_normis_mode", sa.Boolean(), default=False),
            sa.Column("lucky_number", sa.Integer(), nullable=True),
            sa.Column("destiny_arcanum", sa.Integer(), nullable=True),
            sa.Column("money_number", sa.Integer(), nullable=True),
            sa.Column("pythagoras_cached", sa.String(5000), nullable=True),
            sa.Column("timezone", sa.String(50), default="Europe/Moscow"),
            sa.Column("birth_time", sa.String(5), nullable=True),
            sa.Column("birth_city", sa.String(100), nullable=True),
            sa.Column("natal_sun", sa.String(50), nullable=True),
            sa.Column("natal_moon", sa.String(50), nullable=True),
            sa.Column("natal_asc", sa.String(50), nullable=True),
            sa.Column("last_command_id", sa.String(50), nullable=True),
            sa.Column("last_push_sent_at", sa.DateTime(), nullable=True),
            sa.Column("last_active_at", sa.DateTime(), nullable=True),
            sa.Column("unlocked_features", sa.String(2000), nullable=True),
            sa.Column("pending_feature", sa.String(100), nullable=True),
            sa.Column("expiry_notified_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )
    if "payments" not in existing:
        op.create_table(
            "payments",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("telegram_charge_id", sa.String(100), unique=True, nullable=False),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(10), default="XTR"),
            sa.Column("payload", sa.String(200), nullable=False),
            sa.Column("status", sa.String(20), default="completed"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
        )
    if "promo_codes" not in existing:
        op.create_table(
            "promo_codes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(50), unique=True, nullable=False),
            sa.Column("tier", sa.Integer(), default=1),
            sa.Column("duration_days", sa.Integer(), default=30),
            sa.Column("max_uses", sa.Integer(), default=10),
            sa.Column("current_uses", sa.Integer(), default=0),
            sa.Column("valid_until", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
        )
    if "promo_usages" not in existing:
        op.create_table(
            "promo_usages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("promo_code", sa.String(50), nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("used_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    pass
