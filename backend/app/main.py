"""God's Eye v0.5 alpha local-only, deny-by-default camera operations.

Single development operator and demo tenant are intentional limits; this is not
multi-tenant production RBAC, production SSO or an internet-facing service.
"""
from datetime import datetime, timezone
import asyncio
import time
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from contextlib import asynccontextmanager
import logging
from random import choice, uniform
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db, SessionLocal
from .models import Camera, CameraHealth, CameraHealthTransition, DetectionEvent, EventStatus, OperatorSession, Site, Tenant
from .security import login, require_operator, encrypt_secret, configured, start_operator_session
from .streaming import DEMO_PATHS, permitted_rtmp_paths, check_gateway, whep_url, kick_active_viewers, kick_all_viewers
from .media_tickets import mint_ticket
from .camera_connect import approved_ip, approved_path, probe, reconcile, remove_source, ensure_source
from .health_monitor import sample_once
from .auth_state import publish_policy, policy_lock

log = logging.getLogger(__name__)

def _sample_and_commit():
    with SessionLocal() as db:
        sample_once(db)


async def _health_worker():
    while True:
        try:
            await asyncio.to_thread(_sample_and_commit)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Avoid exception reprs that may include configured camera URLs.
            log.warning('Camera health sampler unavailable; confirm database/gateway configuration')
        await asyncio.sleep(max(5, min(60, settings.health_poll_seconds)))


def _publish_from_primary_db():
    with policy_lock, SessionLocal() as db:
        publish_policy(db)


async def _auth_state_worker():
    # Keep a signed snapshot fresh so media playback fails closed when the API dies.
    while True:
        try:
            await asyncio.to_thread(_publish_from_primary_db)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning('Media authorization snapshot unavailable (viewing is deny-by-default)')
        await asyncio.sleep(4)


def _reconcile_once():
    with SessionLocal() as db:
        cams = db.scalars(select(Camera).where(
            (Camera.source_type == 'rtsp') | Camera.cleanup_pending.is_(True))).all()
        for cam in cams:
            if cam.cleanup_pending or not cam.enabled:
                if cam.cleanup_pending:
                    path = f'camera-{cam.id}' if cam.source_type == 'rtsp' else cam.media_path
                    kicked = kick_active_viewers(path) if path else True
                    removed = remove_source(cam)
                    if kicked and removed:
                        cam.cleanup_pending = False
                        db.commit()
                continue
            if cam.state == 'active' and cam.last_test_status == 'online':
                try:
                    ensure_source(cam)
                except HTTPException:
                    log.warning('RTSP restart recovery pending for an authorised source')
        # Logout is committed before gateway cleanup. If MediaMTX was unreachable,
        # retry terminating existing readers after the gateway becomes available.
        pending = db.scalars(select(OperatorSession).where(
            OperatorSession.revoked.is_(True),
            OperatorSession.media_cleanup_pending.is_(True))).all()
        if pending and kick_all_viewers():
            for session in pending:
                session.media_cleanup_pending = False
            db.commit()


async def _reconcile_worker():
    while True:
        try:
            await asyncio.to_thread(_reconcile_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning('Gateway reconciliation unavailable; retry scheduled')
        await asyncio.sleep(15)


def sync_policy(db: Session):
    try:
        with policy_lock:
            publish_policy(db)
    except (OSError, ValueError, RuntimeError):
        raise HTTPException(503, 'Media authorization state could not be updated; playback remains denied')


def secure_commit(db: Session):
    """Prevent the heartbeat from writing old policy over in-flight revocations."""
    with policy_lock:
        try:
            db.flush()
            publish_policy(db)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'Camera or session conflicts with an existing record')
        except (OSError, ValueError, RuntimeError):
            db.rollback()
            raise HTTPException(503, 'Media authorization state could not be updated; playback remains denied')


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = [asyncio.create_task(_auth_state_worker()), asyncio.create_task(_reconcile_worker())]
    if settings.health_monitor_enabled:
        tasks.append(asyncio.create_task(_health_worker()))
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="God's Eye | Local Control Room", version='0.5.0-alpha.1.1', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[settings.cors_origin, 'http://127.0.0.1:5173'],
                   allow_credentials=False, allow_methods=['GET', 'POST', 'PATCH', 'DELETE'],
                   allow_headers=['Content-Type', 'Authorization'])

@app.middleware('http')
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


DEMO_TENANT_NAME = 'Demo Warehouse'


def require_dev():
    if settings.app_env != 'development':
        raise HTTPException(404, 'Not found')


def demo_tenant(db: Session) -> Tenant:
    tenant = db.scalar(select(Tenant).where(Tenant.name == DEMO_TENANT_NAME))
    if tenant is None:
        raise HTTPException(503, 'Demo database not seeded')
    return tenant


def find_site(db: Session, site_id: str, *, include_archived: bool = False) -> Site:
    tenant = demo_tenant(db)
    site = db.scalar(select(Site).where(Site.id == site_id, Site.tenant_id == tenant.id))
    if site is None or (site.archived_at is not None and not include_archived):
        raise HTTPException(404, 'Site not found')
    return site


def site_json(site: Site, camera_count: int = 0) -> dict:
    return {'id': site.id, 'name': site.name, 'location_label': site.location_label,
            'timezone': site.timezone, 'description': site.description,
            'archived': site.archived_at is not None, 'camera_count': camera_count}


class SiteCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=2, max_length=120)
    timezone: str = Field(default='UTC', min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    location_label: str | None = Field(default=None, max_length=120)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError('Site name must have at least two characters')
        return value

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError('Use a recognised IANA timezone') from None
        return value


class SiteEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, min_length=2, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=500)
    location_label: str | None = Field(default=None, max_length=120)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value: str | None) -> str | None:
        return SiteCreate.valid_name(value) if value is not None else None

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls, value: str | None) -> str | None:
        return SiteCreate.valid_timezone(value) if value is not None else None


def ensure_unique_site_name(db: Session, tenant_id: str, name: str, excluding: str | None = None):
    # Existing v0.4 databases may have un-normalized names; refuse ambiguous writes.
    candidates = db.scalars(select(Site).where(Site.tenant_id == tenant_id)).all()
    if any(s.id != excluding and s.archived_at is None and s.name.strip().casefold() == name.casefold() for s in candidates):
        raise HTTPException(409, 'A site with that name already exists')


def find_camera(db: Session, camera_id: str, *, include_archived: bool = False) -> Camera:
    tenant = demo_tenant(db)
    camera = db.scalar(select(Camera).where(Camera.id == camera_id, Camera.tenant_id == tenant.id))
    if camera is None:
        raise HTTPException(404, 'Camera not found')
    # Archived sites cannot regain live camera access through an unrelated API.
    # Historical reads may explicitly opt in, but media/control mutations may not.
    if not include_archived:
        site = db.get(Site, camera.site_id)
        if site is None or site.archived_at is not None:
            raise HTTPException(404, 'Camera not found')
    return camera


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: SecretStr


@app.post('/api/auth/login')
def operator_login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    require_dev()
    token = login(payload.username, payload.password.get_secret_value(), request.client.host if request.client else 'local')
    start_operator_session(db, token)
    sync_policy(db)
    return {'access_token': token, 'token_type': 'bearer', 'expires_in': 3600}


@app.post('/api/auth/logout')
def operator_logout(session_id: str = Depends(require_operator), db: Session = Depends(get_db)):
    require_dev()
    record = db.get(OperatorSession, session_id)
    if not record:
        raise HTTPException(401, 'Invalid session')
    record.revoked = True
    record.media_cleanup_pending = True
    # Publish revocation before DB commit to fail closed on transaction errors.
    secure_commit(db)
    # Deny new sessions already published; report active-session cleanup honestly.
    # Persist a retry marker if MediaMTX was unreachable during logout.
    # This is a single-operator development deployment (not a multi-user service).
    closed = kick_all_viewers()
    if closed:
        record.media_cleanup_pending = False
        db.commit()
    return {'operator_session_revoked': True,
            'gateway_session_cleanup': 'complete' if closed else 'pending'}


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    camera_id: str
    event_type: str
    confidence: float
    status: EventStatus
    model_identifier: str | None
    note: str | None
    created_at: datetime


class CameraOut(BaseModel):
    # Deliberately NO host, port, stream_path, username, encrypted password,
    # media_path, upstream URL or stream secrets in ordinary API responses.
    id: str
    name: str
    site_id: str
    source_type: str
    state: str
    enabled: bool
    last_test_status: str | None = None
    last_test_at: datetime | None = None
    has_credentials: bool = False
    publisher_identity: str = 'not_verified'  # RTMP pairing is NOT publisher authentication
    gateway_cleanup_pending: bool = False


def public_camera(cam: Camera) -> CameraOut:
    return CameraOut(id=cam.id, name=cam.name, site_id=cam.site_id,
                     source_type=cam.source_type, state=cam.state, enabled=cam.enabled,
                     last_test_status=cam.last_test_status, last_test_at=cam.last_test_at,
                     has_credentials=bool(cam.encrypted_password), gateway_cleanup_pending=cam.cleanup_pending,
                     publisher_identity='unverified_rtmp' if cam.source_type == 'rtmp_push' else 'not_verified')


class ReviewIn(BaseModel):
    status: EventStatus
    note: str | None = Field(default=None, max_length=1000)


class CameraCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    site_id: str
    name: str = Field(min_length=2, max_length=120)
    source_type: str
    media_path: str | None = None
    # Explicit administrative pairing: prevents one-click association with a live stream.
    pairing_confirmation: str | None = None
    host: str | None = None
    port: int = Field(default=554, ge=1, le=65535)
    stream_path: str | None = None
    username: str | None = Field(default=None, max_length=120)
    password: SecretStr | None = None

    @field_validator('name')
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError('Camera name must contain at least two non-space characters')
        return value.strip()


class CameraEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, min_length=2, max_length=120)
    enabled: bool | None = None
    host: str | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    stream_path: str | None = None
    username: str | None = Field(default=None, max_length=120)
    password: SecretStr | None = None

    @field_validator('name')
    @classmethod
    def name_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is not None and len(value.strip()) < 2:
            raise ValueError('Camera name must contain at least two non-space characters')
        return value.strip() if value is not None else None


@app.get('/api/health')
def health():
    return {'status': 'ok', 'mode': 'local-development'}


@app.get('/api/overview', dependencies=[Depends(require_operator)])
def overview(db: Session = Depends(get_db)):
    tenant = demo_tenant(db)
    cameras = db.scalar(select(func.count()).select_from(Camera).join(Site, Site.id == Camera.site_id)
                        .where(Camera.tenant_id == tenant.id, Site.archived_at.is_(None)))
    events = db.scalar(select(func.count()).select_from(DetectionEvent).where(DetectionEvent.tenant_id == tenant.id))
    pending = db.scalar(select(func.count()).select_from(DetectionEvent).where(DetectionEvent.tenant_id == tenant.id, DetectionEvent.status == EventStatus.pending))
    return {'tenant_name': tenant.name, 'cameras': cameras, 'events': events,
            'pending_reviews': pending, 'data_mode': 'LIVE STREAMS + SIMULATED EVENTS'}


@app.get('/api/sites', dependencies=[Depends(require_operator)])
def sites(include_archived: bool = False, db: Session = Depends(get_db)):
    tenant = demo_tenant(db)
    criteria = [Site.tenant_id == tenant.id]
    if not include_archived:
        criteria.append(Site.archived_at.is_(None))
    rows = db.scalars(select(Site).where(*criteria).order_by(Site.name, Site.id)).all()
    counts = dict(db.execute(select(Camera.site_id, func.count()).where(Camera.tenant_id == tenant.id).group_by(Camera.site_id)).all())
    return [site_json(site, counts.get(site.id, 0)) for site in rows]


@app.post('/api/sites', status_code=201, dependencies=[Depends(require_operator)])
def create_site(payload: SiteCreate, db: Session = Depends(get_db)):
    require_dev()
    tenant = demo_tenant(db)
    ensure_unique_site_name(db, tenant.id, payload.name)
    site = Site(tenant_id=tenant.id, name=payload.name, timezone=payload.timezone,
                description=payload.description, location_label=payload.location_label)
    db.add(site)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Site name conflicts with an existing active site')
    db.refresh(site)
    return site_json(site)


@app.patch('/api/sites/{site_id}', dependencies=[Depends(require_operator)])
def edit_site(site_id: str, payload: SiteEdit, db: Session = Depends(get_db)):
    require_dev()
    site = find_site(db, site_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(422, 'No site fields provided')
    if 'name' in updates and updates['name'] is not None:
        ensure_unique_site_name(db, site.tenant_id, updates['name'], excluding=site.id)
    for name, value in updates.items():
        if name in ('name', 'timezone') and value is None:
            raise HTTPException(422, f'{name} cannot be null')
        setattr(site, name, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Site name conflicts with an existing active site')
    return site_json(site, db.scalar(select(func.count()).select_from(Camera).where(Camera.site_id == site.id)) or 0)


@app.post('/api/sites/{site_id}/archive', dependencies=[Depends(require_operator)])
def archive_site(site_id: str, db: Session = Depends(get_db)):
    require_dev()
    site = find_site(db, site_id)
    linked = db.scalars(select(Camera).where(Camera.site_id == site.id, Camera.tenant_id == site.tenant_id)).all()
    if any(cam.enabled or cam.cleanup_pending for cam in linked):
        raise HTTPException(409, 'Disable cameras and complete gateway cleanup before archiving this site')
    site.archived_at = datetime.now(timezone.utc)
    db.commit()
    return {'archived': True, 'id': site.id, 'retained_camera_records': len(linked)}


@app.post('/api/sites/{site_id}/restore', dependencies=[Depends(require_operator)])
def restore_site(site_id: str, db: Session = Depends(get_db)):
    require_dev()
    site = find_site(db, site_id, include_archived=True)
    if site.archived_at is None:
        return site_json(site)
    ensure_unique_site_name(db, site.tenant_id, site.name, excluding=site.id)
    site.archived_at = None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Site name conflicts with an existing active site')
    return site_json(site, db.scalar(select(func.count()).select_from(Camera).where(Camera.site_id == site.id)) or 0)


@app.get('/api/cameras', response_model=list[CameraOut], dependencies=[Depends(require_operator)])
def cameras(db: Session = Depends(get_db)):
    tenant = demo_tenant(db)
    return [public_camera(cam) for cam in db.scalars(select(Camera).join(Site, Site.id == Camera.site_id)
            .where(Camera.tenant_id == tenant.id, Site.archived_at.is_(None)).order_by(Camera.name)).all()]


@app.get('/api/coverage', dependencies=[Depends(require_operator)])
def coverage(db: Session = Depends(get_db)):
    """Sampled gateway availability, NOT verified decoded-frame health or SLA uptime."""
    tenant = demo_tenant(db)
    cameras = db.scalars(select(Camera).join(Site, Site.id == Camera.site_id)
                         .where(Camera.tenant_id == tenant.id, Site.archived_at.is_(None))).all()
    ids = [cam.id for cam in cameras]
    observations = {h.camera_id: h for h in db.scalars(
        select(CameraHealth).where(CameraHealth.camera_id.in_(ids))).all()} if ids else {}
    now = datetime.now(timezone.utc)
    freshness_limit = max(25, settings.health_poll_seconds * 3)
    result = []
    for cam in cameras:
        item = observations.get(cam.id)
        age = None
        if item:
            stamp = item.last_checked_at
            age = max(0, int((now - (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc))).total_seconds()))
        status = ('disabled' if not cam.enabled else 'unobserved' if item is None else
                  'stale' if age is None or age > freshness_limit else item.status)
        if cam.cleanup_pending and cam.enabled:
            status = 'cleanup_pending'
        result.append({'camera_id':cam.id, 'status':status, 'last_checked_at':item.last_checked_at if item else None,
                       'last_online_at':item.last_online_at if item else None,
                       'status_since':item.changed_at if item else None,
                       'codecs':item.codecs if status == 'online' else None,
                       'readers':item.readers if status == 'online' else 0,
                       'enabled':cam.enabled,
                       'sample_age_seconds':age})
    events = db.scalars(select(CameraHealthTransition).where(CameraHealthTransition.camera_id.in_(ids))
                        .order_by(CameraHealthTransition.changed_at.desc()).limit(60)).all() if ids else []
    return {'sample_method':'mediamtx_gateway_ready_not_decoded_frames',
            'sample_interval_seconds':max(5, min(60, settings.health_poll_seconds)),
            'online':sum(1 for h in result if h['status']=='online'),
            'total_enabled':sum(1 for c in cameras if c.enabled),
            'cameras':result,
            'transitions':[{'camera_id':e.camera_id, 'previous_status':e.previous_status,
                            'status':e.status, 'changed_at':e.changed_at} for e in events]}


@app.get('/api/health/transitions', dependencies=[Depends(require_operator)])
def health_transitions(site_id: str | None = None, camera_id: str | None = None,
                       limit: int = 20, offset: int = 0, db: Session = Depends(get_db)):
    tenant = demo_tenant(db)
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(422, 'limit must be 1–100 and offset must not be negative')
    if site_id:
        find_site(db, site_id, include_archived=True)
    if camera_id:
        find_camera(db, camera_id, include_archived=True)
    constraints = [Camera.tenant_id == tenant.id, CameraHealthTransition.camera_id == Camera.id]
    if site_id:
        constraints.append(Camera.site_id == site_id)
    if camera_id:
        constraints.append(Camera.id == camera_id)
    count = db.scalar(select(func.count()).select_from(CameraHealthTransition, Camera).where(*constraints)) or 0
    rows = db.execute(select(CameraHealthTransition, Camera.name).join(Camera, Camera.id == CameraHealthTransition.camera_id)
                      .where(*constraints).order_by(CameraHealthTransition.changed_at.desc(), CameraHealthTransition.id.desc())
                      .limit(limit).offset(offset)).all()
    return {'total': count, 'limit': limit, 'offset': offset,
            'sample_method': 'mediamtx_gateway_ready_not_decoded_frames',
            'items': [{'id': h.id, 'camera_id': h.camera_id, 'camera_name': name,
                       'previous_status': h.previous_status, 'status': h.status,
                       'changed_at': h.changed_at} for h, name in rows]}


@app.get('/api/events', response_model=list[EventOut], dependencies=[Depends(require_operator)])
def events(db: Session = Depends(get_db)):
    tenant = demo_tenant(db)
    return db.scalars(select(DetectionEvent).where(DetectionEvent.tenant_id == tenant.id).order_by(DetectionEvent.created_at.desc()).limit(100)).all()


@app.post('/api/dev/simulate', response_model=EventOut, status_code=201, dependencies=[Depends(require_operator)])
def simulate(db: Session = Depends(get_db)):
    require_dev()
    tenant = demo_tenant(db)
    cams = db.scalars(select(Camera).where(Camera.tenant_id == tenant.id)).all()
    if not cams:
        raise HTTPException(409, 'No demo cameras')
    event = DetectionEvent(tenant_id=tenant.id, camera_id=choice(cams).id,
        event_type=choice(['person_detected','restricted_zone_entry']),
        confidence=round(uniform(.70,.98),3), model_identifier='simulator-v1',
        note='Generated by simulator, not camera or AI')
    db.add(event); db.commit(); db.refresh(event)
    return event


@app.patch('/api/events/{event_id}/review', response_model=EventOut, dependencies=[Depends(require_operator)])
def review(event_id: str, payload: ReviewIn, db: Session = Depends(get_db)):
    require_dev()
    tenant = demo_tenant(db)
    if payload.status == EventStatus.pending:
        raise HTTPException(400, 'Choose a review outcome')
    event = db.scalar(select(DetectionEvent).where(DetectionEvent.id == event_id, DetectionEvent.tenant_id == tenant.id))
    if event is None:
        raise HTTPException(404, 'Event not found')
    event.status = payload.status; event.note = payload.note
    db.commit(); db.refresh(event)
    return event


@app.post('/api/cameras', response_model=CameraOut, status_code=201, dependencies=[Depends(require_operator)])
def create_camera(payload: CameraCreate, db: Session = Depends(get_db)):
    require_dev(); configured()
    if payload.source_type not in ('test_stream','rtmp_push','rtsp'):
        raise HTTPException(422, 'Unsupported source type')
    if payload.source_type == 'test_stream':
        if payload.media_path not in DEMO_PATHS:
            raise HTTPException(422, 'Unknown test stream')
    elif payload.source_type == 'rtmp_push':
        if payload.media_path not in permitted_rtmp_paths() or payload.pairing_confirmation != f'PAIR {payload.media_path}':
            raise HTTPException(422, 'Explicit pairing confirmation required for the selected RTMP path')
        # The binding remains administrative, NOT cryptographic camera authentication.
        state = check_gateway(payload.media_path)
        if state.status != 'online':
            raise HTTPException(409, 'No active stream at the requested RTMP path')
    else:
        if not payload.host or not payload.stream_path:
            raise HTTPException(422, 'Camera IP and RTSP path required')
        approved_ip(payload.host); approved_path(payload.stream_path)

    tenant = demo_tenant(db)
    site = db.scalar(select(Site).where(Site.id == payload.site_id, Site.tenant_id == tenant.id))
    if site is None or site.archived_at is not None:
        raise HTTPException(404, 'Site not found')
    if db.scalar(select(Camera.id).where(Camera.site_id == site.id, Camera.name == payload.name)):
        raise HTTPException(409, 'Camera name already exists in this site')
    if payload.source_type != 'rtsp' and db.scalar(select(Camera.id).where(Camera.tenant_id == tenant.id, Camera.media_path == payload.media_path)):
        raise HTTPException(409, 'This stream is already registered')

    camera = Camera(tenant_id=tenant.id, site_id=site.id, name=payload.name,
        source_type=payload.source_type, enabled=True, state='paired' if payload.source_type == 'rtmp_push' else 'configured',
        media_path=payload.media_path if payload.source_type != 'rtsp' else None,
        host=approved_ip(payload.host) if payload.source_type == 'rtsp' else None,
        port=payload.port if payload.source_type == 'rtsp' else None,
        stream_path=approved_path(payload.stream_path) if payload.source_type == 'rtsp' else None,
        username=payload.username if payload.source_type == 'rtsp' else None,
        encrypted_password=encrypt_secret(payload.password.get_secret_value()) if payload.source_type == 'rtsp' and payload.password else None)
    db.add(camera)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Camera name or stream identity already registered')
    db.refresh(camera)
    sync_policy(db)
    return public_camera(camera)


class PairRequest(BaseModel):
    confirmation: str


@app.post('/api/cameras/{camera_id}/pair', response_model=CameraOut, dependencies=[Depends(require_operator)])
def pair_existing_rtmp(camera_id: str, payload: PairRequest, db: Session = Depends(get_db)):
    require_dev()
    cam = find_camera(db, camera_id)
    if cam.source_type != 'rtmp_push' or cam.media_path not in permitted_rtmp_paths():
        raise HTTPException(409, 'Not a supported RTMP push source')
    if payload.confirmation != f'PAIR {cam.media_path}':
        raise HTTPException(422, 'Explicit stream pairing acknowledgement required')
    if check_gateway(cam.media_path).status != 'online':
        raise HTTPException(409, 'RTMP stream not currently online')
    cam.state = 'paired'
    cam.access_version += 1
    secure_commit(db)
    db.refresh(cam)
    return public_camera(cam)


@app.patch('/api/cameras/{camera_id}', response_model=CameraOut, dependencies=[Depends(require_operator)])
def edit_camera(camera_id: str, payload: CameraEdit, db: Session = Depends(get_db)):
    require_dev()
    cam = find_camera(db, camera_id)
    connection_changes = any(getattr(payload, key) is not None for key in ('host','port','stream_path','username','password'))
    if connection_changes and cam.source_type != 'rtsp':
        raise HTTPException(422, 'Connection fields not editable for this source type')
    if payload.host is not None: approved_ip(payload.host)
    if payload.stream_path is not None: approved_path(payload.stream_path)
    was_enabled = cam.enabled
    if payload.name is not None: cam.name = payload.name
    if payload.enabled is not None: cam.enabled = payload.enabled
    if cam.source_type == 'rtsp':
        if payload.host is not None: cam.host = payload.host
        if payload.port is not None: cam.port = payload.port
        if payload.stream_path is not None: cam.stream_path = payload.stream_path
        if payload.username is not None: cam.username = payload.username
        if payload.password is not None: cam.encrypted_password = encrypt_secret(payload.password.get_secret_value())
        if connection_changes:
            cam.last_test_status = None
            cam.state = 'configured'
    if connection_changes or (payload.enabled is not None and was_enabled != payload.enabled):
        cam.access_version += 1
    if payload.enabled is False or connection_changes:
        cam.cleanup_pending = True
    # Revocation is published before any best-effort external cleanup.
    secure_commit(db)
    if cam.cleanup_pending:
        path = f'camera-{cam.id}' if cam.source_type == 'rtsp' else cam.media_path
        kicked = kick_active_viewers(path) if path else True
        removed = remove_source(cam)  # True for non-RTSP sources
        if kicked and removed:
            cam.cleanup_pending = False
            db.commit()
    db.refresh(cam)
    return public_camera(cam)


@app.delete('/api/cameras/{camera_id}', status_code=204, dependencies=[Depends(require_operator)])
def delete_camera(camera_id: str, db: Session = Depends(get_db)):
    require_dev()
    cam = find_camera(db,camera_id)
    if db.scalar(select(DetectionEvent.id).where(DetectionEvent.camera_id == cam.id)):
        raise HTTPException(409, 'Camera has detection history; disable instead')
    # CameraHealth/Transition both use ON DELETE CASCADE; deleting a monitored
    # camera would destroy the evidence v0.5 must retain.
    if (db.get(CameraHealth, cam.id) is not None or
            db.scalar(select(CameraHealthTransition.id).where(CameraHealthTransition.camera_id == cam.id))):
        raise HTTPException(409, 'Camera has monitoring history; disable instead')
    # Revoke first; do not delete records until media sessions are cleaned up.
    cam.enabled = False
    cam.access_version += 1
    cam.cleanup_pending = True
    secure_commit(db)
    path = f'camera-{cam.id}' if cam.source_type == 'rtsp' else cam.media_path
    if not ((kick_active_viewers(path) if path else True) and remove_source(cam)):
        raise HTTPException(503, 'Camera disabled but gateway cleanup is pending; retry deletion')
    db.delete(cam)
    db.commit()
    sync_policy(db)


def stream_path_for(cam: Camera) -> str | None:
    if cam.source_type == 'rtsp':
        return f'camera-{cam.id}' if cam.state == 'active' and cam.last_test_status == 'online' else None
    if cam.source_type == 'test_stream' and cam.media_path in DEMO_PATHS:
        return cam.media_path
    if cam.source_type == 'rtmp_push' and cam.media_path in permitted_rtmp_paths() and cam.state == 'paired':
        return cam.media_path
    return None


@app.get('/api/cameras/{camera_id}/stream', dependencies=[Depends(require_operator)])
def get_stream(camera_id: str, db: Session = Depends(get_db)):
    cam = find_camera(db,camera_id)
    if not cam.enabled:
        return {'status':'disabled', 'detail':'Camera disabled', 'readers':0}
    path = stream_path_for(cam)
    if path is None:
        return {'status':'unconfigured','detail':'Run connection test and activate the source', 'readers':0}
    status = check_gateway(path)
    return {'status':status.status, 'detail':status.detail, 'readers':status.readers}


@app.post('/api/cameras/{camera_id}/playback-ticket', dependencies=[Depends(require_operator)])
def playback_ticket(camera_id: str, session_id: str = Depends(require_operator), db: Session = Depends(get_db)):
    require_dev(); configured()
    cam = find_camera(db,camera_id)
    if not cam.enabled or cam.cleanup_pending:
        raise HTTPException(403, 'Camera is disabled or gateway cleanup pending')
    path = stream_path_for(cam)
    if path is None or check_gateway(path).status != 'online':
        raise HTTPException(409, 'Live stream not available')
    return {'whep_url': whep_url(path),
            'ticket': mint_ticket(settings.playback_signing_key, path, camera_id=cam.id,
                                  version=cam.access_version, session_id=session_id),
            'expires_in': 45}


@app.post('/api/cameras/{camera_id}/test-connection', dependencies=[Depends(require_operator)])
def test_camera_connection(camera_id: str, db: Session = Depends(get_db)):
    require_dev()
    cam = find_camera(db,camera_id)
    if not cam.enabled:
        return {'status':'disabled', 'detail':'Camera disabled'}
    if cam.source_type == 'rtmp_push':
        status = check_gateway(cam.media_path) if cam.media_path in permitted_rtmp_paths() else None
        return {'status':status.status,'detail':status.detail} if status else {'status':'unconfigured','detail':'No valid stream'}
    if cam.source_type != 'rtsp':
        return {'status':'not_applicable','detail':'Test publishers do not need RTSP probing'}
    result = probe(cam)
    cam.last_test_status = result['status']; cam.last_test_at = datetime.now(timezone.utc)
    db.commit()
    return result


@app.post('/api/cameras/{camera_id}/activate', dependencies=[Depends(require_operator)])
def activate_camera(camera_id: str, db: Session = Depends(get_db)):
    require_dev()
    cam = find_camera(db,camera_id)
    if cam.source_type != 'rtsp' or not cam.enabled or cam.last_test_status != 'online':
        raise HTTPException(409, 'Verified enabled RTSP source required')
    path = reconcile(cam)
    cam.state = 'active'
    cam.access_version += 1
    secure_commit(db)
    return {'status':'configured','media_path':path,'message':'Gateway source activated'}
