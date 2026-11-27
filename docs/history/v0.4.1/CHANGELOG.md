# Changelog

## v0.4.1 — Quality & Security Remediation Candidate (2026-11-26)

- Add camera-scoped, generation-scoped, operator-session-scoped WebRTC tickets.
- Add signed atomic revocation policy between FastAPI and MediaMTX HTTP-auth sidecar; fail closed if state is invalid/stale.
- Reject replay between WebRTC connection IDs, retaining same-session authorisation rechecks.
- Persist revocable login sessions; server-side logout, durable gateway cleanup retry on logout and cleanup visibility.
- Enforce unique physical stream ownership at the database layer and add idempotent upgrade `0004`.
- Remove local `ffprobe` processes containing RTSP passwords; test via temporary protected gateway path.
- Add RTSP source restoration and retryable media session/source cleanup.
- Correct coverage reporting after disabling cameras; add browser-side frame-stall warning where supported.
- Improve camera-management cleanup indicators, logout UX, and refresh-concurrency handling.
- Expand backend tests to 43 passing; add migration, security and Mac acceptance documentation.

No actual YOLO/AI detection, ONVIF or DVR integration included. The two-camera physical test remains pending.
