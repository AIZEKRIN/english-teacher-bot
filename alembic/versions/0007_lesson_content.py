"""Lesson content: AI-generated full_content cache + question bank source.

Идемпотентная миграция в стиле 0002/0004/0005/0006.
"""
import sqlalchemy as sa

from alembic import op

revision = "0007_lesson_content"
down_revision = "0006_ai_costs"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    lesson_cols = {c["name"] for c in insp.get_columns("lessons")}
    if "full_content" not in lesson_cols:
        op.add_column("lessons", sa.Column("full_content", sa.Text(), nullable=True))
    if "content_generated_at" not in lesson_cols:
        op.add_column("lessons", sa.Column("content_generated_at", sa.DateTime(), nullable=True))
    test_cols = {c["name"] for c in insp.get_columns("tests")}
    if "source" not in test_cols:
        op.add_column("tests", sa.Column("source", sa.String(20), nullable=False, server_default="seed"))


def downgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    test_cols = {c["name"] for c in insp.get_columns("tests")}
    if "source" in test_cols:
        op.drop_column("tests", "source")
    lesson_cols = {c["name"] for c in insp.get_columns("lessons")}
    for col in ("content_generated_at", "full_content"):
        if col in lesson_cols:
            op.drop_column("lessons", col)
