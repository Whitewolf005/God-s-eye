"""Create the local development tenant without seeding fake sites or cameras.

Run after Alembic upgrade: python -m app.bootstrap
This is NOT multi-tenant production provisioning.
"""
from sqlalchemy import select
from .db import SessionLocal
from .models import Tenant


def run():
    with SessionLocal() as db:
        existing = db.scalar(select(Tenant).where(Tenant.name == 'Demo Warehouse'))
        if existing is None:
            db.add(Tenant(name='Demo Warehouse'))
            db.commit()
            print('Local development workspace initialized. No sites or cameras created.')
        else:
            print('Local development workspace exists. No sites or cameras changed.')


if __name__ == '__main__':
    run()
