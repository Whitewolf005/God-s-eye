"""Validate the backend's atomic, signed allow-policy snapshot; fail closed."""
import hashlib
import hmac
import json
import os
import time
from pathlib import Path


def load_policy(secret: str, path: str | None = None, *, now: float | None = None) -> dict | None:
    path = path or os.environ.get('AUTH_STATE_PATH', '/auth_state/auth-state.json')
    now = time.time() if now is None else now
    if len(secret) < 32:
        return None
    try:
        stat = Path(path).stat()
        if stat.st_size > 65536 or stat.st_size < 40:
            return None
        document = json.loads(Path(path).read_text())
        data, signature = document['data'], document['signature']
        raw = json.dumps(data, sort_keys=True, separators=(',', ':')).encode()
        expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return None
        issued = data.get('issued_at')
        if (type(issued) is not int or issued > now + 3 or now - issued > 20
                or not isinstance(data.get('cameras'), dict) or not isinstance(data.get('sessions'), dict)):
            return None
        return data
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
