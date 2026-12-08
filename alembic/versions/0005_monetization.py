"""Monetization: payments (Telegram Stars) + runtime app_settings.

Идемпотентная миграция в стиле 0002/0004.
"""
import sqlalchemy as sa

from alembic import op

revision = "0005_monetization"
down_revision = "0004_admin_moderation"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = sa.inspect(bind).get_table_names()

    if "payments" not in tables:
        op.create_table(
            "payments",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("telegram_charge_id", sa.String(255), nullable=False, unique=True),
            sa.Column("invoice_payload", sa.String(255), nullable=False, unique=True),
            sa.Column("amount_stars", sa.Integer(), nullable=False),
            sa.Column("days", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(32), nullable=False, server_default="paid"),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        )
        op.create_index("ix_payments_user_id", "payments", ["user_id"])

    if "app_settings" not in tables:
        op.create_table(
            "app_settings",
            sa.Column("key", sa.String(80), primary_key=True),
            sa.Column("value", sa.Text(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
        )


def downgrade():
    bind = op.get_bind()
    tables = sa.inspect(bind).get_table_names()
    if "payments" in tables:
        op.drop_table("payments")
    if "app_settings" in tables:
        op.drop_table("app_settings")
