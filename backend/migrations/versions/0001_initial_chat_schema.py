"""Create the application authentication and conversation tables."""

from alembic import op

from chatbot.db.models import Base

revision = "0001_initial_chat_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
