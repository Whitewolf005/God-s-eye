"""Read-only camera monitoring sampler; no camera credentials or IPs persisted.

Gateway ready means publisher available, not decoded frames are fresh. Dashboard
must never describe this as verified frame health or historical SLA uptime.
"""
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Camera, CameraHealth, CameraHealthTransition
from .streaming import gateway_snapshot, permitted_rtmp_paths, DEMO_PATHS


def path_for(camera: Camera) -> str | None:
    if camera.source_type == 'test_stream' and camera.media_path in DEMO_PATHS:
        return camera.media_path
    if camera.source_type == 'rtmp_push' and camera.state == 'paired' and camera.media_path in permitted_rtmp_paths():
        return camera.media_path
    if camera.source_type == 'rtsp' and camera.state == 'active' and camera.last_test_status == 'online':
        return f'camera-{camera.id}'
    return None


def _codec_labels(value) -> str | None:
    if not isinstance(value, list):
        return None
    clean = [v[:30] for v in value if isinstance(v, str) and len(v) < 60
             and all(ch.isalnum() or ch in ' -_./' for ch in v)]
    return ', '.join(clean[:4])[:120] or None


def sample_once(db: Session, snapshot: dict | None = None, now: datetime | None = None):
    """Record state *transitions*; call from a single local monitoring worker.

    A gateway API outage affects every source but never flips pairing state.
    """
    if snapshot is None:
        snapshot = gateway_snapshot()
    now = now or datetime.now(timezone.utc)
    cameras = db.scalars(select(Camera)).all()
    for camera in cameras:
        path = path_for(camera)
        info = snapshot.get(path) if snapshot is not None and path else None
        if not camera.enabled:
            status = 'disabled'
        elif camera.source_type == 'rtmp_push' and camera.state != 'paired':
            status = 'unpaired'
        elif path is None:
            status = 'unconfigured'
        elif snapshot is None:
            status = 'gateway_unavailable'
        elif info and info.get('ready') is True:
            status = 'online'
        else:
            status = 'offline'
        health = db.get(CameraHealth, camera.id)
        if health is None:
            health = CameraHealth(camera_id=camera.id, status=status,
                                  changed_at=now, last_checked_at=now)
            db.add(health)
            db.add(CameraHealthTransition(camera_id=camera.id, previous_status=None, status=status, changed_at=now))
        elif health.status != status:
            db.add(CameraHealthTransition(camera_id=camera.id, previous_status=health.status, status=status, changed_at=now))
            health.status = status
            health.changed_at = now
        health.last_checked_at = now
        health.readers = len(info.get('readers') or []) if status == 'online' else 0
        health.codecs = _codec_labels(info.get('tracks')) if status == 'online' else None
        if status == 'online':
            health.last_online_at = now
    db.commit()
