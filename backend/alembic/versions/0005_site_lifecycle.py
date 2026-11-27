"""Additive site management for v0.5 foundation; never discard camera history."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    existing = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('sites')}
    if 'timezone' not in existing:
        op.add_column('sites', sa.Column('timezone', sa.String(64), nullable=False, server_default='UTC'))
    if 'description' not in existing:
        op.add_column('sites', sa.Column('description', sa.String(500), nullable=True))
    if 'archived_at' not in existing:
        op.add_column('sites', sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True))
    collision = op.get_bind().execute(sa.text(
        "SELECT COUNT(*) FROM (SELECT tenant_id, lower(trim(name)) AS normalized_name "
        "FROM sites WHERE archived_at IS NULL GROUP BY tenant_id, lower(trim(name)) "
        "HAVING COUNT(*) > 1) AS duplicate_sites")).scalar_one()
    if collision:
        raise RuntimeError('Migration stopped: duplicate active site names; repair after backup')
    bind = op.get_bind()
    # SQLite's Inspector silently skips reflection of expression indexes.
    if bind.dialect.name == 'sqlite':
        names = {row[0] for row in bind.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='sites'")}
    else:
        names = {i['name'] for i in sa.inspect(bind).get_indexes('sites')}
    if 'uq_active_site_name' not in names:
        op.create_index('uq_active_site_name', 'sites',
                        ['tenant_id', sa.text('lower(trim(name))')], unique=True,
                        postgresql_where=sa.text('archived_at IS NULL'),
                        sqlite_where=sa.text('archived_at IS NULL'))


def downgrade():
    # Non-destructive policy: roll back the database from a verified backup.
    pass
