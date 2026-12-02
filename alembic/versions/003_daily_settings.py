"""003_daily_settings

Revision ID: 003_daily_settings
Revises: 002_subscriptions_and_profiles
Create Date: 2026-12-02 14:37:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "003_daily_settings"
down_revision: Union[str, None] = "002_subscriptions_and_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "daily_settings" not in existing:
        op.create_table(
            "daily_settings",
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.user_id"), primary_key=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("time_local", sa.String(5), nullable=False, server_default="12:00"),
            sa.Column("tz", sa.String(64), nullable=False, server_default="Europe/Moscow"),
            sa.Column("filter", sa.String(50), nullable=False, server_default="my_sign"),
            sa.Column("tarot_enabled", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("tarot_until", sa.DateTime(), nullable=True),
            sa.Column("tarot_time_local", sa.String(5), nullable=False, server_default="12:00"),
            sa.Column("tarot_demo_shown", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("tarot_draw_count", sa.Integer(), nullable=False, server_default="0"),
        )
        bind.execute(sa.text("""
            INSERT OR IGNORE INTO daily_settings (user_id, enabled, time_local, tz, filter, tarot_enabled, tarot_time_local, tarot_demo_shown, tarot_draw_count)
            SELECT
                u.user_id,
                COALESCE(u.notifications_enabled, 1),
                '12:00',
                COALESCE(p.timezone, 'Europe/Moscow'),
                'my_sign',
                0,
                '12:00',
                0,
                0
            FROM users u
            LEFT JOIN user_profiles p ON p.user_id = u.user_id
        """))


def downgrade() -> None:
    op.drop_table("daily_settings")
