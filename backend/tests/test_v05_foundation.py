"""v0.5 first-milestone negative/positive tests. Real WAN media not part of M01."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

# The v0.4 fixture intentionally patches only the development operator identity.
from test_v04 import local
from app.models import Camera, CameraHealthTransition, Site, Tenant


def test_empty_site_inventory_and_real_site_lifecycle(local):
    client, engine, seed_site = local
    # No imaginary camera cards are created by a site operation.
    start = client.get('/api/sites')
    assert start.status_code == 200 and len(start.json()) == 1
    assert start.json()[0]['camera_count'] == 0
    created = client.post('/api/sites', json={
        'name': '  Remote Warehouse  ', 'timezone': 'Asia/Kolkata', 'description': 'Pilot site',
    })
    assert created.status_code == 201, created.text
    result = created.json()
    assert result['name'] == 'Remote Warehouse'
    assert result['timezone'] == 'Asia/Kolkata'
    assert result['camera_count'] == 0
    assert client.get('/api/cameras').json() == []
    assert client.post('/api/sites', json={'name': 'remote warehouse'}).status_code == 409
    assert client.post('/api/sites', json={'name': '  '}).status_code == 422
    assert client.post('/api/sites', json={'name': 'Another', 'timezone': 'Mars/Olympus'}).status_code == 422
    assert client.patch(f"/api/sites/{result['id']}", json={'description': 'Updated'}).status_code == 200
    assert client.patch(f"/api/sites/{result['id']}", json={'name': 'Warehouse A'}).status_code == 409
    assert client.post(f"/api/sites/{result['id']}/archive").status_code == 200
    assert not any(s['id'] == result['id'] for s in client.get('/api/sites').json())
    assert client.patch(f"/api/sites/{result['id']}", json={'name': 'Should not work'}).status_code == 404
    restored = client.post(f"/api/sites/{result['id']}/restore")
    assert restored.status_code == 200 and restored.json()['archived'] is False


def test_archive_requires_no_enabled_cameras(local):
    client, engine, original_site = local
    cam = client.post('/api/cameras', json={'site_id':original_site, 'name':'Demo source',
                                             'source_type':'test_stream','media_path':'demo-entrance'})
    assert cam.status_code == 201, cam.text
    assert client.post(f'/api/sites/{original_site}/archive').status_code == 409
    # Site-specific archive does not implicitly disable viewers or purge cameras.
    with Session(engine) as db:
        entry = db.scalar(select(Camera).where(Camera.id == cam.json()['id']))
        entry.enabled = False
        entry.cleanup_pending = False
        db.commit()
    res = client.post(f'/api/sites/{original_site}/archive')
    assert res.status_code == 200
    assert res.json()['retained_camera_records'] == 1
    attempt = client.post('/api/cameras', json={'site_id':original_site, 'name':'Another demo',
                                                'source_type':'test_stream','media_path':'demo-loading'})
    assert attempt.status_code == 404
    with Session(engine) as db:
        assert db.get(Camera, cam.json()['id']) is not None


def test_tenant_scope_and_archival_name_conflict(local):
    client, engine, site_id = local
    with Session(engine) as db:
        another = Tenant(name='Other customer')
        db.add(another); db.flush()
        different_site = Site(tenant_id=another.id, name='Outside', timezone='UTC')
        db.add(different_site); db.commit(); different_id = different_site.id
    assert client.patch(f'/api/sites/{different_id}',json={'name':'Compromised'}).status_code == 404
    assert client.post(f'/api/sites/{different_id}/archive').status_code == 404
    assert client.post(f'/api/sites/{different_id}/restore').status_code == 404
    assert all(site['id'] != different_id for site in client.get('/api/sites').json())
    # After archiving a name can be reused, but restoring the old site must fail.
    assert client.post(f'/api/sites/{site_id}/archive').status_code == 200
    new = client.post('/api/sites', json={'name':'Warehouse A'})
    assert new.status_code == 201
    assert client.post(f'/api/sites/{site_id}/restore').status_code == 409


def test_health_transitions_are_paginated_and_site_scoped(local):
    client, engine, site_id = local
    with Session(engine) as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == 'Demo Warehouse'))
        other = Tenant(name='Other tenant'); db.add(other); db.flush()
        remote_site = Site(name='Invisible',tenant_id=other.id);db.add(remote_site);db.flush()
        c = Camera(name='Valid',tenant_id=tenant.id,site_id=site_id,source_type='test_stream',media_path='demo-entrance')
        hidden=Camera(name='Hidden',tenant_id=other.id,site_id=remote_site.id,source_type='test_stream',media_path='other')
        db.add_all([c,hidden]);db.flush()
        now=datetime.now(timezone.utc)
        for i in range(4):
            db.add(CameraHealthTransition(camera_id=c.id, previous_status='online', status='offline',
                                          changed_at=now+timedelta(seconds=i)))
        db.add(CameraHealthTransition(camera_id=hidden.id, previous_status='online', status='offline',changed_at=now))
        db.commit()
        hidden_id = hidden.id
    result=client.get('/api/health/transitions?limit=2&offset=0').json()
    assert result['total']==4 and len(result['items'])==2
    assert result['items'][0]['camera_name']=='Valid'
    assert hidden_id not in str(result)
    page=client.get('/api/health/transitions?limit=2&offset=2').json()
    assert page['total']==4 and len(page['items'])==2
    assert not {item['id'] for item in page['items']} & {item['id'] for item in result['items']}
    assert client.get('/api/health/transitions?limit=500').status_code==422
    assert client.get('/api/health/transitions?offset=-1').status_code==422
    assert client.get(f'/api/health/transitions?camera_id={hidden_id}').status_code==404


def test_sites_endpoint_requires_auth():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.security import require_operator
    app.dependency_overrides.pop(require_operator,None)
    with TestClient(app) as client:
        assert client.get('/api/sites').status_code == 401
        assert client.post('/api/sites',json={'name':'Leak'}).status_code == 401
