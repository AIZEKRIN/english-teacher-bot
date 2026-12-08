"""Product upgrade: content metadata, durable duel deadlines, memory and AI usage."""
import sqlalchemy as sa

from alembic import op

revision = "0002_product_upgrade"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade():
    # Fresh installs are handled by metadata/create_all; this revision is primarily for existing DBs.
    bind=op.get_bind()
    insp=sa.inspect(bind)
    tables=insp.get_table_names()
    if "lessons" in tables:
        cols={c["name"] for c in insp.get_columns("lessons")}
        if "skill" not in cols: op.add_column("lessons", sa.Column("skill",sa.String(40),nullable=True))
        if "topic" not in cols: op.add_column("lessons", sa.Column("topic",sa.String(120),nullable=True))
        if "difficulty" not in cols: op.add_column("lessons", sa.Column("difficulty",sa.Integer(),nullable=True))
    if "duels" in tables:
        cols={c["name"] for c in insp.get_columns("duels")}
        if "question_deadline_at" not in cols: op.add_column("duels",sa.Column("question_deadline_at",sa.DateTime(),nullable=True))
    if "ai_usage" not in tables:
        op.create_table("ai_usage",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("user_id",sa.Integer(),nullable=False),sa.Column("day",sa.DateTime(),nullable=False),sa.Column("requests",sa.Integer(),server_default="0"),sa.Column("input_tokens",sa.Integer(),server_default="0"),sa.Column("output_tokens",sa.Integer(),server_default="0"),sa.Column("created_at",sa.DateTime(),server_default=sa.func.now()),sa.ForeignKeyConstraint(["user_id"],["users.user_id"],ondelete="CASCADE"))
        op.create_index("ix_ai_usage_user_id","ai_usage",["user_id"]); op.create_index("ix_ai_usage_day","ai_usage",["day"])
    if "learner_memory" not in tables:
        op.create_table("learner_memory",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("user_id",sa.Integer(),nullable=False),sa.Column("key",sa.String(80),nullable=False),sa.Column("value",sa.Text(),nullable=False),sa.Column("updated_at",sa.DateTime(),server_default=sa.func.now()),sa.ForeignKeyConstraint(["user_id"],["users.user_id"],ondelete="CASCADE")); op.create_index("ix_learner_memory_user_id","learner_memory",["user_id"]); op.create_index("ix_learner_memory_key","learner_memory",["key"])

def downgrade():
    pass
