# God's Eye Assurance — v0.5.0-alpha.1.1

**Status:** early local development milestone, **not** cloud-ready or production-ready.

Start here: **[`docs/v05/SETUP_MAC_ALPHA1_1.md`](docs/v05/SETUP_MAC_ALPHA1_1.md)** for tested local setup steps and **[`docs/v05/ALPHA1_1_INDEPENDENT_CODE_REVIEW.md`](docs/v05/ALPHA1_1_INDEPENDENT_CODE_REVIEW.md)** for the source review and open blockers. Original milestone: [`docs/v05/MILESTONE_01.md`](docs/v05/MILESTONE_01.md). The product scope is in [`docs/v05/FINAL_HERO_BLUEPRINT.md`](docs/v05/FINAL_HERO_BLUEPRINT.md).

This alpha implements the Git/CI foundation, safe site CRUD (including archive/restore guards), explicit no-demo camera/site bootstrap, a cleaner camera wall and a paginated gateway-state history. **Remote site gateways, AWS, secure cross-network playback, decoded frame health, observability and alerts are not implemented yet.**

## Local setup / upgrade

**Use the detailed guide linked above rather than guessing the previous Docker Compose project or database volume.** For fresh installs, use project `gods-eye-v05dev`; for upgrades preserve the old project name and verify the database volume.

1. Back up the existing PostgreSQL database and private `.env`. Do not delete the existing Docker volume.
2. Reuse the **verified existing Docker Compose project name and database volume** if migrating from v0.4.1; do not assume the old project was named `gods-eye-v03`. Never run `docker compose down -v`.
3. Create a new source directory, transfer `.env` privately (never commit it), run `python3 scripts/preflight.py`.
4. Start the database, then from `backend/` install requirements and run `alembic upgrade head`. Expect `0005 (head)`.
5. For a **fresh** database use `python -m app.bootstrap` (no seeded cameras). For existing v0.4.1 data **do not** run `app.seed`.
6. Start the existing secured `media_auth` and `mediamtx` services, launch `uvicorn app.main:app --reload --host 127.0.0.1`, and run `npm ci && npm run dev` from `frontend/`.
7. Open the dashboard, create a site through *Manage sites*, then open *Cameras → Add Camera*. No real camera should appear until registered.

Development-only local operator authentication is retained for backward compatibility and is **not suitable for internet exposure**.

## Verification

```bash
cd backend
python -m pytest -q
alembic current
cd ../frontend
npm ci
npm run build
```

Git instructions: [`docs/v05/GIT_START.md`](docs/v05/GIT_START.md). Details and known blockers: [`docs/v05/MILESTONE_01.md`](docs/v05/MILESTONE_01.md).
