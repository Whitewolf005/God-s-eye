"""Deny-by-default MediaMTX HTTP auth hook. Internal Docker service only.

NOTE: legacy ezyLiv RTMP URL length constraint currently prevents publisher credentials.
Set ALLOW_LEGACY_RTMP_PUBLISH=true ONLY during authorised LAN tests, then disable it.
"""
import hmac
import hashlib
import time
from threading import Lock
import json
import re
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tickets import verified_claims
from policy import load_policy

API_SECRET = os.environ.get('MEDIA_API_SECRET', '')
PLAYBACK_SIGNING_KEY = os.environ.get('PLAYBACK_SIGNING_KEY', '')
ALLOW_LEGACY = os.environ.get('ALLOW_LEGACY_RTMP_PUBLISH', '').lower() == 'true'

def legacy_paths() -> set[str]:
    names = [n.strip() for n in os.environ.get('RTMP_ALLOWED_PATHS', 'x,y').split(',')]
    if not names or any(not re.fullmatch(r'[a-z][a-z0-9_-]{0,15}', n) for n in names):
        return set()
    return set(names)


_nonce_lock = Lock()
_consumed: dict[str, tuple[int, str]] = {}


def _single_use(ticket: str, expiry: int, connection_id: str = "") -> bool:
    """One authorisation per ticket per sidecar process; strict on retries."""
    token_hash = hashlib.sha256(ticket.encode()).hexdigest()
    with _nonce_lock:
        now = int(time.time())
        for key, (until, _previous_connection) in list(_consumed.items()):
            if until <= now:
                _consumed.pop(key, None)
        previous = _consumed.get(token_hash)
        if previous:
            # A gateway can legitimately recheck auth for the *same* session.
            # Never grant the ticket to a different connection ID.
            return bool(connection_id and previous[1] and connection_id == previous[1])
        _consumed[token_hash] = (expiry, connection_id)
        return True


def allowed_view(ticket: str, path: str, connection_id: str = "") -> bool:
    claims = verified_claims(PLAYBACK_SIGNING_KEY, ticket, path)
    if not claims or not claims.get('camera_id') or not claims.get('session_id'):
        return False
    current = load_policy(API_SECRET)
    if current is None:
        return False
    camera = current['cameras'].get(path)
    return bool(camera and camera.get('id') == claims['camera_id']
                and camera.get('version') == claims['version']
                and type(current['sessions'].get(claims['session_id'])) is int
                and int(time.time()) < current['sessions'][claims['session_id']]
                and _single_use(ticket, claims['exp'], connection_id))


def authorize(request: dict) -> bool:
    action = request.get('action')
    path = request.get('path')
    protocol = request.get('protocol')
    user = request.get('user') or ''
    password = request.get('password') or ''
    if action == 'api':
        return user == 'ge_control' and hmac.compare_digest(password, API_SECRET)
    if action == 'publish':
        if protocol == 'rtsp' and path in ('demo-entrance', 'demo-loading'):
            # RTSP publishing is loopback-bound at Docker host. Demo-only.
            return True
        if ALLOW_LEGACY and protocol == 'rtmp' and path in legacy_paths():
            # DOCUMENTED RISK: any host reaching LAN 1935 can claim an allowlisted path.
            return True
        return False
    if action == 'read':
        return (protocol == 'webrtc' and user == 'ge_viewer'
                and allowed_view(password, path or '', str(request.get('id') or '')))
    return False


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/auth':
            self.send_error(404)
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0 or length > 8192:
                raise ValueError('Invalid request length')
            raw = self.rfile.read(length)
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError('Invalid payload')
            allowed = authorize(payload)
        except (ValueError, TypeError, UnicodeError, json.JSONDecodeError):
            allowed = False
        self.send_response(200 if allowed else 401)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        # Avoid writing auth payload, tickets or passwords to container logs.
        return


if __name__ == '__main__':
    if len(API_SECRET) < 32 or len(PLAYBACK_SIGNING_KEY) < 32 or API_SECRET == PLAYBACK_SIGNING_KEY:
        sys.exit('Configure separate strong MEDIA_API_SECRET and PLAYBACK_SIGNING_KEY')
    print('Gods Eye media authentication helper started (deny-by-default); legacy RTMP =', ALLOW_LEGACY, flush=True)
    ThreadingHTTPServer(('0.0.0.0', 3001), Handler).serve_forever()
