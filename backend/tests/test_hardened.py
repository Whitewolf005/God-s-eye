import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.models import Tenant, Site, Camera
from app.main import app
from app.media_tickets import mint_ticket, validate_ticket
from app.security import require_operator
from app.camera_connect import approved_ip, approved_path
from app.streaming import StreamStatus

API_SECRET = 'a' * 64
TICKET_SECRET = 'b' * 64

@pytest.fixture
def client(monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setattr(settings, 'operator_password', 'really_long_local_password')
    monkeypatch.setattr(settings, 'token_secret', 'c' * 64)
    monkeypatch.setattr(settings, 'camera_encryption_key', Fernet.generate_key().decode())
    monkeypatch.setattr(settings, 'media_api_secret', API_SECRET)
    monkeypatch.setattr(settings, 'playback_signing_key', TICKET_SECRET)
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'health_monitor_enabled', False)
    monkeypatch.setattr(settings, 'camera_allowed_cidrs', '192.168.1.0/24')
    engine = create_engine('sqlite+pysqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        tenant = Tenant(name='Demo Warehouse')
        db.add(tenant); db.flush()
        site = Site(tenant_id=tenant.id, name='Warehouse A')
        db.add(site); db.commit()
        site_id = site.id

    def override_db():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    # Test endpoints without exercising external identity transport.
    app.dependency_overrides[require_operator] = lambda: 'test-admin'
    try:
        with TestClient(app) as c:
            yield c, site_id
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_no_default_camera_registration(client):
    c, site = client
    r = c.post('/api/cameras', json={'site_id':site,'source_type':'rtmp_push','name':'CP Plus', 'media_path':'x'})
    assert r.status_code == 422


def test_rtmp_pairing_only_when_online(client):
    c, site = client
    payload = {'site_id':site, 'source_type':'rtmp_push', 'name':'CP Plus', 'media_path':'x', 'pairing_confirmation':'PAIR x'}
    with patch('app.main.check_gateway', return_value=StreamStatus('offline','not ready')):
        assert c.post('/api/cameras', json=payload).status_code == 409
    with patch('app.main.check_gateway', return_value=StreamStatus('online','ready')):
        resp = c.post('/api/cameras', json=payload)
        assert resp.status_code == 201, resp.text
        info = resp.json()
        assert info['state'] == 'paired'
        assert 'media_path' not in info
        assert 'username' not in info
        assert 'host' not in info
        assert 'password' not in info


def test_old_unpaired_rtmp_must_repair(client):
    c, site = client
    from app.main import find_camera
    from app.db import get_db
    db_gen = app.dependency_overrides[get_db]()
    db = next(db_gen)
    tenant = db.query(Tenant).filter(Tenant.name == 'Demo Warehouse').one()
    old = Camera(tenant_id=tenant.id, site_id=site, name='Legacy', source_type='rtmp_push', state='configured', enabled=True, media_path='x')
    db.add(old); db.commit(); db.refresh(old)
    camera_id = old.id
    db.close()
    assert c.get(f'/api/cameras/{camera_id}/stream').json()['status'] == 'unconfigured'
    assert c.post(f'/api/cameras/{camera_id}/playback-ticket').status_code == 409
    assert c.post(f'/api/cameras/{camera_id}/pair',json={'confirmation':'PAIR other'}).status_code == 422
    with patch('app.main.check_gateway', return_value=StreamStatus('online','ready')):
        assert c.post(f'/api/cameras/{camera_id}/pair',json={'confirmation':'PAIR x'}).status_code == 200
        ticket = c.post(f'/api/cameras/{camera_id}/playback-ticket')
        assert ticket.status_code == 200
        assert ticket.json()['whep_url'].endswith('/x/whep')
        assert validate_ticket(TICKET_SECRET, ticket.json()['ticket'], 'x')
        assert not validate_ticket(TICKET_SECRET, ticket.json()['ticket'], 'demo-entrance')
    assert c.patch(f'/api/cameras/{camera_id}',json={'enabled':False}).status_code == 200
    assert c.post(f'/api/cameras/{camera_id}/playback-ticket').status_code == 403


def test_camera_connection_secrets_not_in_list(client):
    c, site = client
    with patch('app.main.approved_ip', return_value='192.168.1.70'),patch('app.main.approved_path', return_value='secret_path'):
        r = c.post('/api/cameras',json={'site_id':site,'name':'RTSP Cam','source_type':'rtsp','host':'192.168.1.70','stream_path':'secret_path','username':'super_private_user','password':'supersecretpassword'})
    assert r.status_code == 201
    listing = c.get('/api/cameras').text
    for secret in ('super_private_user','supersecretpassword','192.168.1.70','secret_path'):
        assert secret not in listing
    assert c.get('/api/cameras').json()[0]['has_credentials'] is True


def test_private_camera_targets_are_explicit(client):
    assert approved_ip('192.168.1.70') == '192.168.1.70'
    for target in ('192.168.2.1','127.0.0.1','169.254.1.1','10.0.0.5','8.8.8.8','localhost'):
        with pytest.raises(Exception): approved_ip(target)


def test_ticket_tamper_expiration_scope():
    ticket = mint_ticket(TICKET_SECRET,'x',ttl=30)
    assert validate_ticket(TICKET_SECRET,ticket,'x')
    assert not validate_ticket(TICKET_SECRET,ticket+'tamper','x')
    assert not validate_ticket(TICKET_SECRET,ticket,'another')
    assert not validate_ticket('wrong' * 10,ticket,'x')
    assert not validate_ticket(TICKET_SECRET,'not-a-token','x')


def test_media_auth_helper_deny_by_default(monkeypatch):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2] / 'security'))
    import media_auth
    monkeypatch.setattr(media_auth,'API_SECRET',API_SECRET)
    monkeypatch.setattr(media_auth,'PLAYBACK_SIGNING_KEY',TICKET_SECRET)
    monkeypatch.setattr(media_auth,'ALLOW_LEGACY',False)
    assert not media_auth.authorize({'action':'api','user':'','password':''})
    assert media_auth.authorize({'action':'api','user':'ge_control','password':API_SECRET})
    assert not media_auth.authorize({'action':'read','path':'x','protocol':'webrtc','user':'ge_viewer','password':'wrong'})
    assert not media_auth.authorize({'action':'publish','path':'x','protocol':'rtmp'})
    assert not media_auth.authorize({'action':'publish','path':'another','protocol':'rtmp'})
    assert not media_auth.authorize({'action':'metrics'})
    ticket = mint_ticket(TICKET_SECRET,'x')
    # Old bearer-only tickets lack camera/session authority and must fail closed.
    assert not media_auth.authorize({'action':'read','path':'x','protocol':'webrtc','user':'ge_viewer','password':ticket})
    assert not media_auth.authorize({'action':'read','path':'demo-entrance','protocol':'webrtc','user':'ge_viewer','password':ticket})
    monkeypatch.setattr(media_auth,'ALLOW_LEGACY',True)
    assert media_auth.authorize({'action':'publish','path':'x','protocol':'rtmp'})
    assert not media_auth.authorize({'action':'publish','path':'some-other-path','protocol':'rtmp'})


def test_media_gateway_config_restricted():
    import yaml
    root = Path(__file__).resolve().parents[2]
    conf = yaml.safe_load((root/'infrastructure/mediamtx/mediamtx.yml').read_text())
    compose = yaml.safe_load((root/'docker-compose.yml').read_text())
    assert conf['authMethod'] == 'http'
    assert conf['authHTTPExclude'] == []
    assert 'authInternalUsers' not in conf
    assert conf['moq'] is False
    assert not compose['services']['media_auth'].get('ports')
    ports = compose['services']['mediamtx']['ports']
    assert all(p.startswith('127.0.0.1:') for p in ports if ':1935:' not in p)


def test_no_plaintext_password_in_api_errors(client):
    c, site = client
    response = c.post('/api/cameras',json={'site_id':site,'name':'X','source_type':'rtsp','host':'1.2.3.4','stream_path':'z','password':'private_password'})
    assert 'private_password' not in response.text


def test_camera_routes_reject_missing_operator_token():
    app.dependency_overrides.clear()
    with TestClient(app) as c:
        assert c.get('/api/cameras').status_code == 401
        assert c.post('/api/cameras', json={}).status_code == 401
        assert c.post('/api/cameras/whatever/playback-ticket').status_code == 401


def test_session_token_expiration_and_login_throttle(monkeypatch):
    from cryptography.fernet import Fernet
    import app.security as security
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'operator_password', 'localunique_password_123')
    monkeypatch.setattr(settings, 'token_secret', 't' * 64)
    monkeypatch.setattr(settings, 'camera_encryption_key', Fernet.generate_key().decode())
    monkeypatch.setattr(settings, 'media_api_secret', 'a' * 64)
    monkeypatch.setattr(settings, 'playback_signing_key', 'b' * 64)
    username = settings.operator_username
    for _ in range(5):
        with pytest.raises(Exception) as exc:
            security.login(username, 'invalid', 'local-test-client')
        assert exc.value.status_code == 401
    with pytest.raises(Exception) as exc:
        security.login(username, settings.operator_password, 'local-test-client')
    assert exc.value.status_code == 429
    # Do not let this test impact other tests.
    security._failed_logins.pop('local-test-client', None)


def test_token_expiration_is_enforced(monkeypatch):
    import app.media_tickets as tickets
    current = tickets.time.time()
    monkeypatch.setattr(tickets.time, 'time', lambda: current)
    token = tickets.mint_ticket(TICKET_SECRET, 'x', ttl=1)
    monkeypatch.setattr(tickets.time, 'time', lambda: current + 2)
    assert tickets.validate_ticket(TICKET_SECRET, token, 'x') is False
