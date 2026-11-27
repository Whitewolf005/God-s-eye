"""Bounded LAN-only RTSP connection tests and authenticated gateway administration."""
import ipaddress
import time
import uuid
import re
from urllib.parse import quote
import httpx
from fastapi import HTTPException
from .security import decrypt_secret
from .config import settings
from .streaming import gateway_auth, check_gateway

RFC1918 = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def approved_ip(value: str) -> str:
    try:
        ip = ipaddress.ip_address(value)
        cidrs = [ipaddress.ip_network(item.strip(), strict=False)
                 for item in settings.camera_allowed_cidrs.split(',') if item.strip()]
    except (ValueError, TypeError):
        raise HTTPException(422, 'Invalid camera address or allowlisted subnet')
    if (ip.version != 4 or not any(ip in net for net in RFC1918)
            or not cidrs or not any(ip in net for net in cidrs)):
        raise HTTPException(422, 'Camera must be within an explicitly approved private LAN subnet')
    return str(ip)


def approved_path(value: str) -> str:
    if not value or value.startswith(('rtsp:', 'http:')):
        raise HTTPException(422, 'Invalid RTSP stream path')
    path = value.lstrip('/')
    if not path or len(path) > 300 or any(ord(c) < 33 or ord(c) > 126 or c in '#@\\' for c in path) or '://' in path or re.search(r'(?i)(?:[?&;])(?:pass|password|token|secret|key|auth)=', path):
        raise HTTPException(422, 'Invalid RTSP stream path')
    return path


def camera_url(cam):
    host = approved_ip(cam.host)
    path = approved_path(cam.stream_path)
    user = quote(cam.username or '', safe='')
    pw = quote(decrypt_secret(cam.encrypted_password), safe='')
    auth = f'{user}:{pw}@' if user else ''
    return f'rtsp://{auth}{host}:{cam.port or 554}/{path}'


def _gateway_source(path: str, url: str):
    """Gateway control plane stores source credentials only in its protected runtime config.

    Never pass RTSP passwords as process argv (old ffprobe behaviour).
    """
    try:
        with httpx.Client(timeout=4, auth=gateway_auth(), trust_env=False) as client:
            r = client.post(f'{settings.gateway_api_url}/v3/config/paths/add/{path}',
                            json={'source': url, 'rtspTransport': 'tcp'})
            if r.status_code in (400, 409):
                r = client.patch(f'{settings.gateway_api_url}/v3/config/paths/patch/{path}',
                                 json={'source': url, 'rtspTransport': 'tcp'})
            r.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(502, 'Gateway refused the camera configuration')


def _delete_gateway_path(path: str) -> bool:
    try:
        with httpx.Client(timeout=3, auth=gateway_auth(), trust_env=False) as client:
            response = client.delete(f'{settings.gateway_api_url}/v3/config/paths/delete/{path}')
            if response.status_code == 404:
                return True
            response.raise_for_status()
            return True
    except httpx.HTTPError:
        return False


def probe(cam):
    """Test a temporary RTSP source via the gateway; no ffprobe command line.

    If gateway cleanup fails, report failure instead of silently retaining the
    credential-bearing temporary configuration.
    """
    path = f'probe-{uuid.uuid4()}'
    status = 'timeout'
    try:
        _gateway_source(path, camera_url(cam))
        for _ in range(8):
            sample = check_gateway(path)
            if sample.status == 'online':
                status = 'online'
                break
            if sample.status == 'gateway_unavailable':
                status = 'gateway_unavailable'
                break
            time.sleep(0.7)
    finally:
        clean = _delete_gateway_path(path)
    if not clean:
        return {'status': 'cleanup_failed', 'detail': 'Temporary gateway test source removal failed; restart gateway securely'}
    return {'status': status,
            'detail': 'Gateway reports a live RTSP source' if status == 'online' else
                      'No ready RTSP source within the bounded connection test'}


def reconcile(cam):
    path = f'camera-{cam.id}'
    _gateway_source(path, camera_url(cam))
    return path


def ensure_source(cam):
    """Restore an authorised RTSP source after MediaMTX loses volatile API config.

    Existing path configuration is not sent to browser clients or logs.
    """
    path = f'camera-{cam.id}'
    try:
        with httpx.Client(timeout=3, auth=gateway_auth(), trust_env=False) as client:
            result = client.get(f'{settings.gateway_api_url}/v3/config/paths/get/{path}')
        if result.status_code == 200:
            # Reapply if a stale or unexpected source replaced this path.
            try:
                if result.json().get('source') == camera_url(cam):
                    return path
            except (ValueError, TypeError, AttributeError):
                raise HTTPException(502, 'Unexpected gateway RTSP configuration')
            return reconcile(cam)
        if result.status_code != 404:
            raise HTTPException(502, 'Gateway RTSP configuration state unavailable')
    except httpx.HTTPError:
        raise HTTPException(502, 'Gateway RTSP configuration state unavailable')
    return reconcile(cam)


def remove_source(cam):
    if cam.source_type != 'rtsp':
        return True
    return _delete_gateway_path(f'camera-{cam.id}')
