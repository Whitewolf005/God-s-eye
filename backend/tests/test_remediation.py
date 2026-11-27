"""v0.4.1 adversarial regression: real login/session checks and sidecar policy.

No real camera, Docker daemon or network-connected RTSP endpoints are used.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import time
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db import Base, get_db
from app.models import Camera, Site, Tenant, OperatorSession
from app.main import app
from app.streaming import StreamStatus
from app.auth_state import publish_policy
from app.media_tickets import mint_ticket

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'security'))
import media_auth
from policy import load_policy


@pytest.fixture
def running(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, 'operator_username', 'operator')
    monkeypatch.setattr(settings, 'operator_password', 'strong_local_operator_pw')
    monkeypatch.setattr(settings, 'token_secret', 'u' * 64)
    monkeypatch.setattr(settings, 'media_api_secret', 'v' * 64)
    monkeypatch.setattr(settings, 'playback_signing_key', 'w' * 64)
    monkeypatch.setattr(settings, 'camera_encryption_key', Fernet.generate_key().decode())
    monkeypatch.setattr(settings, 'app_env', 'development')
    monkeypatch.setattr(settings, 'rtmp_allowed_paths', 'x,y')
    monkeypatch.setattr(settings, 'health_monitor_enabled', False)
    monkeypatch.setattr(settings, 'auth_state_path', str(tmp_path / 'private' / 'auth-state.json'))
    monkeypatch.setattr(media_auth, 'API_SECRET', 'v' * 64)
    monkeypatch.setattr(media_auth, 'PLAYBACK_SIGNING_KEY', 'w' * 64)
    monkeypatch.setattr(media_auth, 'ALLOW_LEGACY', False)
    monkeypatch.setattr(media_auth, '_consumed', {})
    monkeypatch.setattr(media_auth, 'load_policy', lambda secret: load_policy(secret, str(tmp_path / 'private' / 'auth-state.json')))
    engine = create_engine('sqlite+pysqlite:///:memory:', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    maker = sessionmaker(bind=engine, expire_on_commit=False)
    with maker() as db:
        tenant = Tenant(name='Demo Warehouse'); db.add(tenant); db.flush()
        site = Site(tenant_id=tenant.id, name='Warehouse A'); db.add(site); db.commit()
        site_id = site.id
    def override_db():
        with maker() as db: yield db
    app.dependency_overrides[get_db] = override_db
    import app.main as main
    monkeypatch.setattr(main, 'SessionLocal', maker)
    async def paused_worker():
        await asyncio.Event().wait()
    monkeypatch.setattr(main, '_auth_state_worker', paused_worker)
    monkeypatch.setattr(main, '_reconcile_worker', paused_worker)
    with TestClient(app) as client:
        response = client.post('/api/auth/login', json={'username':'operator','password':'strong_local_operator_pw'})
        assert response.status_code == 200, response.text
        token = response.json()['access_token']
        client.headers.update({'Authorization': f'Bearer {token}'})
        yield client, engine, site_id, token
    app.dependency_overrides.clear()
    engine.dispose()


def camera(client, site_id, name, path):
    with patch('app.main.check_gateway', return_value=StreamStatus('online','ready')):
        response=client.post('/api/cameras', json={'site_id':site_id,'name':name,'source_type':'rtmp_push',
                'media_path':path,'pairing_confirmation':f'PAIR {path}'})
    assert response.status_code == 201, response.text
    return response.json()['id']


def ticket_for(client, cid):
    with patch('app.main.check_gateway', return_value=StreamStatus('online','ready')):
        response=client.post(f'/api/cameras/{cid}/playback-ticket')
    assert response.status_code == 200, response.text
    return response.json()['ticket']


def read(ticket, path):
    return media_auth.authorize({'action':'read','protocol':'webrtc','user':'ge_viewer','path':path,'password':ticket})


def test_ticket_revocation_immediately_on_disable_and_replay_blocked(running):
    client,engine,site_id,_ = running
    cid = camera(client,site_id,'Entrance Camera','x')
    once = ticket_for(client,cid)
    assert read(once,'x')
    assert not read(once,'x'), 'Replay of an already used ticket should fail'
    prior = ticket_for(client,cid)
    with patch('app.main.kick_active_viewers',return_value=True):
        assert client.patch(f'/api/cameras/{cid}',json={'enabled':False}).status_code == 200
    assert not read(prior,'x'), 'Previously issued ticket must be revoked before expiry'
    assert client.post(f'/api/cameras/{cid}/playback-ticket').status_code == 403


def test_two_camera_independence_disable_a_does_not_revoke_b(running):
    client,engine,site_id,_ = running
    a = camera(client,site_id,'Entrance Camera','x')
    b = camera(client,site_id,'Loading Camera','y')
    first = ticket_for(client,a)
    second = ticket_for(client,b)
    assert not read(first,'y')
    with patch('app.main.kick_active_viewers',return_value=True):
        assert client.patch(f'/api/cameras/{a}',json={'enabled':False}).status_code == 200
    assert not read(first,'x')
    assert read(second,'y')


def test_logout_revokes_api_access_and_media_ticket(running):
    client,engine,site_id,token = running
    cid = camera(client,site_id,'Entrance Camera','x')
    saved = ticket_for(client,cid)
    with patch('app.main.kick_all_viewers',return_value=True):
        response=client.post('/api/auth/logout')
    assert response.status_code==200, response.text
    assert response.json()['operator_session_revoked'] is True
    assert response.json()['gateway_session_cleanup'] == 'complete'
    assert client.get('/api/cameras').status_code==401
    assert not read(saved,'x')


def test_invalid_and_stale_policy_fail_closed(running):
    client,engine,site_id,_=running
    cid=camera(client,site_id,'Entrance Camera','x')
    token=ticket_for(client,cid)
    policy_path=Path(settings.auth_state_path)
    assert load_policy(settings.media_api_secret,str(policy_path)) is not None
    raw=policy_path.read_text()
    policy_path.write_text(raw.replace('"version":1','"version":9'))
    assert not read(token,'x')
    policy_path.write_text(raw)
    assert load_policy(settings.media_api_secret,str(policy_path),now=time.time()+30) is None
    policy_path.unlink()
    assert not read(token,'x')


def test_duplicate_physical_path_rejected_at_database_layer(running):
    client,engine,site_id,_=running
    first=camera(client,site_id,'Entrance Camera','x')
    with Session(engine) as db:
        t=db.scalar(select(Tenant).where(Tenant.name=='Demo Warehouse'))
        duplicate=Camera(tenant_id=t.id,site_id=site_id,name='Duplicate Camera',
                         source_type='rtmp_push',media_path='x',state='paired')
        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    assert client.get('/api/cameras').json()[0]['id']==first


def test_coverage_disable_is_immediate_not_stale_online(running):
    client,engine,site_id,_=running
    cid=camera(client,site_id,'Entrance Camera','x')
    from app.health_monitor import sample_once
    with Session(engine) as db:
        sample_once(db,snapshot={'x':{'ready':True,'tracks':['H264']}})
    assert client.get('/api/coverage').json()['online']==1
    with patch('app.main.kick_active_viewers',return_value=False):
        response=client.patch(f'/api/cameras/{cid}',json={'enabled':False})
    assert response.status_code==200
    assert response.json()['gateway_cleanup_pending'] is True
    data=client.get('/api/coverage').json()
    assert data['online']==0
    assert data['cameras'][0]['status']=='disabled'


def test_cleanup_retried_and_reconcile_implemented(running):
    client,engine,site_id,_=running
    cid=camera(client,site_id,'Entrance Camera','x')
    with patch('app.main.kick_active_viewers',return_value=False):
        client.patch(f'/api/cameras/{cid}',json={'enabled':False})
    import app.main as main
    with patch('app.main.kick_active_viewers',return_value=True) as kicked:
        main._reconcile_once()
        kicked.assert_called_once_with('x')
    with Session(engine) as db:
        assert db.get(Camera,cid).cleanup_pending is False


def test_logout_deferred_media_cleanup_retried_after_gateway_recovers(running):
    client, engine, site_id, token = running
    camera(client, site_id, 'Entrance Camera', 'x')
    with patch('app.main.kick_all_viewers', return_value=False):
        result = client.post('/api/auth/logout')
    assert result.status_code == 200
    assert result.json()['gateway_session_cleanup'] == 'pending'
    assert client.get('/api/cameras').status_code == 401
    with Session(engine) as db:
        sessions = db.scalars(select(OperatorSession)).all()
        assert len(sessions) == 1 and sessions[0].revoked is True
        assert sessions[0].media_cleanup_pending is True
    import app.main as main
    with patch('app.main.kick_all_viewers', return_value=True) as kicked:
        main._reconcile_once()
        kicked.assert_called_once()
    with Session(engine) as db:
        assert db.scalars(select(OperatorSession)).one().media_cleanup_pending is False


def test_camera_credentials_never_in_public_inventory(running):
    client,engine,site_id,_=running
    cid=camera(client,site_id,'Entrance Camera','x')
    payload=client.get('/api/cameras').text
    assert 'media_path' not in payload and 'encrypted_password' not in payload
    assert 'session_id' not in payload and 'secret' not in payload


def test_old_unbound_tickets_fail_even_when_validly_signed(running):
    client,engine,site_id,_=running
    cid=camera(client,site_id,'Entrance Camera','x')
    token=mint_ticket(settings.playback_signing_key,'x')
    assert not read(token,'x')


def test_rtsp_restart_restore_calls_configurable_connector(running):
    import app.camera_connect as connector
    from app.models import Camera
    cam=Camera(id='a'*36,tenant_id='b'*36,site_id='c'*36,source_type='rtsp',state='active',
               enabled=True,last_test_status='online',host='10.0.0.10',stream_path='live')
    response=type('Response',(),{'status_code':404})()
    with patch('app.camera_connect.httpx.Client') as cls, patch('app.camera_connect.reconcile', return_value='camera-'+cam.id) as reconcile:
        cls.return_value.__enter__.return_value.get.return_value=response
        assert connector.ensure_source(cam)=='camera-'+cam.id
        reconcile.assert_called_once_with(cam)


def test_media_auth_actual_http_handler_without_secrets_in_responses(running):
    import json
    import threading
    import httpx
    from http.server import ThreadingHTTPServer
    client, engine, site_id, _ = running
    cid = camera(client, site_id, 'Entrance Camera', 'x')
    ticket = ticket_for(client, cid)
    server = ThreadingHTTPServer(('127.0.0.1', 0), media_auth.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f'http://127.0.0.1:{server.server_port}/auth'
        base = {'action':'read','protocol':'webrtc','user':'ge_viewer','path':'x'}
        with httpx.Client(timeout=2, trust_env=False) as remote:
            assert remote.post(url, json={**base, 'password':''}).status_code == 401
            accepted = remote.post(url, json={**base,'password':ticket,'id':'whep-1'})
            assert accepted.status_code == 200
            assert accepted.content == b''
            # Recheck of the same peer is allowed, but replay on a new peer is denied.
            assert remote.post(url,json={**base,'password':ticket,'id':'whep-1'}).status_code == 200
            assert remote.post(url,json={**base,'password':ticket,'id':'whep-2'}).status_code == 401
            assert remote.post(url,json={**base,'password':ticket,'path':'y','id':'whep-1'}).status_code == 401
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_ticket_created_before_repairing_does_not_survive_access_generation(running):
    client, engine, site_id, _ = running
    cid = camera(client, site_id, 'Entrance Camera', 'x')
    old_ticket = ticket_for(client, cid)
    with patch('app.main.check_gateway',return_value=StreamStatus('online','ready')):
        response=client.post(f'/api/cameras/{cid}/pair', json={'confirmation':'PAIR x'})
    assert response.status_code == 200
    assert not read(old_ticket,'x')
    assert read(ticket_for(client,cid),'x')


def test_api_rejects_rtmp_patch_of_upstream_credentials(running):
    client, engine, site_id, _ = running
    cid=camera(client, site_id, 'Entrance Camera', 'x')
    resp=client.patch(f'/api/cameras/{cid}',json={'host':'10.0.0.10','password':'secret'})
    assert resp.status_code==422
    assert 'secret' not in resp.text


def test_disabled_camera_is_absent_from_authorization_manifest(running):
    client, engine, site_id, _ = running
    cid=camera(client, site_id, 'Entrance Camera', 'x')
    with patch('app.main.kick_active_viewers',return_value=True):
        client.patch(f'/api/cameras/{cid}',json={'enabled':False})
    data=load_policy(settings.media_api_secret,settings.auth_state_path)
    assert 'x' not in data['cameras']


def test_remove_source_reports_gateway_failure_and_missing_path_ok(running):
    import app.camera_connect as connector
    cam=Camera(id='d'*36,tenant_id='b'*36,site_id='c'*36,
               source_type='rtsp',state='active',host='10.0.0.10',stream_path='live')
    with patch('app.camera_connect.httpx.Client') as cls:
        response=cls.return_value.__enter__.return_value.delete.return_value
        response.status_code=502
        from httpx import HTTPStatusError, Request, Response
        response.raise_for_status.side_effect=HTTPStatusError('gateway error', request=Request('DELETE','http://example.com'),response=Response(502))
        assert connector.remove_source(cam) is False
        response.status_code=404
        assert connector.remove_source(cam) is True
