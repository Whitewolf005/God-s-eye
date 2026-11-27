"""Local-only operator security, time-bounded tokens, safe credential encryption."""
from collections import defaultdict, deque
from threading import Lock
from time import monotonic
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import Depends
from sqlalchemy.orm import Session
from .db import get_db
from .models import OperatorSession
from fastapi import HTTPException, Header, Request
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from cryptography.fernet import Fernet, InvalidToken
from .config import settings

_lock = Lock()
_failed_logins: dict[str, deque[float]] = defaultdict(deque)
_LOGIN_WINDOW = 300
_LOGIN_LIMIT = 5
_SESSION_TTL = 3600


def configured():
    if (settings.app_env != 'development'
            or len(settings.operator_password) < 12
            or len(settings.token_secret) < 32
            or len(settings.media_api_secret) < 32
            or len(settings.playback_signing_key) < 32
            or settings.token_secret == settings.playback_signing_key
            or settings.media_api_secret == settings.playback_signing_key
            or settings.token_secret == settings.media_api_secret):
        raise HTTPException(503, 'Gods Eye local security settings are incomplete. Read SECURITY.md')
    try:
        Fernet(settings.camera_encryption_key.encode())
    except (ValueError, TypeError):
        raise HTTPException(503, 'Camera encryption configuration is invalid')


def serializer():
    configured()
    return URLSafeTimedSerializer(settings.token_secret, salt='gods-eye-operator-v2')


def login(username: str, password: str, client: str = 'local') -> str:
    configured()
    # This is an in-process limiter for a single local API process, not a distributed rate limiter.
    now = monotonic()
    key = client[:120]
    with _lock:
        q = _failed_logins[key]
        while q and now - q[0] > _LOGIN_WINDOW:
            q.popleft()
        if len(q) >= _LOGIN_LIMIT:
            raise HTTPException(429, 'Too many attempts. Try again later')
    valid = (secrets.compare_digest(username, settings.operator_username)
             and secrets.compare_digest(password, settings.operator_password))
    if not valid:
        with _lock:
            _failed_logins[key].append(now)
        raise HTTPException(401, 'Invalid credentials')
    with _lock:
        _failed_logins.pop(key, None)
    return serializer().dumps({'sub': username, 'role': 'local_admin', 'sid': str(uuid.uuid4())})


def require_operator(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> str:
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Operator login required')
    try:
        payload = serializer().loads(authorization[7:], max_age=_SESSION_TTL)
        sid = payload.get('sid')
        if (payload.get('sub') != settings.operator_username or payload.get('role') != 'local_admin'
                or not isinstance(sid, str)):
            raise ValueError('Invalid session')
        record = db.get(OperatorSession, sid)
        if (record is None or record.revoked
                or (record.expires_at.replace(tzinfo=timezone.utc) if record.expires_at.tzinfo is None else record.expires_at) <= datetime.now(timezone.utc)):
            raise ValueError('Revoked or expired session')
        return sid
    except (BadSignature, SignatureExpired, ValueError):
        raise HTTPException(401, 'Invalid or expired session')


def encrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    configured()
    return Fernet(settings.camera_encryption_key.encode()).encrypt(value.encode()).decode()


def decrypt_secret(value: str | None) -> str:
    if not value:
        return ''
    configured()
    try:
        return Fernet(settings.camera_encryption_key.encode()).decrypt(value.encode()).decode()
    except InvalidToken:
        raise HTTPException(503, 'Stored camera credentials are unreadable')


def start_operator_session(db: Session, token: str) -> None:
    payload = serializer().loads(token, max_age=_SESSION_TTL)
    now = datetime.now(timezone.utc)
    db.add(OperatorSession(id=payload['sid'], revoked=False, created_at=now,
                           expires_at=now + timedelta(seconds=_SESSION_TTL)))
    db.commit()
