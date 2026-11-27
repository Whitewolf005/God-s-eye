# v0.5.0-alpha.1.1 — Git foundation and real Site Management

**Scope:** Implemented first development milestone. **Not v0.5 complete.**

## Source of truth

The `docs/v05/FINAL_HERO_BLUEPRINT.md` and `docs/v05/ALIGNMENT_AUDIT.md` govern planned v0.5 work. CI gates and this checklist govern the current code. A planned feature is never marked implemented until its test evidence exists.

## Implemented in alpha.1

- Additive Alembic `0005` migration for site timezone, description, archived state, normalized active site-name index.
- Authorized local-development `POST /api/sites`, `PATCH /api/sites/{id}`, `POST /api/sites/{id}/archive`, `POST /api/sites/{id}/restore`.
- Archiving refuses enabled cameras and outstanding media cleanup; records are preserved. This does **not** yet revoke remote edge publisher credentials.
- Explicit `python -m app.bootstrap`: creates the development workspace **without** Warehouse A, demo cameras or simulated events. Old data is preserved; `python -m app.seed` remains *explicitly demo-only*.
- Site Manager (create/edit/archive/restore), one Add Camera tile, modal registration, automatic camera-wall grid. Current backend only supports local site/camera integration.
- Unified refresh of sites, cameras, coverage, overview and simulation data; last successful refresh is displayed.
- Authenticated, server-paginated gateway status history, scoped to the local demo tenant.
- GitHub Actions CI for backend regressions, SQLite migration, frontend build and basic repository hygiene; PR template.
- Regression tests for site uniqueness, archive safety, cross-tenant denial, status-history pagination.

## Not implemented / release-blocking

1. **Remote camera gateway & AWS origin:** not built. No claim that cameras on unrelated networks work.
2. **Production identity, tenant isolation and remote media credentials:** old local operator remains, no pilot security approval.
3. **Verified decoded video-frame freshness**: not implemented. `online` reflects MediaMTX path readiness only.
4. **Server-confirmed viewer counts, source-to-cloud relay metrics, operational alerts, Logs/Metrics dashboards, Coverage Evidence Report:** not implemented.
5. **Full six-step camera onboarding, responsive/accessibility acceptance, two real camera tests, three-network WebRTC and TURN:** pending.
6. **Real PostgreSQL migration rehearsal, Docker/media integration and clean Linux frontend build:** must be verified in CI/Mac.

## Deployment safety

- Do not deploy this archive to AWS or permit public RTMP publishing.
- Do not replace existing `.env` or reset the old DB; migration requires a real backup.
- `.env`, `runtime/`, recorded media, database dumps and node_modules must never enter Git.
- All source examples are for local development; external service credentials are NOT included.

## Acceptance criteria for alpha.1 (local only)

- 50+ backend tests pass, including v0.4 regression suite.
- New SQLite migration and 0004-to-0005 upgrade preserve sites and camera records.
- Frontend TypeScript type-check passes; clean CI frontend build required.
- A newly bootstrapped DB shows zero sites and cameras; creating a site does not create camera records.
- UI Site Manager supports create/edit/archive with backend validation, and camera form opens only by action.
- No static 2-up/4-up controls; gateway statuses are labelled as readiness observations.

## Next planned vertical slice

`One camera on an independent customer LAN -> versioned site gateway -> authenticated private relay -> central media origin -> remote browser on third network.`  This is the mandatory next architecture gate. Start with an explicit gateway enrollment/security ADR and network/topology test harness before expanding UI.

## Independent Alpha 1.1 review findings

See `docs/v05/ALPHA1_1_INDEPENDENT_CODE_REVIEW.md` for real defects reproduced and fixed. Archive guards, deletion history protection, Control Room Add tile, and preview proxy were added. The source is still local development only.
