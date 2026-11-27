"""Minimal, scoped HMAC media tickets shared between backend and gateway auth helper.

No user credentials, camera credentials, IPs or original RTMP URLs enter tickets.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time

MAX_TICKET_AGE = 45


def _encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode('ascii')


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))


def mint_ticket(key: str, path: str, ttl: int = MAX_TICKET_AGE, *, camera_id: str = "", version: int = 0, session_id: str = "") -> str:
    if not 1 <= ttl <= MAX_TICKET_AGE or not path or len(path) > 150 or len(key) < 32:
        raise ValueError('Invalid ticket configuration')
    data = {'aud': 'gods-eye-whep', 'path': path, 'exp': int(time.time()) + ttl,
            'nonce': secrets.token_urlsafe(12), 'camera_id': camera_id,
            'version': version, 'session_id': session_id}
    raw = json.dumps(data, separators=(',', ':'), sort_keys=True).encode()
    payload = _encode(raw)
    sig = _encode(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest())
    return f'{payload}.{sig}'


def validate_ticket(key: str, ticket: str, path: str) -> bool:
    if not key or len(key) < 32 or not ticket or len(ticket) > 1024 or ticket.count('.') != 1:
        return False
    try:
        payload, sig = ticket.split('.')
        expected = _encode(hmac.new(key.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return False
        data = json.loads(_decode(payload))
        now = int(time.time())
        return (data.get('aud') == 'gods-eye-whep'
                and data.get('path') == path
                and type(data.get('exp')) is int
                and now < data['exp'] <= now + MAX_TICKET_AGE)
    except (ValueError, TypeError, KeyError, UnicodeError, json.JSONDecodeError):
        return False


def verified_claims(key: str, ticket: str, path: str) -> dict | None:
    """Recover trusted claims only after signature and expiry validation."""
    if not validate_ticket(key, ticket, path):
        return None
    try:
        payload = json.loads(_decode(ticket.split('.')[0]))
        if (not isinstance(payload.get('camera_id'), str)
                or not isinstance(payload.get('session_id'), str)
                or type(payload.get('version')) is not int
                or not isinstance(payload.get('nonce'), str)):
            return None
        return payload
    except (ValueError, TypeError, KeyError):
        return None
