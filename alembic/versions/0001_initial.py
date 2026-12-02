"""Initial schema for English Teacher Bot."""
from alembic import op
import sqlalchemy as sa
from src.infrastructure.db.base import Base
import src.infrastructure.db.models  # noqa: F401
revision="0001_initial"
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    bind=op.get_bind()
    Base.metadata.create_all(bind=bind)
def downgrade():
    bind=op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
