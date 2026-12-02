"""002_subscriptions_and_profiles

Revision ID: 002_subscriptions_and_profiles
Revises: 001_baseline
Create Date: 2026-12-02 14:36:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "002_subscriptions_and_profiles"
down_revision: Union[str, None] = "001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "subscriptions" not in existing:
        op.create_table(
            "subscriptions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.user_id"), nullable=False, index=True),
            sa.Column("tier", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("started_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("is_infinite", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("notify_expiry", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("source", sa.String(50), nullable=False, server_default="migration"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        bind.execute(sa.text("""
            INSERT INTO subscriptions (user_id, tier, started_at, expires_at, is_infinite, notify_expiry, source, created_at)
            SELECT
                user_id,
                CASE WHEN is_max_subscriber = 1 OR subscription_tier >= 2 THEN 2 ELSE 0 END,
                COALESCE(registration_date, CURRENT_TIMESTAMP),
                COALESCE(max_expires_at, sub_expires_at),
                CASE WHEN COALESCE(max_expires_at, sub_expires_at) >= '2090-01-01' THEN 1 ELSE 0 END,
                1,
                'migration',
                CURRENT_TIMESTAMP
            FROM users
            WHERE is_max_subscriber = 1 OR subscription_tier >= 2
        """))

    if "user_profiles" not in existing:
        op.create_table(
            "user_profiles",
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.user_id"), primary_key=True),
            sa.Column("timezone", sa.String(64), nullable=False, server_default="Europe/Moscow"),
            sa.Column("birth_time", sa.String(5), nullable=True),
            sa.Column("birth_city", sa.String(100), nullable=True),
            sa.Column("zodiac_sign", sa.String(20), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        bind.execute(sa.text("""
            INSERT OR IGNORE INTO user_profiles (user_id, timezone, birth_time, birth_city, zodiac_sign, updated_at)
            SELECT
                user_id,
                CASE WHEN timezone IS NULL OR timezone = '' OR timezone = 'UTC' THEN 'Europe/Moscow' ELSE timezone END,
                birth_time,
                birth_city,
                zodiac_sign,
                COALESCE(updated_at, CURRENT_TIMESTAMP)
            FROM users
        """))


def downgrade() -> None:
    op.drop_table("user_profiles")
    op.drop_table("subscriptions")
