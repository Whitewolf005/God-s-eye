"""Durable stream ownership, camera access generations, and revocable sessions.

Upgrade intentionally refuses duplicate stream ownership; it never auto-deletes data.
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    existing = sa.inspect(bind)
    collisions = bind.execute(sa.text("SELECT COUNT(*) FROM (SELECT media_path FROM cameras WHERE source_type <> 'rtsp' AND media_path IS NOT NULL GROUP BY media_path HAVING COUNT(*) > 1) AS collision_groups")).scalar_one()
    if collisions:
        raise RuntimeError('Migration stopped: duplicate camera source ownership detected. Resolve duplicates after backing up DB.')
    camera_cols = {c['name'] for c in existing.get_columns('cameras')}
    if 'access_version' not in camera_cols:
        op.add_column('cameras', sa.Column('access_version', sa.Integer(), nullable=False, server_default='1'))
    if 'cleanup_pending' not in camera_cols:
        op.add_column('cameras', sa.Column('cleanup_pending', sa.Boolean(), nullable=False, server_default=sa.false()))
    if 'operator_sessions' not in existing.get_table_names():
        op.create_table('operator_sessions',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('revoked', sa.Boolean(), nullable=False),
            sa.Column('media_cleanup_pending', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    elif 'media_cleanup_pending' not in {c['name'] for c in sa.inspect(bind).get_columns('operator_sessions')}:
        op.add_column('operator_sessions', sa.Column('media_cleanup_pending', sa.Boolean(), nullable=False, server_default=sa.false()))
    names = {idx['name'] for idx in sa.inspect(bind).get_indexes('cameras')}
    if 'uq_camera_stream_owner' not in names:
        op.create_index('uq_camera_stream_owner', 'cameras', ['media_path'], unique=True,
                        postgresql_where=sa.text("source_type <> 'rtsp' AND media_path IS NOT NULL"),
                        sqlite_where=sa.text("source_type <> 'rtsp' AND media_path IS NOT NULL"))


def downgrade():
    # Refuse destructive downgrade; use a backed-up DB for rollback.
    pass
