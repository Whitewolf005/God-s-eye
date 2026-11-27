# Changelog

## v0.5.0-alpha.1.1 — Independent audit hardening (2026-11-27)

- Fix active camera inventory and access after site archival; archived sites can be restored from UI, with disabled cameras preserved.
- Protect recorded camera-health history against accidental cascade deletion.
- Add Control Room Add Camera tile and local production-preview API proxy.
- Reconcile P0 minimum Logs/Metrics pages and Coverage Evidence Report in the embedded Hero Blueprint.
- Add reviewed macOS setup guide, audit report, and two regression tests; **50/50 backend tests pass; 74% Python app line coverage measured; frontend TypeScript checks pass**.
- Clean native frontend production build, PostgreSQL migration/restore and physical media E2E remain **not verified**. This is not production-ready.

## v0.5.0-alpha.1 — Foundation (2026-11-27)

- Additive sites migration `0005`, local Site Manager with create/edit/archive/restore API.
- New empty workspace bootstrap, no automatic dummy camera/site records.
- Camera wall uses automatic layout and explicit Add Camera tile/drawer.
- Real refresh includes sites; server-paginated gateway-health transitions.
- GitHub Actions CI, PR template, release evidence and blueprint references.
- 48 backend tests passed in development; frontend TypeScript validated. Native frontend build requires fresh `npm ci` on the target OS/CI.

**Out of scope:** AWS, edge site gateways, browser WebRTC across networks, production auth, fresh decoded-frame health, logs/metrics/alerts. Do not deploy publicly.

## Historical v0.4.1 artifacts

See `docs/history/v0.4.1/` for release-specific instructions and evidence. They are not setup instructions for v0.5.
