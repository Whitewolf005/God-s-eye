# God's Eye Assurance v0.5 — Independent Alpha 1.1 Source Review

**Reviewed:** 2026-11-27 | **Inputs:** `gods-eye-v0.5-alpha1-git-ready.zip`, `docs/v05/FINAL_HERO_BLUEPRINT.md`, `docs/v05/ALIGNMENT_AUDIT.md`, previous architectural reviews. **Remote GitHub repository not accessed.** This is a source/static/test review, not a customer deployment sign-off.

## Executive verdict

**Local development GO with restrictions; customer/remote-site release NO-GO.** The current code is an Alpha 1 milestone, **not** a complete implementation of the Hero Blueprint. All four observability pages, secure edge gateways and full UI/UX remain to be implemented. The repository documents and runbook should tell that truth.

## Validation evidence (this review)

- Original source archive inspected and ZIP integrity verified.
- Original Alpha 1: **48/48 backend tests passed**, **73% Python line coverage** measured with `pytest-cov` on Python 3.13/Linux. A 0004→0005 SQLite rehearsal preserved site and camera records.
- Found and independently reproduced: archived site cameras could still be listed and re-enabled through the API. Alpha 1.1 change prohibits this on active endpoints while preserving explicitly requested historical status transitions.
- Found: monitored camera deletion could cascade-delete `CameraHealth` and `CameraHealthTransition`. Alpha 1.1 now returns **409** when monitoring evidence exists, preserving records.
- Found: frontend Vite preview had no `/api` proxy, so `npm run preview` would not support operator API calls. Alpha 1.1 supplies a local-only preview proxy and adds the preview origin to MediaMTX WHEP CORS allowlist.
- Added active/archived site listing and UI restore; a single Add Camera tile also appears on the empty Control Room. Site restore errors are surfaced.
- **Reviewed Alpha 1.1: 50/50 backend tests pass; 74% Python application line coverage.** Frontend source and Vite configuration TypeScript checks pass, using already-available local development dependencies. MediaMTX YAML parse passes. ZIP generation excludes secrets and build artefacts.
- **Not run:** a clean `npm ci && npm run build` against native Linux packages, PostgreSQL database integration/migration/restore, Docker Compose/MediaMTX/WHEP end-to-end, real Mac/browser tests, physical CP Plus feeds across independent networks, soak and security pen-test. Current CI defines clean build checks but no GitHub CI result has been observed.

## Blueprint alignment matrix

| Planned scope | Actual Alpha 1.1 state | Decision |
|---|---|---|
| Local Git/CI baseline | Workflow exists; remote CI not verified | **Partial** |
| Site CRUD and safe archive | Create/edit/archive/restore APIs; archived camera active access fixed; no production tenant RBAC | **Local slice implemented** |
| No seeded camera/site records | `app.bootstrap` creates only a local tenant | **Implemented for fresh install**, previous demo records retained |
| Premium Control Room/UX | Existing dark UI, automatic grid, one Add tile, modal; no full design system/tablet/a11y sign-off | **Partial** |
| Six-step camera onboarding | Single form with local RTMP/RTSP/test; gateway enrollment and codec/trust review missing | **Blocked** |
| Remote customer-site gateway | No gateway agent/enrollment; local MediaMTX only | **Not implemented** |
| Cloud media origin, multi-network WHEP | `WhepPlayer.tsx` restricts `127.0.0.1:8889`; ICE hosts loopback | **Not implemented** |
| Operator/site isolation, revocation | Single dev operator/tenant; per-camera WHEP tickets; no scoped production RBAC | **Blocked** |
| Verified fresh decoded video | Gateway `ready` state only; browser-only watchdog limited | **Not implemented** |
| Actual server viewer counts | UI deliberately shows `—` | **Not implemented** |
| Coverage Evidence Report | Current `/api/coverage` is a readiness snapshot, not interval coverage | **Not implemented** |
| Logs UI | No Logs page or telemetry storage/query API | **Not implemented (P0 minimum)** |
| Metrics UI | No Metrics page or time-series query API | **Not implemented (P0 minimum)** |
| Dashboards UI | No telemetry-based dashboard page | **Not implemented (P0)** |
| Alerts UI + rule engine | No technical alerts, dedup/ack/recovery | **Not implemented (P0)** |
| Server-side camera inventory | Client-side name filter; no backend search/sort/cursor pagination | **Partial** |
| Status transition history | Backend limit/offset + site/camera; no status/time filters or stable cursor | **Partial** |
| Operational audit retention | Camera delete now blocks when monitoring history exists; no immutable audit event service yet | **Partial** |
| Customer cost and two-site validation | Not measured/executed | **Blocked** |

## Remaining actionable risks, in priority order

1. **P0** Build and validate secure gateway enrollment (short-lived single-use credentials, revocation), separate camera-facing local path from global opaque cloud path, and per-site publishing permissions. Never port-forward the legacy `/x` or `/y` unauthenticated RTMP endpoint.
2. **P0** Move from `Demo Warehouse` local tenant and single dev operator to production-grade tenant, site grants and operator identity. Existing `.env` is not a cloud security model. Replace global `kick_all_viewers` logout with selective, server-confirmed session revocation.
3. **P0** Replace localhost-only WebRTC/WHEP assumption with an authorised third-network playback architecture and measured ICE/TURN test.
4. **P0** Collect method-labelled source/frame/relay observations; do not equate MediaMTX `ready` with usable live video. Record bounded sampling gaps as `Unknown`.
5. **P0** Implement functional four observability pages, curated technical alert rules, correlation, redaction/tenant filters, and the on-screen Coverage Evidence Report. The final blueprint now marks minimum Logs/Metrics UI P0; advanced explorer/query/export stays P1.
6. **P0** Complete UI design system, Sites & Gateways as dedicated navigation, true six-step Add Camera, Trust Card, responsive/a11y tests, partial refresh warnings, and production removal/isolation of simulation features. Keep actual camera cards only.
7. **P0** Add CI PostgreSQL service and 0004→0005 integration/restore test, clean frontend build and browser E2E, source/media security negative tests and secret scanning. Existing aggregate coverage 74%; `streaming.py` 42%, `camera_connect.py` 54%.
8. **P1 for Alpha, P0 before Hero demo:** Replace client-only camera inventory filtering and offset-only history with scoped server-side search/sort/time/status filters and cursor/consistent pagination.
9. **P0 before scaling:** Measure gateway CPU, WAN upload, cloud bytes/egress, TURN cost, source codecs and 2-/5-/10-camera capacity. Sign off on budget thresholds.
10. **P0 before production:** Refactor lifecycle background workers into a supervised singleton worker with leases/restart tests, reviewed audit retention and database transactional outbox semantics; the current per-process FastAPI loops must never run as unconstrained multiworkers.

## Source-level notes

- `backend/app/main.py`: Dev-mode tenant, `/api/health` returns OK without checking dependencies, and per-process background workers. Newly reviewed archive guards are not a substitute for production authorization.
- `backend/app/models.py`: Global unique `media_path` cannot represent different `/x` paths at independent sites. Use `(gateway_id,local_path)` plus opaque central relay IDs in the planned schema.
- `frontend/src/WhepPlayer.tsx` + `infrastructure/mediamtx/mediamtx.yml`: localhost/loopback is a deliberate Alpha 1 constraint. Remote viewing is therefore **not** supported.
- `frontend/src/App.tsx`: All-or-nothing `Promise.all` refresh means one failed resource can leave other sections stale; blueprint requires partial section success with explicit staleness.
- `backend/app/health_monitor.py`: Samples MediaMTX readiness, not decoded frame progress; never turn the current response into a historical coverage percentage.
- `security/media_auth.py`: legacy RTMP temporary switch permits unauthenticated publishing for all allowlisted paths; CP Plus physical identity remains unverified even with administrative pairing.
- `backend/alembic/versions/0005_site_lifecycle.py`: SQLite migration replay tested, PostgreSQL migration/backup and duplicate-expression index behavior still need real rehearsal. Downgrade intentionally non-destructive; rollback is restoring matched code + verified DB backup.
- `frontend/vite.config.ts`: preview API proxy is a development/test convenience only, not an internet-facing reverse-proxy security design.

## Release decision

- **Alpha 1.1 local setup:** acceptable for source onboarding, local CRUD, simulated FFmpeg, API/test exploration on localhost, after secret and denial smoke checks.
- **Real CP Plus isolated LAN testing:** temporarily permissible only under the explicit legacy publisher security procedure; do not confuse that with secure remote monitoring.
- **Competition Hero demonstration/customer pilot:** **NO-GO** until secure remote camera path, verified frame freshness, real observability UI/alerts, coverage evidence, operator trust/isolation, two physical sites, browser/media E2E, and cost/fault/restore evidence pass.

This review does **not** raise the previous historical requirements readiness estimate of 34/100. That historical estimate was for an earlier scope. The planned 54 Hero E2E cases remain **specified, not executed**.
