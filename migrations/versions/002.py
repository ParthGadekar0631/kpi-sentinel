from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("ALTER TABLE ingestion_run ADD COLUMN audit jsonb NOT NULL DEFAULT '{}'")
