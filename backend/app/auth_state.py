"""Local, fail-closed authorization snapshot for the isolated media-auth sidecar.

Only opaque camera IDs, stream names and active session IDs appear in the
HMAC-authenticated snapshot. Atomic replacement makes concurrent readers safe.
The sidecar refuses snapshots older than 20 seconds or with invalid signatures.
Single-process development service only; no cluster/distributed guarantees.
"""
import hashlib
import hmac
import json
import os
import tempfile
import time
from threading import RLock
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .models import Camera, OperatorSession
from .streaming import DEMO_PATHS, permitted_rtmp_paths

policy_lock = RLock()


def _active_camera(cam: Camera) -> bool:
    if not cam.enabled or cam.cleanup_pending:
        return False
    if cam.source_type == 'rtmp_push':
        return cam.state == 'paired' and cam.media_path in permitted_rtmp_paths()
    if cam.source_type == 'test_stream':
        return cam.media_path in DEMO_PATHS
    if cam.source_type == 'rtsp':
        return cam.state == 'active' and cam.last_test_status == 'online' and not cam.cleanup_pending
    return False


def policy_data(db: Session, now: float | None = None) -> dict:
    now = now if now is not None else time.time()
    cameras = db.scalars(select(Camera)).all()
    sessions = db.scalars(select(OperatorSession).where(OperatorSession.revoked.is_(False))).all()
    return {'issued_at': int(now),
            'cameras': {('camera-' + cam.id if cam.source_type == 'rtsp' else cam.media_path):
                        {'id': cam.id, 'version': cam.access_version}
                        for cam in cameras if _active_camera(cam)},
            'sessions': {session.id: int((session.expires_at.replace(tzinfo=timezone.utc)
                                          if session.expires_at.tzinfo is None else session.expires_at).timestamp())
                         for session in sessions if (session.expires_at.replace(tzinfo=timezone.utc)
                         if session.expires_at.tzinfo is None else session.expires_at).timestamp() > now}}


def publish_policy(db: Session) -> None:
    if len(settings.media_api_secret) < 32:
        raise RuntimeError('Media auth secret missing')
    path = Path(settings.auth_state_path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    data = policy_data(db)
    raw = json.dumps(data, sort_keys=True, separators=(',', ':')).encode()
    signature = hmac.new(settings.media_api_secret.encode(), raw, hashlib.sha256).hexdigest()
    fd, temporary = tempfile.mkstemp(prefix='.auth-', dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'w') as output:
            json.dump({'data': data, 'signature': signature}, output, separators=(',', ':'))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
