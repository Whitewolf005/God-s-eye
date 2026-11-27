"""v0.4 regression coverage: independent streams, redaction, health transitions."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import Camera, CameraHealth, CameraHealthTransition, Site, Tenant
from app.health_monitor import sample_once
from app.media_tickets import validate_ticket
from app.security import require_operator
from app.streaming import StreamStatus, permitted_rtmp_paths


@pytest.fixture
def local(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setattr(settings, 'operator_password', 'strong_password_for_local')
    monkeypatch.setattr(settings, 'token_secret', 't' * 64)
    monkeypatch.setattr(settings, 'media_api_secret', 's' * 64)
    monkeypatch.setattr(settings, 'playback_signing_key', 'p' * 64)
    monkeypatch.setattr(settings, 'camera_encryption_key', Fernet.generate_key().decode())
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'rtmp_allowed_paths', 'x,y')
    monkeypatch.setattr(settings, 'health_monitor_enabled', False)
    engine = create_engine('sqlite+pysqlite:///:memory:', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        tenant=Tenant(name='Demo Warehouse'); db.add(tenant); db.flush()
        site=Site(tenant_id=tenant.id,name='Warehouse A');db.add(site);db.commit()
        site_id=site.id
    def override_db():
        with Session(engine) as db:yield db
    app.dependency_overrides[get_db]=override_db
    app.dependency_overrides[require_operator]=lambda:'test-local-admin'
    try:
        with TestClient(app) as client:
            yield client, engine, site_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def register(client, site, name, path):
    return client.post('/api/cameras', json={'site_id':site,'name':name,'source_type':'rtmp_push',
                                              'media_path':path,'pairing_confirmation':'PAIR '+path})


def test_two_independent_rtmp_sources(local):
    c,engine,site=local
    with patch('app.main.check_gateway', return_value=StreamStatus('online','ok')):
        a=register(c,site,'Entrance','x');b=register(c,site,'Rear Gate','y')
        assert a.status_code==b.status_code==201, (a.text,b.text)
        assert a.json()['id']!=b.json()['id']
        assert a.json()['publisher_identity']=='unverified_rtmp'
        assert register(c,site,'Duplicate path','x').status_code==409
        assert register(c,site,'Wrong path','z').status_code==422
        ticket_a=c.post(f"/api/cameras/{a.json()['id']}/playback-ticket").json()
        ticket_b=c.post(f"/api/cameras/{b.json()['id']}/playback-ticket").json()
        assert ticket_a['whep_url'].endswith('/x/whep')
        assert ticket_b['whep_url'].endswith('/y/whep')
        assert validate_ticket(settings.playback_signing_key,ticket_a['ticket'],'x')
        assert not validate_ticket(settings.playback_signing_key,ticket_a['ticket'],'y')
        assert validate_ticket(settings.playback_signing_key,ticket_b['ticket'],'y')
    with patch('app.main.kick_active_viewers',return_value=True) as kick:
        assert c.patch(f"/api/cameras/{a.json()['id']}",json={'enabled':False}).status_code==200
        kick.assert_called_once_with('x')
    assert c.post(f"/api/cameras/{a.json()['id']}/playback-ticket").status_code==403
    with patch('app.main.check_gateway',return_value=StreamStatus('online','ok')):
        assert c.post(f"/api/cameras/{b.json()['id']}/playback-ticket").status_code==200
    inventory=c.get('/api/cameras').text
    assert 'media_path' not in inventory and 'whep_url' not in inventory


def test_health_transitions_do_not_fabricate_frames(local):
    c,engine,site=local
    with patch('app.main.check_gateway',return_value=StreamStatus('online','ok')):
        r=register(c,site,'Gate Camera','x')
    assert r.status_code==201
    camera_id=r.json()['id']
    with Session(engine) as db:
        when=datetime.now(timezone.utc)-timedelta(seconds=15)
        sample_once(db,snapshot={'x':{'ready':True,'tracks':['H264','MPEG-4 Audio'],'readers':[{}]}},now=when)
        health=db.get(CameraHealth,camera_id)
        assert health.status=='online' and health.codecs=='H264, MPEG-4 Audio'
        assert health.readers==1
        sample_once(db,snapshot={'x':{'ready':True,'tracks':['H264'],'readers':[]}},now=when+timedelta(seconds=5))
        assert len(db.scalars(select(CameraHealthTransition)).all())==1
        sample_once(db,snapshot={'x':{'ready':False}},now=when+timedelta(seconds=6))
        sample_once(db,snapshot={},now=when+timedelta(seconds=7))
        transitions=db.scalars(select(CameraHealthTransition).order_by(CameraHealthTransition.changed_at)).all()
        assert [t.status for t in transitions]==['online','offline']
        assert db.get(CameraHealth,camera_id).codecs is None
    coverage=c.get('/api/coverage').json()
    assert coverage['sample_method']=='mediamtx_gateway_ready_not_decoded_frames'
    assert coverage['cameras'][0]['status']=='offline'
    assert coverage['cameras'][0]['codecs'] is None
    assert len(coverage['transitions'])==2
    assert 'ip' not in str(coverage).lower()


def test_health_stale_and_unpaired(local):
    c,engine,site=local
    with Session(engine) as db:
        tenant=db.scalar(select(Tenant).where(Tenant.name=='Demo Warehouse'))
        db.add(Camera(tenant_id=tenant.id,site_id=site,name='Legacy',source_type='rtmp_push',media_path='x',state='configured'))
        db.commit()
        sample_once(db,snapshot={'x':{'ready':True}})
        legacy=db.scalar(select(Camera).where(Camera.name=='Legacy'))
        assert db.get(CameraHealth,legacy.id).status=='unpaired'
        sample_once(db,snapshot=None,now=datetime.now(timezone.utc)-timedelta(minutes=5))
    result=c.get('/api/coverage').json()
    assert result['online']==0
    assert result['cameras'][0]['status']=='stale'


def test_invalid_allowlist_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, 'rtmp_allowed_paths', 'x,../evil')
    assert permitted_rtmp_paths()==set()


def test_media_auth_allows_only_two_allowlisted_legacy_paths(monkeypatch):
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'security'))
    import media_auth
    monkeypatch.setattr(media_auth, 'ALLOW_LEGACY', True)
    monkeypatch.setenv('RTMP_ALLOWED_PATHS', 'x,y')
    for path in ('x','y'):
        assert media_auth.authorize({'action':'publish','protocol':'rtmp','path':path})
    for path in ('z','anything','demo-entrance','../../x',''):
        assert not media_auth.authorize({'action':'publish','protocol':'rtmp','path':path})
    monkeypatch.setenv('RTMP_ALLOWED_PATHS','x,../../etc')
    assert not media_auth.authorize({'action':'publish','protocol':'rtmp','path':'x'})


def test_coverage_requires_auth_without_dependency_override():
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        assert c.get('/api/coverage').status_code==401
