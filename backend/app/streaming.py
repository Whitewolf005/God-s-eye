"""Gateway status uses an authenticated control API. No anonymous player URLs."""
from dataclasses import dataclass
import re
from urllib.parse import quote
import httpx
from .config import settings

DEMO_PATHS = {'demo-entrance', 'demo-loading'}
# Only pre-provisioned paths may be paired. The media authentication sidecar uses
# the same allowlist. Short names accommodate the CP Plus RTMP URL length limit.
def permitted_rtmp_paths() -> set[str]:
    values = [value.strip() for value in settings.rtmp_allowed_paths.split(',')]
    if not values or any(not re.fullmatch(r'[a-z][a-z0-9_-]{0,15}', name) for name in values):
        return set()  # Fail closed when configuration is malformed.
    return set(values)


@dataclass(frozen=True)
class StreamStatus:
    status: str
    detail: str
    readers: int = 0


def gateway_auth():
    return ('ge_control', settings.media_api_secret)


def check_gateway(path: str) -> StreamStatus:
    if not path or len(path) > 150 or not all(c.isalnum() or c in '_-.' for c in path):
        return StreamStatus('unconfigured', 'Invalid stream identity')
    try:
        with httpx.Client(timeout=3.0, auth=gateway_auth(), trust_env=False) as client:
            response = client.get(f"{settings.gateway_api_url}/v3/paths/get/{quote(path, safe='')}")
        if response.status_code == 404:
            return StreamStatus('offline', 'No active publisher')
        response.raise_for_status()
        info = response.json()
        if info.get('ready') is True:
            return StreamStatus('online', 'Source online', len(info.get('readers') or []))
        return StreamStatus('offline', 'Source not ready')
    except (httpx.HTTPError, ValueError):
        return StreamStatus('gateway_unavailable', 'Gateway unavailable or not authenticated')


def whep_url(path: str) -> str:
    if not path or not all(c.isalnum() or c in '_-.' for c in path):
        raise ValueError('Invalid path')
    return f'{settings.gateway_player_origin}/{quote(path, safe="")}/whep'


def kick_active_viewers(path: str) -> bool:
    """Best-effort session revocation for a disabled camera.

    Never kick sessions for another path. This is a pilot safeguard, not a
    substitute for centralized session revocation in production.
    """
    if not path or not all(c.isalnum() or c in '_-.' for c in path):
        return False
    try:
        with httpx.Client(timeout=3, auth=gateway_auth(), trust_env=False) as client:
            response = client.get(f'{settings.gateway_api_url}/v3/webrtcsessions/list')
            response.raise_for_status()
            sessions = response.json().get('items') or []
            for session in sessions:
                if session.get('path') != path:
                    continue
                session_id = session.get('id')
                if not isinstance(session_id, str) or not all(c.isalnum() or c in '-_' for c in session_id):
                    continue
                result = client.post(f'{settings.gateway_api_url}/v3/webrtcsessions/kick/{session_id}')
                result.raise_for_status()
        return True
    except (httpx.HTTPError, ValueError, TypeError):
        return False


def gateway_snapshot() -> dict[str, dict] | None:
    """Single bounded request for all path states. None means API unavailable.

    Does not return IPs/RTSP URLs to HTTP callers; caller must redact.
    """
    try:
        with httpx.Client(timeout=3.0, auth=gateway_auth(), trust_env=False) as client:
            response = client.get(f'{settings.gateway_api_url}/v3/paths/list')
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict) or not isinstance(data.get('items'), list):
            return None
        return {item['name']: item for item in data['items']
                if isinstance(item, dict) and isinstance(item.get('name'), str)}
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return None


def kick_all_viewers() -> bool:
    """Single-operator local logout: terminate all known WebRTC sessions.

    A failure is reported to the caller; never pretend existing sessions are
    closed when the gateway API is unavailable.
    """
    try:
        with httpx.Client(timeout=3, auth=gateway_auth(), trust_env=False) as client:
            response = client.get(f'{settings.gateway_api_url}/v3/webrtcsessions/list')
            response.raise_for_status()
            items = response.json().get('items') or []
            if not isinstance(items, list):
                return False
            for item in items:
                if not isinstance(item, dict):
                    return False
                sid = item.get('id')
                if not isinstance(sid, str) or not sid or not all(c.isalnum() or c in '-_' for c in sid):
                    return False
                result = client.post(f'{settings.gateway_api_url}/v3/webrtcsessions/kick/{sid}')
                result.raise_for_status()
        return True
    except (httpx.HTTPError, ValueError, TypeError):
        return False
