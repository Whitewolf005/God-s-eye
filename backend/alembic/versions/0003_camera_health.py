"""God's Eye v0.4 local camera health timeline (non-destructive)."""
from alembic import op
import sqlalchemy as sa
revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = sa.inspect(bind).get_table_names()
    if 'camera_health' not in tables:
        op.create_table('camera_health',
            sa.Column('camera_id', sa.String(36), sa.ForeignKey('cameras.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('status', sa.String(40), nullable=False),
            sa.Column('codecs', sa.String(120), nullable=True),
            sa.Column('readers', sa.Integer, nullable=False),
            sa.Column('last_checked_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('last_online_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False))
    if 'camera_health_transitions' not in tables:
        op.create_table('camera_health_transitions',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('camera_id', sa.String(36), sa.ForeignKey('cameras.id', ondelete='CASCADE'), nullable=False),
            sa.Column('previous_status', sa.String(40), nullable=True),
            sa.Column('status', sa.String(40), nullable=False),
            sa.Column('changed_at', sa.DateTime(timezone=True), nullable=False))
    indexes = {idx['name'] for idx in sa.inspect(bind).get_indexes('camera_health_transitions')}
    if 'ix_camera_health_transitions_camera_at' not in indexes:
        op.create_index('ix_camera_health_transitions_camera_at', 'camera_health_transitions', ['camera_id','changed_at'])


def downgrade():
    # Keep a history record rather than destroy user data during a rollback.
    pass
