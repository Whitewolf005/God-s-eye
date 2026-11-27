# v0.4.1 Mac / two-camera acceptance protocol

**Run only on your own cameras on a trusted isolated LAN. Do not share passwords, IP addresses, screenshots of credentials, real footage or database backups in issue reports.**

## Prerequisites

- Backend is revision `0004` (`cd backend && alembic current`) and frontend clean build passes (`cd frontend && npm ci && npm run build`).
- FastAPI is bound only to `127.0.0.1:8000`, WebRTC/WHEP to `127.0.0.1:8889`, MediaMTX API to `127.0.0.1:9997`.
- The two CP Plus cameras are on the same restricted local network as the Mac. Enable the legacy RTMP exception *temporarily* for these authorised camera publishing tests only.
- `./scripts/security-smoke.sh` reports two HTTP 401 responses for unauthenticated API access.

## Test matrix — record pass/fail locally

| Test | Procedure | Pass criterion |
|---|---|---|
| Authentication | Open UI in private window without logging in | Camera inventory and actual WHEP playback are denied |
| User sessions | Sign in, refresh, sign out, retry old token in a local test client | Previous token is rejected; gateway-session cleanup status is truthful |
| Two publishers | Configure camera A to publish to RTMP `/x`, camera B to `/y`; inspect MediaMTX stream status | Both independently ready, neither stream derived from the other |
| Two camera registration | Register and deliberately pair two separate records | Path A/B owned by different records; duplicate path rejected |
| Live wall | View both physical feeds concurrently through the authenticated UI | Both moving live feeds display, not test footage; no accidental crossing |
| Playback scope | Try using ticket for A against B | Media-auth refuses the wrong stream |
| Disable A | Disable A while B remains visible | New A sessions denied; B continues. Existing A session kicked or explicitly marked cleanup pending |
| Logout | Logout while viewing, then briefly interrupt MediaMTX during logout | Backend token revoked, new playback denied, session cleanup confirmed or marked pending; retry completes once gateway recovers |
| Disconnect A | Switch off RTMP publishing of A (leave B running) | A becomes offline after bounded poll; B stays online; no stale footage falsely labelled live |
| Recovery | Re-enable A publishing, recheck | A returns online independently without changing B's stream |
| Browser freeze | Pause/interrupt source mid-playback | Browser watchdog warns on stalled decoded frames where browser API supports it; do not mistake gateway ready for frame health |
| Gateway restart | Restart MediaMTX, then restart publisher as needed | RTMP paths recover; RTSP configured source auto-restored if applicable |
| Secrets | Review frontend network, backend logs, container logs | No API response or routine app logs contain camera passwords or auth secrets |
| Resource use | Run two live feeds for 30–60 minutes on the 8GB Mac | No uncontrolled growth, memory exhaustion, or repeated stalled sessions |
| Stop | Switch off camera RTMP in ezyLiv+, stop apps/Compose without `-v` | No active publishing; DB volume preserved |

**Do not sign off the release as production ready while legacy anonymous RTMP is used** even if all test cases pass. Client-side fps/frame-progress proof is not server-side detection coverage.

## Diagnostic commands (safe output only)

```bash
cd ~/Downloads/gods-eye-v0.3
./scripts/security-smoke.sh
docker compose -p gods-eye-v03 ps
# Inspect locally; do not upload raw logs since they may show connection IPs:
docker compose -p gods-eye-v03 logs --tail=30 mediamtx
```

For an issue, report camera A/B anonymised IDs, precise failure step, return HTTP **status code**, and whether the stream was connected at gateway level. Do not include secret-bearing URLs, passwords or private network addresses in public bug reports.
