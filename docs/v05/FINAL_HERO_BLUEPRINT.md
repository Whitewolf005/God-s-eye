# GOD'S EYE ASSURANCE
## v0.5 — Final Unified Product, Architecture, UX, Observability & Quality Blueprint

**Baseline date:** 27 November 2026  
**Document status:** Proposed authoritative v0.5 design baseline for staged implementation; **not built or validated**  
**Source baseline:** God's Eye v0.4.1 archive, v0.5 ADR-006, final UI blueprint, consolidated 36-work-package tracker, principal review, 42 QA scenarios, November competitive study, and subsequent competition/observability decisions  
**Release class:** Private, controlled technical-monitoring pilot; not commercial 24/7 guarding  
**Product name:** God's Eye (provisional pending brand clearance)  
**AI:** Deferred to v0.6 or later

---

# 1. Executive decision and competition thesis

**Make God's Eye the control room that knows when it is blind.** The differentiator is *Monitoring Assurance*: a trustworthy account of whether an existing camera is registered, actually sending usable video at the site, able to relay across networks, available to an authorised remote operator, and failing or recovering. Every claim has a method, timestamp and confidence/unknown state. The camera wall is the experience; verifiable monitoring is the value.

The platform is not unique by virtue of a React dashboard, a video gateway or future AI detection. Frigate, Scrypted, MediaMTX and independent open-source video-management examples cover much of that infrastructure. Coram AI and other commercial providers already sell existing-camera monitoring, operational diagnostics and human-verified alarms. Our *hypothesis*, not a proven market moat, is that smaller warehouses and light-industrial facilities will value exceptional compatibility, transparent monitoring evidence, cost control, fast site setup and dependable service support.

**The primary customer for the pilot:** an operator/managed-service team monitoring 1–2 test facilities, expanding to 5–10 compatible cameras. The eventual commercial segment is facilities with 5–25 existing cameras. Customer self-service login is not the pilot model; onboarding is performed by an authorised installer/operator.

**v0.5 customer promise:** From a third network, an authorised operator can see the correct live video from a compatible real camera installed on a separate customer network (through a local gateway where needed); can understand current and historical technical video availability; and can triage technical failures through correlated logs, metrics, alerts and audit history.

**Explicit non-promises in v0.5:** no AI theft, person, restricted-zone or smoke/fire detection; no staffed 24/7 guarding; no emergency dispatch; no cloud recording or evidence clips; no arbitrary camera-brand guarantee; no proof of physical publisher identity from legacy anonymous CP Plus RTMP; no prediction or proof that all security events were seen. Technical coverage is **not** human monitoring coverage.

## 1.1 Hero capabilities (distinct, demonstrable)

1. **Plug-and-play sites and cameras:** guided site enrollment; one `+ Add Camera` tile; no seeded fake customer data; automatic camera cards; compatibility results before save.
2. **Proof of Monitoring Coverage:** separate local source, decoded frame progress, WAN/relay, browser access, gateway trust and active-viewer states; evidence-led coverage history.
3. **A camera Trust & Health Card:** tells an operator *why* the stream is considered usable, last observation, method, codec/fps when measured, identity limitations, suggested remediation.
4. **One-click operational investigation:** camera loss -> correlated event -> relevant metric graph -> safe log query -> actionable technical alert -> documented recovery; never a pretend AI intrusion incident.
5. **Security-visible architecture:** gateway-scoped keys and streams, operator/site permissions, viewer revocation and privacy-safe observability.
6. **Predictable economics:** site-local health collection; bounded cloud media forwarding; explicit storage, network and session cost budgets.

## 1.2 What we learn from competitors, without copying them

| Source/competitor | Lesson | God's Eye decision | Difference we must prove |
|---|---|---|---|
| Frigate NVR | Camera health, local analytics, review | Reuse proven media concepts; no full NVR clone | Technical coverage assurance + remote multi-site service |
| Scrypted NVR / go2rtc | Camera interoperability and browser compatibility | Protocol adapters and rigorous capability tests | Installation simplicity and verified compatibility matrix |
| Real-Time Camera VMS / IBVAP | Camera telemetry, explicit incident/alert workspace | Contextual camera health and action queue | No simulated footage or ungrounded status in operating UI |
| Coram AI | Existing-camera integration, equipment health, human verification | Real gateway/camera health + future verified response | Transparent small-site deployment and evidence of operational availability |
| Spot AI / video analytics | Operational AI/video insights are widely available | AI postponed until source quality is proved | Trust and usable operations before more detections |
| VisionX and Indian remote CCTV services | Pricing tied to service/human coverage | Separate technical software and staffed service pricing | Clear scope, hours, escalation and measurable operations |

**Commercial guardrail:** Never benchmark analytics-only per-camera prices directly against a staffed service without equalising hours, hardware, retention, review responsibility and SLAs.

---

# 2. Locked release scope and delivery priorities

**P0 / must ship in v0.5:** independently networked site gateway -> authenticated private central ingestion -> authorised browser; real site lifecycle; zero-default camera inventory; camera Add wizard; accurate state/coverage model; real refresh and health history; scoped logs and metrics; three to four curated operational alerts; a curated Health Dashboard; operator site-scoped authentication; Git/CI/tests and safe migration; installer runbook.

**P1 / should ship if P0 gates hold:** richer log filters and metric comparisons, camera Trust Card drill-down, evidence-backed coverage export (technical, not footage), accessibility improvements, operator acknowledgements for technical alerts, useful remediation suggestions, cost telemetry. Minimal versions of Trust Card and coverage report are P0 for the hero demo; advanced export/editing is P1.

**P2 / later:** arbitrary user-created dashboard builder and alert rule builder, AI detection and video incident workflows, cloud NVR/recording, face recognition, multi-camera person tracking, mobile app, advanced floorplans, generic integrations marketplace, Kafka/Kubernetes without measured need.

No unsupported camera profile is marked compatible merely because MediaMTX can accept its transport. The first validated matrix is CP Plus CP-P34Q local RTMP/H.264 (previously observed 800×448/15fps), FFmpeg synthetic RTSP for lab, and a second physical CP Plus device once tested. RTSP physical camera compatibility and H.265 browser playback remain unproven until tests.

---

# 3. Target reference architecture

```mermaid
flowchart TB
  subgraph SA[Customer site A - private camera LAN]
    CA[CP Plus / RTSP camera] --> EA[Edge MediaMTX]
    EA --> GA[Enrolled gateway agent]
    EA --> HA[Local frame/codec sampler]
    GA --> QA[Durable health-event outbox]
  end
  subgraph SB[Customer site B - separate LAN]
    CB[Other compatible camera] --> EB[Edge MediaMTX + agent + sampler]
  end
  GA -- Encrypted private overlay + scoped publisher credential --> CM[Central MediaMTX / AWS]
  EB -- Encrypted private overlay + scoped publisher credential --> CM
  GA -- Signed heartbeat + filtered telemetry --> API[FastAPI control plane]
  EB -- Signed heartbeat + filtered telemetry --> API
  API <--> PG[(PostgreSQL: sites, cameras, policy, events, audit)]
  CM <--> AUTH[Media authorisation / session registry]
  API <--> AUTH
  API --> COL[OpenTelemetry Collector: filter and redact]
  CM --> COL
  COL --> MET[Metrics store / Prometheus-compatible]
  COL --> LOG[Log store / Loki-compatible]
  MET --> AL[Rule evaluator + Alertmanager]
  AL --> API
  API --> BFF[Scoped operator APIs / query proxy]
  LOG --> BFF
  MET --> BFF
  CM -- WHEP/WebRTC; ICE/TURN verified --> OP[Operator browser - network C]
  BFF --> OP
```

### 3.1 Trust boundaries and requirements

**Site LAN boundary:** the CP Plus RTMP camera may be an unauthenticated publisher; site gateway must limit listener exposure to isolated approved networks/firewall policies and the operator UI must mark *publisher identity unverified*. A site gateway identity is not proof of the physical camera's identity.

**Edge-to-cloud boundary:** Tailscale private networking is the selected *pilot transport* with explicit narrow grants; a separate site/gateway identity and central per-camera publish permission are mandatory. Never allow anonymous internet-facing RTMP or an unrestricted overlay. No customer router port forwarding. For eventual public product delivery, reassess managed VPN or mTLS relay economics and supportability independently.

**Cloud boundary:** MediaMTX origin, PostgreSQL and management/admin API are private; media publishing is scoped to opaque globally unique stream IDs, never just local path `/x`; operator viewing needs short-lived camera-scoped permission + authoritative revocation. Media ACLs and API tenancy must agree.

**Browser boundary:** remote WHEP uses HTTPS, correctly advertised ICE candidates, realistic TURN/TCP fallback if required, browser negotiation tests and bounded viewer sessions. The current local `127.0.0.1` WHEP URLs cannot be promoted directly.

**Worker boundary:** health/reconciliation/alert processing must not start independently in every FastAPI worker. Use a single instance or lease-based process with idempotent events and crash recovery; no Kafka needed for the pilot.

**Telemetry boundary:** signed/identified site observations, schema validation, bounded rate/cardinality, spool during outages, backpressure, security redaction **before egress**, and server-set receipt time; stale or out-of-order observations never turn a source healthy without verification.

### 3.2 Initial packaging and operations

- `edge/`: installable site gateway profile (Linux mini-PC or suitable device), MediaMTX, gateway agent, health sampler, safe local config, on-disk bounded event queue, signed release, secure upgrade/rollback, local diagnostics.
- `central/`: AWS pilot Compose deployment, MediaMTX origin, FastAPI + auth, PostgreSQL, telemetry services, alerting, Tailscale grants and backup scripts; immutable deploy versions and health probes.
- `frontend/`: React+TypeScript modular UI, typed API client, camera player with secure session lifecycle.
- `tests/`: real PostgreSQL, MediaMTX, browser WebRTC and failure-injection harness.
- `docs/`: approved ADRs, supported camera matrix, onboarding, known limitations, privacy, operations, release evidence.

Pin dependencies and container digests, limit cloud and gateway resource budgets, and add supported agent/central version compatibility checks. Keep the control plane and media plane separate for scaling and failure isolation.

---

# 4. Product experience: final information architecture and layout

## 4.1 Navigation

```text
GOD'S EYE                     [Site: All authorised sites] [System state] [Operator]
OPERATIONS
  Control Room
  Sites & Gateways
  Cameras
  Coverage & Activity
OBSERVABILITY
  Logs
  Metrics
  Dashboards
  Alerts
ADMINISTRATION
  Settings & Security
```

There is no active AI incident navigation in production v0.5. Synthetic feeds/tests reside in an explicitly marked developer-only Simulation Lab, not the operational queue.

## 4.2 Control Room — first impression / hero screen

- Large, clear live camera area with automatic card layout based on *registered* cameras only; opt-in video sessions, no aggressive auto-start of all feeds.
- Top strip: registered, source connected, fresh frames, relay available, active viewers, active technical alerts. Each metric is from a scoped API snapshot with `as_of` and `observation_method`; unavailable values show `—` / Unknown, never zero by assumption.
- Left: site selector and monitored sites; central: video wall / focus mode; right: **Operator Attention** with real camera/gateway health alerts and actionable drill-down.
- Click any camera for a Trust & Health Card explaining source connectivity, actual frame sample, relay, viewer state, measured codec/resolution/fps, last timestamps, identity status and suggested action.
- Distinguish `enabled for monitoring`, `video usable at edge`, `remote relay ready`, `browser watching`, and `staffed monitoring` (not supported). An offline real camera stays visible, not replaced by demo footage.

## 4.3 Sites & Gateways

- `+ Add Site` -> real name/timezone/description -> site created empty.
- `Enroll gateway` -> one-use short-lived enrollment token presented to installer, edge proves identity, gets least-privileged service credential, confirms reachable camera network and route to private origin; require expiry/replay protection, rotate/revoke/replacement.
- Site edit, archive and restricted delete: site archiving must revoke media access and preserve audit data, not cascade-delete evidence.
- Gateway state explicitly shows enrolled, disconnected, source degraded, relay down, revoked and *last heartbeat*.
- Site-side hardware requirement and network preflight are shown **before** camera registration; no magical cloud access to isolated LANs.

## 4.4 Cameras

```text
Cameras                                   [Site ▾] [+ Site] [Refresh] [As of: --]
Registered: —  Source online: —  Frames fresh: —  Relay: —  Viewers: —  Unknown: —

[Camera A (if registered)]  [Camera B (if registered)]  [+ Add Camera]
[True video / offline]      [True status]               [Open drawer]
[View] [Details]            [View] [Details]            [One tile only]

Inventory   [Search] [Site] [Protocol] [Health] [Trust] [Sort] [Rows/page]
Camera | Site | Source | Frame | Relay | Trust | Viewers | Last seen | Actions

History     [Site] [Camera] [Status transition] [Time range] [10/25/50]
Occurred at | Camera | Previous -> Current | Evidence / reason | Origin
```

- **Zero sites:** only Create Site empty state. **Zero cameras at selected site:** informative empty state and one + Add tile. **One registered camera:** one actual camera plus one Add tile. No extra cards, fake 2-up/4-up controls or seeded Warehouse A.
- `+ Add Camera` opens an accessible six-step drawer: site/gateway -> protocol -> camera data -> actual connectivity+codec test -> pairing/trust review -> idempotent save. Forms and draft states survive retry. Unsupported codec/profile is an honest blocker with explanation.
- Camera Details tabs: Live, Health, Connection, History, Security & Audit; all backed by scoped APIs.
- `Refresh` retrieves site, camera, telemetry, viewer and event data, handles partial failures, marks stale sections and provides latest completed observation time; `GET` must not mutate media configuration.
- Inventory and history have server-side filters, stable cursor pagination, explicit counts, sorting, redacted export.

## 4.5 Coverage & Activity

- Camera and site timeline with local source usable/unusable/unknown, relay available/idle/down, browser viewing sessions and technical alert transitions.
- **Coverage Evidence Report (P0 on-screen)**: for a defined site, service period and site timezone, show eligible, usable, unavailable and unknown intervals (with reconciled totals), locally observed video and remote delivery separately, sampling method, observation timestamps, recorded outages, recovery times and acknowledged technical events.
- Two explicit measures: **Local video evidence availability** and **Remote delivery availability**. A third “human monitoring” statistic must **not** appear in v0.5.
- Downloadable CSV or PDF report (P1) includes definitions, timestamps, sample interval, confidence qualifiers, gaps and immutable event IDs; never claims a security event could not have occurred.

## 4.6 Observability — Logs / Metrics / Dashboards / Alerts

**Logs Explorer (P0 basic page; P1 advanced exploration):** timestamped structured events, severity, site/gateway/camera, correlation_id, component, query/filter, bounded time range, server pagination, deep links from a camera/alert. Only allowlisted fields; raw secrets and camera source URLs excluded. Prefer a purpose-built log backend behind a site-scoped API, not arbitrary direct browser access.

**Metrics Explorer (P0 basic page; P1 advanced exploration):** actual sampled values with as-of and unit labels. Key series: gateway heartbeat age, connected publisher presence, decoded frame progress age, sampled FPS, available bitrate, relay connection/up time, stream reconnects, gateway CPU/RAM/disk/network, backend request latency, WHEP viewer sessions, operational alert delay, bytes forwarded. Values may be unavailable when a sampler cannot measure them.

**Dashboards (P0 curated):** a default `Camera & Gateway Health` dashboard with a real source/relay/freshness timeline, gateway resources, current technical alerts and filter-to-camera drill-down. `Site Reliability Overview` can be a second curated dashboard (P1). **Custom drag/drop dashboard builder is P2**.

**Alerts (P0 essential):** four curated technical rules initially: (1) camera source unavailable, (2) camera frames stale/verification missing, (3) site gateway heartbeat missing, (4) central relay failure. Explicit `unknown` evaluation on telemetry gaps, recovery hysteresis, grouping/dedup, suppression during approved maintenance and operator ack/resolution audit. A few additional high-impact signals like sustained resource saturation and repeated auth denial may follow as P1. No AI intrusion alerts until later release.

**Alert workflow:** real camera outage -> health observation -> evaluation -> Alertmanager-style grouping/routing -> alert record -> operator action -> logs/metrics/time-correlated evidence -> recovery. Alert delivery failure must itself be observable. Acknowledging an alert is not the same as restoring video.

### 4.7 Visual design system and UX standards

- Keep original navy/blue branding, improve spacing, typography and hierarchy, reduce decorative badges and borders. Operational colours: green only for evidenced healthy, amber for degraded, red for verified unavailable, grey for unknown/disabled; labels plus colour for accessibility.
- One layout system and shared components for cards, tables, dialogs/drawers, `Add` tile, health chips, charts, empty states and contextual error/help messages.
- Desktop-first with usable tablet layouts; full keyboard traversal and screen-reader labels; confirm destructive actions and provide safe archive/undo where possible.
- Every visible UI action has a real backend effect or is disabled with a reason. No inert refresh button, placeholder health value or fake success toast.
- Competition/demo environment can have real enrolled test cameras; clearly labelled simulation is isolated and never shown as customer footage.

---

# 5. Domain model and API contracts

## 5.1 Minimum domain entities

`Tenant`, `Site`, `Gateway`, `GatewayCredential`, `GatewayEnrollment`, `Camera`, `CameraSource`, `SourceBinding`, `RelayBinding`, `Operator`, `OperatorSiteGrant`, `OperatorSession`, `ViewerSession`, `HealthObservation`, `StatusEvent`, `OperationalAlertRule`, `OperationalAlert`, `AlertAcknowledgement`, `AuditEvent`, `TelemetryQueryAudit`, `ReportJob`.

Use globally opaque primary IDs and explicit tenant/site foreign keys. Uniqueness: `(gateway_id, local_path)` and global central opaque relay ID. Archived data retains audit identities. Encrypt sensitive connection settings at rest. TTL and retention are declared. Add tenant filters at the query layer and in media auth; test intentional cross-site ID substitution. Avoid promising PostgreSQL RLS before it is actually implemented and tested.

## 5.2 API family (proposed contract, not implemented)

| Surface | Representative routes | Proof |
|---|---|---|
| Site | `/api/v1/sites`, `/api/v1/sites/{siteId}` | Real create/edit/archive, scoped listing |
| Gateway | `/api/v1/sites/{id}/gateways/enroll`, `/api/v1/gateways/{id}/revoke` | One-use enrollment, revocation, version status |
| Camera | `/api/v1/cameras`, `/api/v1/cameras/{id}`, `/api/v1/cameras/{id}/test` | Idempotent registration, safe source test |
| Playback | `/api/v1/cameras/{id}/viewing-sessions` | Scoped grant, server-confirmed presence, selective termination |
| Health | `/api/v1/sites/{id}/health`, `/api/v1/cameras/{id}/health`, `/api/v1/health/events` | Timestamped truth, cursor pagination |
| Telemetry | `/api/v1/observability/logs`, `/metrics/query`, `/dashboards` | Server-enforced tenant/site scoping, bounded queries |
| Alerts | `/api/v1/alerts`, `/api/v1/alerts/{id}/acknowledge`, `/api/v1/alerts/rules` | Evaluation evidence and action audit |
| Reports | `/api/v1/coverage/reports` | Denominator/window documented; versioned report |
| Runtime | `/health/live`, `/health/ready`, `/api/v1/system/status` | Liveness distinct from readiness and media health |

All versioned APIs have documented auth scopes, pagination, idempotency, error codes and OpenAPI-generated client types. No raw RTSP password, token or unauthorised stream path in standard camera inventory payloads.

---

# 6. Monitoring truth and evidence rules

| UI metric | Authoritative data source | Invalid inference to avoid | Unknown policy |
|---|---|---|---|
| Registered cameras | Nonarchived DB camera records | Counting an Add tile | Never fake records |
| Enabled | Camera desired state | Treating enabled as online | Config state separately |
| Source connected | Edge recently observed accepted source | Treating connected as fresh video | TTL expiry -> Unknown |
| Video usable | Valid decoder/frame progress sample, with stated method | Treating path ready as usable | Unmeasured or stale; static scene != automatically frozen |
| Relay connected | Central accepted authenticated relay | Assuming operator can view | Idle/down/unknown states distinct |
| Remote view available | Remote health probe or verified WebRTC session | Equating relay connected to WHEP working | Unmeasured if no remote check |
| Viewing now | Authoritative WHEP session registry | Counting enabled cards or clicks | Stale sessions expire / reconcile |
| Gateway trust | Verified enrolled credential + site grant | Claiming RTMP camera manufacturer identity | Legacy publisher unverified badge |
| Technical alert | Actual rule evaluation + event | Claiming security intrusion | Unknown when evidence missing |
| Coverage report | Defined eligible service interval + sample evidence | Claiming human watch 24/7 | Expose unknown minutes separately |

**Measurement contract:** In each eligible interval, evidence is `usable`, `unusable`, or `unknown`. Report `(usable minutes / eligible minutes)` *and* `(unknown minutes / eligible minutes)`; never silently drop unknown minutes from the denominator or silently count them healthy. Remote delivery is measured separately and only when the agreed forwarding policy expects it. Include observation sampling period, source method, server receipt time and any clock skew. Exact sampling/TTL thresholds are test-tuned ADR values, not fabricated facts.

---

# 7. Observability implementation decisions

**OpenTelemetry-compatible telemetry collector** for correlated structured logs, metrics and API traces; use vendor-neutral OTLP where practical. Collector configuration must allowlist/redact sensitive attributes before exporting, because the collector cannot infer customer sensitivity automatically. Never collect video frames into generic logs or traces.

**Pilot backend choice:** a private Prometheus-compatible time-series store with Alertmanager-style alert routing, plus bounded Loki-compatible structured log storage behind API-enforced tenant scope. The pilot may use Prometheus + Loki + Alertmanager if memory, cost and maintainability budgets pass; otherwise use a single managed compatible backend. Database remains the durable record of camera/site identities, operational transitions, alert acknowledgements and audit—not a high-volume arbitrary logs database.

- **Safe metric dimensions**: service, tenant_id (bounded), site_id, gateway_id, camera_id (bounded inventory) and state. Do not label raw camera IP, token, RTSP URL, changing session UUID or unbounded exception text.
- **Trace/correlation**: `correlation_id`, `observation_id`, `gateway_id`, `camera_id`, source component, generated_at/received_at, schema version. Reject false origin and duplicate/out-of-order events.
- **Retention**: define per-class (operational logs, health events, technical metrics, audit, viewer session), with access control, encrypted storage, deletion and backup retention. Default no video footage retention.
- **Alert safeguards**: repeated faults dedup; bounded firing/recovery windows; routing ownership; maintenance suppression; rate limits; alert-state drift reconciled after processor restart.
- **Cost controls**: cardinality and ingest limits, queries bounded by site/time, log payload size limit, downsampling, aggregation and budget warnings. Query history logged without leaking sensitive filters.

Relevant official capabilities: MediaMTX forwarding and metrics, OpenTelemetry Collector sensitive-data handling, Prometheus alert evaluation and Alertmanager grouping, and Tailscale grants. These are available platform functions, **not evidence** God's Eye has implemented them.

---

# 8. Implementation plan and decision gates

The existing reconciled **36 work packages (C01–C36)** remain the source baseline; do not discard their original 58 issue traceability. Add the following **v0.5 scope deltas** as dependent work, not as unrelated feature experiments:

| Addendum | Gate | Priority | Work item | Acceptance evidence |
|---|---|---|---|---|
| H01 | G0 | P0 | Competition-value outcome and first 60-second demo criteria | Customer problem and demo scoring signed off |
| H02 | G0 | P0 | Observability ADR: data model, backend, sampling, privacy, costs | Architecture decision with failure and cost test |
| H03 | G3/G4 | P0 | Edge/gateway OTel-safe instrumentation and central telemetry pipeline | Real cross-network logs and metrics with sensitive-data tests |
| H04 | G4 | P0 | Authoritative four-rule operational alert engine | Real outages fire, dedup, clear and record review safely |
| H05 | G4/G5 | P0 | Monitoring Assurance model and camera Trust & Health Card | Real method/timestamps; unknown and identity warning correct |
| H06 | G5 | P0 | Premium operator design system and Control Room hero UX | No fake counts/cards; Playwright + guided user test |
| H07 | G5 | P0 | Curated Camera & Gateway Health Dashboard | Every chart backed by timestamped stored series |
| H08 | G5 | P0 functional minimum / P1 advanced | Logs Explorer and Metrics Explorer | Scoped real data, time/site filters, visible error/unknown states, alert drill-down; advanced query/export later |
| H09 | G5/G6 | P0 on-screen / P1 export | Coverage Evidence Report and optional customer-facing export | Explicit eligible, usable, unusable and unknown intervals, local-vs-remote source evidence, UTC and site timezone, report method; export later |
| H10 | G6/G7 | P0 | End-to-end observability privacy, alert and UX verification | Redaction, tenant isolation, outage->alert->resolution end-to-end |

**Recommended work order:**

- **Stage A — Architecture freeze / Git:** ADR-007..011 plus observability ADR; private Git baseline; CI and migration plan. Freeze human-facing service promise and metric definitions.
- **Stage B — Real remote vertical slice:** enroll site gateway and stream one *physical* camera across site A -> AWS -> operator on network C. Measure first frame/bitrate/secure publishing; no UI claim substitutes for this.
- **Stage C — Data truth and instrumentation:** site identity, frame sampler, immutable status events, gateway telemetry, scoped log/metrics path, accurate stale states, four technical alert rules.
- **Stage D — Premium UI in parallel:** modular React design system, Control Room, Site & Gateway and Cameras onboarding, Trust Card, curated dashboard, logs/metrics deep links, accessible responses.
- **Stage E — Two-site proof and customer handover:** second physical source on distinct site B, negative security tests, loss and recovery, consistency, alert correctness, cost profile, gateway install guide, coverage report.
- **Stage F — Sign-off:** all updated stop-ship and E2E gates pass; safe migration/rollback, security scan, sustained load, production-vs-lab separation.

**Critical dependency rule:** site APIs and telemetry truth contracts precede UI data rendering. UI design/prototyping can begin immediately; correctness sign-off waits for real API/network evidence.

---

# 9. Hero demonstration and customer journey

### First 60 seconds — credible product introduction, not a timed failure test

1. **0–10 s:** Open the polished Control Room with genuine connected feeds and observation timestamps.
2. **10–20 s:** Select a site and focus a second real stream.
3. **20–35 s:** Open a Camera Trust Card, distinguishing connection from decoded-frame health and relay state.
4. **35–45 s:** Open the default health dashboard and show an actual, recorded technical metric.
5. **45–60 s:** Show an existing, genuine observation timeline or report with its source and sampling method.

**Separate live fault demonstration (duration measured, not promised):** disconnect Camera A, observe actual gateway/frame/relay state and alert evaluation, investigate scoped logs and metrics, restore the camera, confirm recovery, and open the on-screen Coverage Evidence Report. Record elapsed times; do not simulate or accelerate events to satisfy a 60-second script.

### Full judge/customer demonstration

A new installer creates Site C, enrolls a gateway, adds a supported camera through the Add tile, verifies source/codec and remote viewing, then investigates an intentionally induced network outage via health charts, alerts and correlated logs. No developer-only `PAIR x`, YAML edits, raw credentials, or hand-editing database entries in the main user journey. Network-hardware prerequisites are explicit, and special CP Plus manual RTMP setup is guided rather than hidden.

**Product success measures:** task completion time and error rate for a first-time installer; operator time to identify cause/next action; observed outage alert p95; false healthy rate; verified media availability; cross-site isolation tests; bandwidth and cloud transfer per camera; customer willingness to pay for this concrete technical assurance product.

---

# 10. Quality gates, scorecard and evidence

## 10.1 Current measured baseline (do not inflate)

| Indicator | Value | Meaning |
|---|---|---|
| v0.4.1 backend tests | 43/43 passed in prior review | Existing suite only; not remote-stack validation |
| Python application line coverage | 72% previously measured | Test execution metric, not software safety |
| `streaming.py` coverage | 42% previously measured | High-priority low-coverage area |
| `camera_connect.py` coverage | 54% previously measured | High-priority low-coverage area |
| Existing requirements readiness estimate | 34/100 against previous v0.5 scope | **Not recalculated** for enlarged observability/hero scope |
| Architecture confidence | 3/5 qualitative | Feasible direction; actual cross-network proof missing |
| Two-site, three-network physical E2E | Not performed | Release blocker |
| New hero/observability UI | Blueprint only | Not implemented |

**Do not quote an overall quality percentage from the blueprint itself.** Revised scope increases obligations; scores only change on test evidence. The existing 34/100 should be labelled *historical pre-observability scope estimate* until the updated requirements matrix is formally weighted.

## 10.2 Proposed verifiable targets (not current results)

| Dimension | Pilot acceptance goal |
|---|---|
| Customer deployment | 2 physical CP Plus sources at separate site networks; cloud AWS independent; operator third network |
| Media privacy | No unauthorised publish/read/metadata across tenant/site/gateway and audit/log/metric surfaces |
| Freshness | Distinct connected/decoded/relay/viewing states; false healthy never accepted in fault tests |
| Camera outage alert | <=30 s p95 under specified test network and sampler schedule, tune based on evidence |
| Stale-frame classification | <=60 s under defined conditions; explicit Unknown where signal cannot be measured |
| WAN recovery | <=2 min p95 after return under pilot conditions; retry without wrong-site stream |
| WHEP first frame | <8 s p95 where network and supported codec make target feasible |
| Installer onboarding | <=10 min after supported gateway and network are ready (pilot UX target) |
| UX | 100% critical flows exercised, accessible forms, no fabricated data, no inert controls |
| QA automated | Python >=85% aggregate line coverage target; media/security modules >=90% target plus real integration |
| Stability | 72h pilot soak targeted, with resource, alert, bytes and recovery evidence; initial 30–60m smoke first |
| Observability | All 4 baseline rules tested end-to-end; 0 unredacted secret exposures; confirmed log/metric query isolation |
| Business/cost | Measure per-camera uplink, central data transfer/storage/egress, gateway BOM and support effort |
| Release security | Zero unresolved Critical/High customer-delivery/security blockers; 100% applicable stop-ship gates pass |

Latency targets are goals to test—not service-level guarantees. 72h soak is appropriate as an aspiration but cannot replace fault injection and negative security tests.

## 10.3 Additional observability and hero E2E cases

The earlier review specifies 42 scenarios. Append twelve new **proposed** cases and retain all old references:

| ID | New verification | Pass criteria |
|---|---|---|
| HX-01 | Log redaction after RTSP auth failure | No secrets/RTSP URL/private credentials in collector, backend or UI |
| HX-02 | Metric label cardinality and privacy | No unbounded labels, raw IPs or tokens |
| HX-03 | Cross-site telemetry query | Unauthorised site logs, charts, events and exports unavailable |
| HX-04 | Source outage to alert | Actual failure changes metrics, fires one grouped alert, records evidence |
| HX-05 | Alert recover/ack | Resolution and acknowledgment independent; no false recovery |
| HX-06 | Lost telemetry / unknown | Missing sampler/collector never renders `healthy` or zero by assumption |
| HX-07 | Gateway WAN outage and outbox replay | Ordered, idempotent, timestamped recovery without duplicate alerts |
| HX-08 | Alert rule engine restart | State reconciled, duplicates suppressed, unresolved alert survives |
| HX-09 | Drill-down fidelity | Alert -> chart -> filtered logs -> camera preserves scoped identity/time |
| HX-10 | Dashboard truth / refresh | All widgets actual API-backed; failure/partial data labelled stale |
| HX-11 | Coverage report arithmetic | Eligible/usable/unusable/unknown minutes reconcile, timezone and DST correct |
| HX-12 | Competition full live demonstration | No simulated data, two independent cameras, real outage and measured recovery |

Total **planned** E2E catalogue after acceptance: 42 existing + 12 addendum = **54 specified cases**, not 54 passing tests.

### Required quality evidence per release candidate

A test result must include: ID, commit SHA, build artifact digest, environment/topology, gateway and camera models, browser OS, UTC start/end, actual observations, redacted logs, PASS/FAIL/NOT-RUN, defect link, and reviewer. Reports should not embed customer footage or raw secrets. The scorecard should separate **requirements evidence coverage**, code coverage, security findings, UX task completion, reliability performance, and cost budgets.

**Stop-ship triggers regardless of numeric score:** wrong customer feed; unauthorised video access; cloud anonymous publisher; falsely healthy camera after absent evidence; unrestoreable database migration; leakage of camera secrets; mislabelled simulated footage; unsupported/no gateway site presented as plug-and-play; nonfunctional cross-network browser playback; unexplained uncontrolled streaming costs.

---

# 11. Git, release process and quality accountability

Establish a private GitHub monorepo now. Keep `.env`, passwords, videos, SQLite/PG dumps, uploaded ZIPs, device IP lists, private configs, user sessions, runtime logs and telemetry exports out of source control. Stage reviewed source paths explicitly; run local Gitleaks/equivalent, inspect staged diff and enforce secret detection in CI. If anything leaked, rotate and clean history properly. Do not commit source ZIP as one binary blob.

**Branch & review:** protect `main`, require PR template with linked requirement, threat impacts, migration, API compatibility, tests and screenshot of new UI; designate separate code and QA review roles as team capacity permits. Add source threat model, ADR acceptance, camera-compatibility support matrix and release evidence artifact.

**CI**: Python lint/type checks/unit/security tests; real PostgreSQL migration/restore and concurrent uniqueness; full `npm ci && npm run build` with component and Playwright E2E; MediaMTX real auth publish/read tests; OpenTelemetry/metrics/logging sanitisation tests; dependency and container scans, SBOM and pinned image digests; API contract checks; negative site/camera auth; deployment config and Tailscale access policy tests.

**Release ladder:** `v0.5.0-alpha` for architecture/one-camera remote slice; `beta` for two camera sites and core UX; `rc` for 54 E2E and 72h soak/restore; `v0.5.0` only after mandatory gates. Local deployment candidate and a production-commercial service remain different labels. No promised release dates without measured capacity.

---

# 12. Final ownership and launch decision

| Role | Must sign off |
|---|---|
| Product/customer delivery | Pilot promise, gateway prerequisite, privacy/consent, support ownership and actual usefulness |
| Principal/architect | Trust boundaries, remote topology, ADRs, source-state truth, data flows and resource-cost assumptions |
| Backend/security | Tenant/site scoping, enrollment/revoke, per-stream auth, migrations, data retention |
| Edge/media | Physical gateway installer, recovery, codecs, frame sampler, relay, browser ICE compatibility |
| Frontend/UX | Real source UI, no fake card/count, site/camera journeys, accessibility, component tests |
| SRE/observability | Logs/metrics pipeline, health sampling, alerts, dashboard integrity, on-call runbooks |
| QA/release | 54 applicable scenario results, fault injection, long run, recoverability, negative security and evidence |

### Final engineering approval

- **APPROVE FOR STAGED DEVELOPMENT:** v0.5 God's Eye Assurance architecture, premium UX direction, observability foundation, remote gateway transport and progressive QA gates.
- **NOT APPROVED:** customer/security release claims; AI/security incident alerts; staffed monitoring; generic camera support; cloud recording; deployment without genuine site-network and browser evidence.
- **FIRST PROOF REQUIRED:** one physical camera on a remote site gateway -> authenticated AWS origin -> authorised browser on a third network, with correct stream identity. UI components may be prototyped in parallel, but no fake deployment success may substitute.
- **SIGNATURE DEMO:** two physical cameras on independent sites -> one fails -> technical alert + log/metric investigation -> recovery -> coverage report.

---

# 13. Reference and research provenance

**Primary project sources read (existing artifacts):**
1. `gods-eye-v0.5-final-release-blueprint.md` — locked v0.5 architecture, status semantics, 36 work packages and QA status.
2. `gods-eye-v0.5-review/product/FINAL-UI-BLUEPRINT.md` — camera/site UX, idempotent onboarding, activity history and live state definitions.
3. `gods-eye-v05-principal-review/PRINCIPAL_ENGINEERING_REVIEW.md` — customer/hardware prerequisites, identity, worker lifecycle and stop-ship issues.
4. `gods-eye-v05-principal-review/REQUIRED_DECISIONS_AND_EXIT_GATES.md` — twelve pilot decisions, identity, transport and sign-off requirements.
5. `gods-eye-v0.5-unified-master-plan.xlsx` — 36 reconciled packages mapping 58 earlier findings, 42 QA scenarios, 18 risks and 17 prior release gates.
6. `gods-eye-market-competitive-study-2026-11-23.md` — Frigate, Scrypted, VMS, Coram and other market positioning research.
7. `gods-eye-v0.4.1-source.zip` — backend/frontend/gateway development baseline; **no v0.5 implementation in this blueprint**.

**Official capability references (design feasibility, not evidence of God's Eye implementation):**
- MediaMTX configuration, forwarding, auth and metrics: https://mediamtx.org/docs/references/configuration-file ; https://mediamtx.org/docs/features/forward ; https://mediamtx.org/docs/features/authentication
- Tailscale explicit access grants: https://tailscale.com/docs/features/access-control/grants
- OpenTelemetry sensitive-data handling: https://opentelemetry.io/docs/security/handling-sensitive-data/
- Prometheus Alertmanager: https://prometheus.io/docs/alerting/latest/alertmanager/
- Coram verified video alarms: https://www.coram.ai/news/coram-launches-video-alarms-extending-after-hours-protection-to-cameras-customers-already-own
- Frigate NVR: https://github.com/blakeblackshear/frigate
- Scrypted NVR: https://docs.scrypted.app/scrypted-nvr/

**Status of claims:** All proposed components, pages, telemetry, alerts, cost optimisations, UX targets and remote-site features require implementation and tests. No new source code or live camera validation was produced for this blueprint. The confidence and quality numbers in this document are explicitly historical, proposed or judgment-based.
