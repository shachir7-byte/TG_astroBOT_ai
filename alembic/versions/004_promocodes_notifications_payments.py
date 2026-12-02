"""004_promocodes_notifications_payments

Revision ID: 004_promocodes_notifications_payments
Revises: 003_daily_settings
Create Date: 2026-12-02 14:38:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

from app.config import (
    PROMO_STAR_CODE,
    PROMO_STAR_DURATION_DAYS,
    PROMO_STAR_MAX_ACTIVATIONS,
    PROMO_STAR_EXPIRES_AT,
)

revision: str = "004_promocodes_notifications_payments"
down_revision: Union[str, None] = "003_daily_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "promocodes" not in existing:
        op.create_table(
            "promocodes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(50), unique=True, nullable=False, index=True),
            sa.Column("kind", sa.String(30), nullable=False, server_default="max"),
            sa.Column("duration_days", sa.Integer(), nullable=False, server_default="2"),
            sa.Column("max_activations", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("activations_used", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("active", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        bind.execute(
            sa.text("""
                INSERT OR IGNORE INTO promocodes (code, kind, duration_days, max_activations, activations_used, expires_at, active, created_at)
                VALUES (:code, 'max', :dur, :max_act, 0, :exp, 1, CURRENT_TIMESTAMP)
            """),
            {
                "code": PROMO_STAR_CODE,
                "dur": PROMO_STAR_DURATION_DAYS,
                "max_act": PROMO_STAR_MAX_ACTIVATIONS,
                "exp": PROMO_STAR_EXPIRES_AT,
            },
        )

    if "sent_notifications" not in existing:
        op.create_table(
            "sent_notifications",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False, index=True),
            sa.Column("kind", sa.String(50), nullable=False, index=True),
            sa.Column("subscription_id", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sent_date", sa.Date(), nullable=False, index=True),
            sa.Column("sent_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("user_id", "kind", "subscription_id", name="uq_sent_notif_sub"),
        )

    if "payments_log" not in existing:
        op.create_table(
            "payments_log",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False, index=True),
            sa.Column("invoice_payload", sa.String(200), unique=True, nullable=False),
            sa.Column("telegram_charge_id", sa.String(100), nullable=True),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(10), nullable=False, server_default="XTR"),
            sa.Column("status", sa.String(30), nullable=False, server_default="pre_checkout"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("payments_log")
    op.drop_table("sent_notifications")
    op.drop_table("promocodes")
