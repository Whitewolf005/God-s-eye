"""RTSP camera profile fields; revision 0002."""
from alembic import op
import sqlalchemy as sa
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    existing = {c['name'] for c in sa.inspect(bind).get_columns('cameras')}
    columns = [
        sa.Column('host', sa.String(64), nullable=True),
        sa.Column('port', sa.Integer(), nullable=True),
        sa.Column('stream_path', sa.String(300), nullable=True),
        sa.Column('username', sa.String(120), nullable=True),
        sa.Column('encrypted_password', sa.Text(), nullable=True),
        sa.Column('last_test_status', sa.String(40), nullable=True),
        sa.Column('last_test_at', sa.DateTime(timezone=True), nullable=True),
    ]
    for c in columns:
        if c.name not in existing: op.add_column('cameras', c)

def downgrade():
    for name in ('last_test_at','last_test_status','encrypted_password','username','stream_path','port','host'):
        op.drop_column('cameras', name)
