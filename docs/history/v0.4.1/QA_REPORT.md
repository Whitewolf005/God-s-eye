# v0.4.1 — Remediation QA report

**Release disposition: DEVELOPMENT CANDIDATE. No full physical end-to-end production sign-off.**

Source: the user-uploaded v0.3.1 project with the previously generated v0.4.0 candidate changes, remediated against the independent QA findings (GE-QA-001…014).

## Confirmed automated validation

| Check | Result | Evidence / qualification |
|---|---|---|
| Existing and expanded FastAPI/SQLAlchemy regression suite | **43/43 passed** | Tests use SQLite, FastAPI TestClient and isolated mock MediaMTX HTTP endpoints |
| HTTP media-auth helper | **Passed** | Actual ephemeral localhost HTTP server challenged/accepted scoped tickets, denied anonymous access and replay across WebRTC connection IDs |
| Scoped revocation | **Passed in isolated tests** | Disabled camera and server-side logout invalidate unused tickets before original 45-second expiry |
| Duplicate source ownership | **Passed** | Database-level partial unique index rejects duplicate path; checks support existing-data migration |
| Gateway cleanup retry | **Passed in isolated tests** | Deferred cleanup recorded and later reconciled when mocked gateway recovers |
| RTSP restart source reconciliation | **Passed in isolated tests** | Mocks confirm missing configuration is restored; actual MediaMTX restart still pending |
| Database upgrade from populated v0.4-style schema | **Passed with SQLite** | Original v0.4 migration created DB, one existing camera preserved through new `0004` migration |
| Fresh migration | **Passed with SQLite** | `alembic upgrade head`, `alembic current`: `0004` |
| Frontend TypeScript compilation | **Passed** | `node node_modules/typescript/bin/tsc -b`, using available existing dependencies |
| Frontend clean install & production bundle | **Not verified** | `npm ci` timed out here; run `npm ci && npm run build` on Mac |
| Docker Compose and MediaMTX runtime | **Not verified** | No Docker daemon in this environment |
| CP Plus two-camera RTMP / authenticated browser WebRTC | **Not verified** | Physical cameras and Mac LAN unavailable here |
| PostgreSQL upgrade and recovery | **Not verified** | Only SQLite exercised; back up and test real PostgreSQL on Mac |
| Production penetration test / dependency CVE scan / soak test | **Not performed** | Never infer absence of vulnerabilities from passing unit tests |

## Independent QA findings disposition

| ID | Initial risk | Remediation | Status |
|---|---|---|---|
| GE-QA-001 | Old ticket accepted after camera disable | Versioned tickets + signed revocation policy in sidecar | Fixed for **new** session admission; existing-session kick remains gateway-dependent |
| GE-QA-002 | Duplicate physical path in concurrent transactions | Database-enforced globally unique partial path index + 409 response | Fixed in code; PostgreSQL concurrency still to be tested |
| GE-QA-003 | Unauthenticated CP Plus RTMP publishing | Deny-by-default flag, explicit lab-only warnings | **Open production blocker**; physical publisher identity cannot be verified |
| GE-QA-004 | Playback ticket replay | One-use token by connection identity, same-ID gateway recheck allowed | Fixed in sidecar tests; actual WHEP handshake pending |
| GE-QA-005 | Local logout doesn't revoke server token | Durable operator sessions + backend logout + gateway policy updates | Fixed for new API/media admissions; existing sessions gateway-dependent |
| GE-QA-006 | `ffprobe` process argv includes RTSP credentials | Test RTSP by temporary authenticated MediaMTX path instead | Mitigated; protected gateway runtime config still contains credentials |
| GE-QA-007 | Camera IP/username retained in DB | Distributable ZIP strips configs/secret files, docs clarify residual storage | Open data-retention/purge policy |
| GE-QA-008 | Disabled camera still counted as online | Effective enabled/status at API read time | Fixed |
| GE-QA-009 | RTSP paths vanish across gateway restart | Periodic idempotent RTSP path reconciler | Fixed in code; actual gateway runtime test pending |
| GE-QA-010 | Gateway ready mistaken for actual fresh video | Client-side frame-stall watchdog; readiness labels clarified | Partially mitigated; full server-side frame freshness open |
| GE-QA-011 | Silent failures during gateway cleanup | Cleanup return-status validation, visible pending flag and retry | Fixed for observability/retry; no hard guarantee if gateway unavailable |
| GE-QA-012 | Two-player limit only in browser | Retained conservative client cap | **Open:** server-side/global limits pending |
| GE-QA-013 | Risk docs omitted `/y` | Explicit both paths in security/upgrade docs | Fixed |
| GE-QA-014 | Mac + browser + physical acceptance missing | Detailed `MAC_ACCEPTANCE.md` and release gates | Pending hardware integration |

## Quality assessment (provisional)

The new suite materially raises **test coverage confidence**, **authorization correctness**, **database integrity** and **operator error visibility** from the previous v0.4 candidate. It does **not** justify a numeric production-security score or claims of vulnerability-free status. The local deployment remains a candidate because anonymous publisher identity and real-hardware E2E testing are unresolved. We will only promote a stable baseline after actual Mac validation and independent security review.
