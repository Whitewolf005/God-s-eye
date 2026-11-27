"""v0.5 alpha review regressions: archived sites never regain active media access."""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_v04 import local
from app.models import Camera, CameraHealth, CameraHealthTransition, Tenant


def test_archive_hides_camera_and_prevents_reactivation_but_history_remains(local):
    client, engine, site_id = local
    with Session(engine) as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == 'Demo Warehouse'))
        cam = Camera(tenant_id=tenant.id, site_id=site_id, name='Previously monitored',
                     source_type='test_stream', state='configured', media_path='demo-entrance', enabled=False)
        db.add(cam)
        db.flush()
        cid = cam.id
        db.add(CameraHealth(camera_id=cid, status='offline', last_checked_at=datetime.now(timezone.utc)))
        db.add(CameraHealthTransition(camera_id=cid, previous_status='online',status='offline',changed_at=datetime.now(timezone.utc)))
        db.commit()
    assert client.post(f'/api/sites/{site_id}/archive').status_code == 200
    assert all(c['id'] != cid for c in client.get('/api/cameras').json())
    assert all(c['camera_id'] != cid for c in client.get('/api/coverage').json()['cameras'])
    assert client.patch(f'/api/cameras/{cid}', json={'enabled': True}).status_code == 404
    assert client.post(f'/api/cameras/{cid}/playback-ticket').status_code == 404
    assert client.get('/api/health/transitions', params={'site_id':site_id}).json()['total'] == 1
    assert client.get('/api/health/transitions', params={'camera_id':cid}).json()['total'] == 1
    assert all(s['id'] != site_id for s in client.get('/api/sites').json())
    assert any(s['id'] == site_id and s['archived'] for s in client.get('/api/sites', params={'include_archived':True}).json())
    assert client.post(f'/api/sites/{site_id}/restore').status_code == 200
    assert any(c['id'] == cid and not c['enabled'] for c in client.get('/api/cameras').json())


def test_deleting_a_camera_with_monitoring_evidence_is_blocked(local):
    client, engine, site_id = local
    with Session(engine) as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == 'Demo Warehouse'))
        cam = Camera(tenant_id=tenant.id, site_id=site_id, name='Has monitoring history',
                     source_type='test_stream', state='configured', media_path='demo-entrance', enabled=False)
        db.add(cam); db.flush()
        cid=cam.id
        db.add(CameraHealthTransition(camera_id=cid,previous_status=None,status='offline'))
        db.commit()
    res=client.delete(f'/api/cameras/{cid}')
    assert res.status_code == 409, res.text
    with Session(engine) as db:
        assert db.get(Camera, cid) is not None
        assert db.scalar(select(CameraHealthTransition.id).where(CameraHealthTransition.camera_id == cid)) is not None
