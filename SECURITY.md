# God's Eye v0.4.1 — Security boundaries and known limitations

**Development-only; fail closed for new playback. Do not expose the web UI, API, WHEP, RTSP, PostgreSQL or media-auth service to the public internet.**

## Authorisation design

1. Operator logs in to the localhost FastAPI app. FastAPI creates a database-backed operator session with an opaque identifier and 1-hour expiry.
2. Enabled, paired cameras and active sessions are published to `runtime/auth-state.json` as a canonical JSON object plus HMAC-SHA256 signature using `MEDIA_API_SECRET`. An atomic replace prevents readers from seeing partial writes.
3. The isolated `media_auth` sidecar checks the signed snapshot on every WHEP `read` authorisation. It rejects missing, invalid, future-dated and >20-second-old snapshots. The policy includes **per-session expiry** and **per-camera access version**. A ticket cannot be used for a different path, camera version, or revoked session.
4. A valid ticket authorises one distinct WHEP session ID. A repeated check for that **same** MediaMTX session ID can succeed during the 45-second ticket lifetime; reuse by a different ID is rejected. The replay cache is process-local; a sidecar restart loses it, but all tokens remain signature-, session-, version- and age-scoped.
5. On camera disable or re-pairing, policy is updated while holding the shared process lock before DB commit. Existing WHEP sessions are kicked through the authenticated MediaMTX API. On failure, `gateway_cleanup_pending` remains visible and background retries continue. **Do not claim all already-established sessions were terminated if MediaMTX cannot confirm it.**
6. Logout revokes the operator session server-side, denies future API/video access, and reports `gateway_session_cleanup: pending` if the gateway did not confirm all existing WebRTC sessions were closed. A durable pending marker is retried by the gateway reconciler. A successful retry may close other viewer sessions because the current release is single-operator only.

## Critical unresolved risk: legacy publisher authentication

`ALLOW_LEGACY_RTMP_PUBLISH=false` is the default. Setting it to `true` permits **unauthenticated RTMP publishing to BOTH `/x` and `/y`** through the configured LAN-bound port 1935. This is necessary only while testing the CP Plus model whose tested short RTMP URL did not allow publisher credentials. Any device that can reach that port could try to publish as either camera. **Administrative `PAIR x` or `PAIR y` does not prove physical publisher identity.** Do not enable on shared/untrusted networks or expose by port-forwarding. A genuinely authenticated site gateway, RTMPS with camera credentials where supported, or appropriately enforced isolated camera network is required for production.

## Other open risks

- Physical sidecar + MediaMTX WebRTC/WHEP behaviour, including same-ID auth rechecks and peer kicks, must still be tested on the owner's Mac and both CP Plus cameras. Current Python tests do not run MediaMTX.
- Gateway availability status does **not** prove a fresh decoded frame, image content or SLA uptime. Client-side browser watchdog uses `getVideoPlaybackQuality()` only if available in that browser.
- Browser UI limits to two sessions for the development Mac, but backend/gateway do not enforce a global two-viewer quota; a malicious authorized client could create more sessions. Remediate before broader access.
- Camera RTSP usernames, hosts and paths remain stored as database metadata and in protected gateway runtime config. Camera passwords are Fernet-encrypted in PostgreSQL but are decrypted for authenticated gateway source configuration. They are no longer passed in a local `ffprobe` process command line. This is **not a zero-retention guarantee**; Docker/Desktop, Mac networking logs, shell history and backups can retain IPs or metadata.
- Single local operator, development mode only; no tenant-isolated RBAC, SSO, MFA, per-site access-control policies, tamper-proof auditing, notification/escalation security, TLS for LAN access or independently verified intrusion testing.
- `TOKEN_SECRET` must be rotated when operator credentials are rotated to invalidate older signed operator tokens. Never rotate `CAMERA_ENCRYPTION_KEY` without safely re-encrypting camera secrets; losing it makes them unreadable.
- Running multiple backend workers/processes against the same local auth-state file is unsupported. One worker and one local gateway only.
- No locked container image digests, full resolved dependency audit or production-grade deployment secrets manager is provided.

## Privacy and operations

`.env`, `runtime/`, recordings, logs and databases/backups are excluded from distributable release ZIPs. The runtime state contains opaque session IDs, camera IDs and public stream names, not operator or camera passwords, RTSP URLs or private camera IP addresses. It is stored with restrictive filesystem permissions and read-only container access.

Do not upload `pg_dump` backups, `.env`, camera clips or Docker diagnostic logs. Use `umask 077`, maintain local access control and follow site consent/retention requirements before testing anyone else's camera. Disable camera RTMP publishing before shutdown. Keep `ALLOW_LEGACY_RTMP_PUBLISH=false` outside authorised isolated LAN testing.

## v0.5.0-alpha.1 boundary — important

The Site CRUD and UI features do **not** make this source production-ready. Authentication remains local-development-only, the demo tenant is still used internally, direct CP Plus legacy RTMP publishing has no physical publisher cryptographic proof, and the current gateway is not a secure cloud site gateway. MediaMTX readiness does not prove fresh decoded frames. **Do not publicly expose the FastAPI, WebRTC or RTMP services.**

A real production/security design is tracked in `docs/v05/FINAL_HERO_BLUEPRINT.md` and is not implemented in this alpha.

## v0.5.0-alpha.1.1 review hardening

Archived-site cameras are blocked from active inventory and control/playback APIs, while historical status transitions remain queryable by authorised local operators. Deletion is blocked when camera monitoring history exists. These are local data-safety measures; production RBAC, gateway enrollment, audit retention and remote media trust boundaries remain unimplemented. See `docs/v05/ALPHA1_1_INDEPENDENT_CODE_REVIEW.md`.
