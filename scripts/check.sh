#!/usr/bin/env bash
# Safe local health check: never prints camera IPs, gateway contents or secrets.
set -euo pipefail
printf 'Backend health: '
curl --fail --silent --show-error 'http://127.0.0.1:8000/api/health'
printf '\nMediaMTX anonymous control API access: '
status=$(curl -s -o /dev/null -w '%{http_code}' 'http://127.0.0.1:9997/v3/paths/list' || true)
printf '%s (expected 401)\n' "$status"
if [[ "$status" != 401 ]]; then
  echo 'WARNING: Gateway control API not securely denying anonymous requests (or unavailable).'
  exit 1
fi
