"""Local developer baseline, preserves existing starter tables.

Revision ID: 0001
Revises:
This migration supports the v0.1 demo schema or a fresh local database.
It is not a substitute for a reviewed production baseline migration.
"""
from alembic import op
import sqlalchemy as sa
from app.db import Base
from app import models  # noqa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind, checkfirst=True)
    columns = {col["name"] for col in sa.inspect(bind).get_columns("cameras")}
    if "media_path" not in columns:
        op.add_column("cameras", sa.Column("media_path", sa.String(100), nullable=True))
    if "enabled" not in columns:
        op.add_column("cameras", sa.Column("enabled", sa.Boolean(), nullable=True, server_default=sa.true()))
        op.alter_column("cameras", "enabled", nullable=False, server_default=None)

def downgrade():
    # Deliberately non-destructive: existing v0.1 tables may contain user data.
    pass
