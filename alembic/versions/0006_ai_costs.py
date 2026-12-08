"""AI cost tracking: model / tts_chars / cost_rub columns on ai_usage.

Идемпотентная миграция в стиле 0002/0004/0005.
"""
import sqlalchemy as sa

from alembic import op

revision = "0006_ai_costs"
down_revision = "0005_monetization"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("ai_usage")}
    if "model" not in cols:
        op.add_column("ai_usage", sa.Column("model", sa.String(120), nullable=True))
    if "tts_chars" not in cols:
        op.add_column("ai_usage", sa.Column("tts_chars", sa.Integer(), nullable=False, server_default="0"))
    if "cost_rub" not in cols:
        op.add_column("ai_usage", sa.Column("cost_rub", sa.Float(), nullable=False, server_default="0"))


def downgrade():
    bind = op.get_bind()
    cols = {c["name"] for c in sa.inspect(bind).get_columns("ai_usage")}
    for col in ("cost_rub", "tts_chars", "model"):
        if col in cols:
            op.drop_column("ai_usage", col)
