#!/usr/bin/env python3
"""Offline, secret-safe configuration guard for local pilot deployment."""
import base64
import ipaddress
import re
from pathlib import Path
from urllib.parse import urlsplit, unquote

root = Path(__file__).resolve().parents[1]
envfile = root / '.env'
if not envfile.is_file():
    raise SystemExit('FAIL: root .env not found')
values = {}
for line in envfile.read_text().splitlines():
    stripped = line.strip()
    if not stripped or stripped.startswith('#') or '=' not in line:
        continue
    key, value = line.split('=', 1)
    values[key.strip()] = value.strip().strip('"').strip("'")

errors = []
for name, minimum in [('OPERATOR_PASSWORD', 12), ('TOKEN_SECRET', 32),
                      ('MEDIA_API_SECRET', 32), ('PLAYBACK_SIGNING_KEY', 32)]:
    if len(values.get(name, '')) < minimum or values.get(name, '').startswith(('CHANGE_', 'REPLACE_')):
        errors.append(f'{name} must contain a real unique secret ({minimum}+ characters)')
if not values.get('POSTGRES_PASSWORD') or values.get('POSTGRES_PASSWORD') in ('local_dev_change_me', 'your_actual_password', 'YOUR_NEW_PASSWORD'):
    errors.append('Replace the example PostgreSQL password with the existing actual database password')
keys = ('TOKEN_SECRET','MEDIA_API_SECRET','PLAYBACK_SIGNING_KEY')
if len({values.get(k) for k in keys}) != len(keys):
    errors.append('Token, control and playback secrets must be distinct')
try:
    cipher_key = base64.urlsafe_b64decode(values['CAMERA_ENCRYPTION_KEY'])
    if len(cipher_key) != 32:
        raise ValueError()
except (KeyError, ValueError, TypeError):
    errors.append('CAMERA_ENCRYPTION_KEY is not a valid Fernet key')
try:
    url = urlsplit(values['DATABASE_URL'])
    if (url.hostname != '127.0.0.1' or url.port != 5432 or
        unquote(url.password or '') != values['POSTGRES_PASSWORD']):
        errors.append('DATABASE_URL host/port/password do not match local PostgreSQL settings')
except (ValueError, KeyError):
    errors.append('DATABASE_URL is malformed')

ip = values.get('RTMP_BIND_ADDRESS', '127.0.0.1')
try:
    parsed = ipaddress.ip_address(ip)
    if parsed.version != 4 or not (parsed.is_private or parsed.is_loopback) or parsed.is_unspecified:
        errors.append('RTMP_BIND_ADDRESS must be a private IPv4 assigned to this Mac, never 0.0.0.0')
except ValueError:
    errors.append('RTMP_BIND_ADDRESS must be a private IPv4, not a hostname')
allowed = [n.strip() for n in values.get('RTMP_ALLOWED_PATHS', 'x,y').split(',')]
if not allowed or len(allowed) != len(set(allowed)) or any(not re.fullmatch(r'[a-z][a-z0-9_-]{0,15}', n) for n in allowed):
    errors.append('RTMP_ALLOWED_PATHS must be a comma-separated list of distinct short stream identities')
if any(path not in ('x', 'y') for path in allowed):
    errors.append('This v0.4 local gateway currently provisions only x and y; update mediamtx.yml for additional paths')
try:
    interval = int(values.get('HEALTH_POLL_SECONDS', '10'))
    if not 5 <= interval <= 60:
        errors.append('HEALTH_POLL_SECONDS must be between 5 and 60')
except ValueError:
    errors.append('HEALTH_POLL_SECONDS must be an integer')
if values.get('APP_ENV', 'development') != 'development':
    errors.append('This baseline only supports APP_ENV=development')

if errors:
    for error in errors:
        print('FAIL:', error)
    raise SystemExit(1)

print('PASS: Local configuration structure is valid (secrets NOT printed).')
if len(values.get('POSTGRES_PASSWORD','')) < 12:
    print('WARNING: Existing PostgreSQL password is short; consider rotating it later without deleting the database.')
if values.get('ALLOW_LEGACY_RTMP_PUBLISH', 'false').lower() == 'true':
    print('WARNING: Unauthenticated RTMP publishing is enabled for all allowed paths. Use trusted LAN only, briefly.')
else:
    print('PASS: Legacy unauthenticated RTMP publishing is disabled.')
