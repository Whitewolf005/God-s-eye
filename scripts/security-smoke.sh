#!/bin/sh
# Run with backend and secured MediaMTX running; prints no credentials.
set -eu
api_code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/api/cameras || true)
media_code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9997/v3/paths/list || true)
printf 'Unauthenticated God\047s Eye camera API: %s (expected 401)\n' "$api_code"
printf 'Unauthenticated MediaMTX control API: %s (expected 401)\n' "$media_code"
if [ "$api_code" != 401 ] || [ "$media_code" != 401 ]; then
  echo 'FAIL: missing auth or service not reachable. Do not use real cameras.'
  exit 1
fi
echo 'PASS: basic anonymous API access blocked. This is not a full penetration test.'
