#!/usr/bin/env python3
"""Check local signed media-authorisation snapshot without printing its contents."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'backend'))
sys.path.insert(0, str(root / 'security'))
try:
    from app.config import settings
    from policy import load_policy
    state = load_policy(settings.media_api_secret, settings.auth_state_path)
except Exception:
    state = None

if state is None:
    print('FAIL: signed media access state is missing, stale or invalid. New playback must be denied.')
    raise SystemExit(1)
print('PASS: signed media access state is valid and fresh (no camera or session details printed).')
