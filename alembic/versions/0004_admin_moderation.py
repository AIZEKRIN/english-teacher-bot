"""Admin moderation: users.is_banned / premium fields + admin_audit journal.

Идемпотентная миграция в стиле 0002: колонки/таблицы добавляются,
только если их ещё нет (совместимо с dev-режимом create_all).
Premium-поля заложены здесь, чтобы ручная выдача из админки работала
до подключения оплаты Stars (этап 2).
"""
import sqlalchemy as sa

from alembic import op

revision = "0004_admin_moderation"
down_revision = "0002_product_upgrade"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()
    user_columns = {c["name"] for c in inspector.get_columns("users")}

    if "is_banned" not in user_columns:
        op.add_column("users", sa.Column("is_banned", sa.Boolean(), nullable=False, server_default="0"))
    if "is_premium" not in user_columns:
        op.add_column("users", sa.Column("is_premium", sa.Boolean(), nullable=False, server_default="0"))
    if "premium_until" not in user_columns:
        op.add_column("users", sa.Column("premium_until", sa.DateTime(), nullable=True))

    if "admin_audit" not in tables:
        op.create_table(
            "admin_audit",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("admin_id", sa.Integer(), nullable=False),
            sa.Column("action", sa.String(80), nullable=False),
            sa.Column("target_user_id", sa.Integer(), nullable=True),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        )
        op.create_index("ix_admin_audit_admin_id", "admin_audit", ["admin_id"])
        op.create_index("ix_admin_audit_created_at", "admin_audit", ["created_at"])


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "admin_audit" in inspector.get_table_names():
        op.drop_table("admin_audit")
    user_columns = {c["name"] for c in inspector.get_columns("users")}
    for column in ("premium_until", "is_premium", "is_banned"):
        if column in user_columns:
            op.drop_column("users", column)
