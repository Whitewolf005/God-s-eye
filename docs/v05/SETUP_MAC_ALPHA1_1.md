# God's Eye v0.5 Alpha 1.1 — Local macOS Setup and Upgrade

**Audience:** Developer using Apple Silicon macOS with Docker Desktop. **Status:** local-only development, **not** cloud/production. Do **not** expose ports or use an untrusted LAN. The current v0.5 architecture is not yet a remote multi-site deployment.

## A. Prerequisites and safe start

- Docker Desktop running (`docker version`, `docker compose version`).
- Python **3.12** (`python3.12 --version`; if absent `brew install python@3.12`).
- Node.js **22** and npm (`node --version`, `npm --version`).
- Git (`git --version`). FFmpeg is **optional**, only for clearly labelled local simulated test video (`brew install ffmpeg`).
- Reserve 5432/tcp (PostgreSQL), 9997/tcp (MediaMTX API), 8889/tcp and 8189/udp (WebRTC), 8554/tcp (test RTSP), 8000/tcp (FastAPI), 5173/tcp (Vite). All default host bindings are loopback-only; RTMP 1935 also defaults to loopback.

Extract **`gods-eye-v0.5-alpha1.1-reviewed.zip`** into a new directory. Do **not** unpack over your old v0.4.1 directory. The ZIP contains no user `.env`, recordings, database or installed dependencies.

## B. Fresh installation (no database to preserve)

Run these from Terminal (the `cd` path below assumes the extracted directory is in Downloads):

```bash
cd "$HOME/Downloads/gods-eye-v0.5-alpha1.1"
python3.12 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
cp .env.example .env
chmod 600 .env
mkdir -p runtime
chmod 700 runtime
```

Generate **different** local secrets, then manually put them in the root `.env`. Do not share the values in chat, Git or logs:

```bash
python - <<'PY'
import secrets
from cryptography.fernet import Fernet
for name in ('POSTGRES_PASSWORD','OPERATOR_PASSWORD','TOKEN_SECRET','MEDIA_API_SECRET','PLAYBACK_SIGNING_KEY'):
    print(name + '=' + secrets.token_urlsafe(36))
print('CAMERA_ENCRYPTION_KEY=' + Fernet.generate_key().decode())
PY
```

In `.env`, replace all placeholders. Set `POSTGRES_PASSWORD` to the generated password and **use that exact value** in `DATABASE_URL`. Since `token_urlsafe` uses URL-safe characters, it can be inserted into the connection URL without extra encoding. Keep:

```ini
DATABASE_URL=postgresql+psycopg://facility_dev:YOUR_POSTGRES_PASSWORD@127.0.0.1:5432/facility_monitoring
APP_ENV=development
RTMP_BIND_ADDRESS=127.0.0.1
ALLOW_LEGACY_RTMP_PUBLISH=false
```

Replace `YOUR_POSTGRES_PASSWORD` with the generated value—do not leave it literally. Never use this example as a public service configuration. **Do not regenerate the Fernet key after real camera credentials have been stored**; that would make them undecryptable.

Validate the config, then start the infrastructure in the background:

```bash
python3 scripts/preflight.py
docker compose config --quiet
docker compose -p gods-eye-v05dev up -d db media_auth mediamtx
docker compose -p gods-eye-v05dev ps
```

Migrate and bootstrap the **new** database:

```bash
cd backend
alembic upgrade head
alembic current
python -m app.bootstrap
python -m pytest -q
cd ..
```

`alembic current` should show **0005 (head)**. Bootstrap creates a local development workspace only, with **zero sites and zero cameras**. **Do not run `python -m app.seed`**; it inserts fictional/demo entities.

In **Terminal 1**, start the local API:

```bash
cd "$HOME/Downloads/gods-eye-v0.5-alpha1.1"
source backend/.venv/bin/activate
cd backend
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In **Terminal 2**, start the frontend:

```bash
cd "$HOME/Downloads/gods-eye-v0.5-alpha1.1/frontend"
npm ci
npm run build
npm run dev
```

Open **http://127.0.0.1:5173** and log in using your `.env` `OPERATOR_USERNAME` and `OPERATOR_PASSWORD`. A successful `npm run build` produces `frontend/dist/`. This source also has a localhost `/api` proxy for `npm run preview` on port **4173**; that preview is **not** a public production deployment.

In **Terminal 3**, run anonymous-access smoke checks:

```bash
cd "$HOME/Downloads/gods-eye-v0.5-alpha1.1"
./scripts/security-smoke.sh
./scripts/check.sh
```

Both backend camera API and MediaMTX control API must deny anonymous access with HTTP **401**. `/api/health` shows only that the API answered; it does **not** validate database/video functionality.

## C. First functional test without a physical camera

1. Log in. Expect no registered sites or cameras.
2. Select **Manage sites → Add site**, enter a real test-site name and IANA timezone (e.g. `Asia/Kolkata`).
3. Go to **Cameras → Add Camera** (or use the Control Room add tile). The form should remain closed until clicked.
4. **Optional simulated stream only:** in a separate Terminal from the repository root run `./scripts/publish-demo.sh` (requires FFmpeg). In the camera wizard choose `FFmpeg demo source` and `demo-entrance`/`demo-loading`. They are explicitly **synthetic, developer-only video**, not evidence of physical camera connectivity or of a remote-site architecture.
5. Open the Control Room; check camera cards appear only after a successful registration. Review **Coverage & Diagnostics** for gateway-readiness transitions (not decoded-frame assurance).
6. Disable a test camera before archiving its site. After archival, the site and camera should disappear from active inventories; the site should be available under **Archived sites** for restoration, with cameras still disabled.
7. Confirm the browser does not show unsupported remote viewer counts or claim usable-frame evidence from MediaMTX readiness.

### About real CP Plus cameras

The default `ALLOW_LEGACY_RTMP_PUBLISH=false` blocks unauthenticated RTMP push. Only during a **short, explicitly authorised, isolated same-LAN camera test** may you temporarily set `ALLOW_LEGACY_RTMP_PUBLISH=true`, with `RTMP_BIND_ADDRESS` set to your Mac's real private Wi-Fi IPv4, and restart MediaMTX/media_auth. The legacy setting permits unverified publishers on **both `x` and `y`**. It must **never** be combined with router port forwarding, public AWS ingress, or an untrusted network. Disable the setting again immediately afterward. Cameras on **different networks** remain unsupported until the secure v0.5 site gateway is built.

## D. Upgrading existing v0.4.1 data (instead of a fresh install)

**Do not perform Section B's `docker compose -p gods-eye-v05dev up` on an old installation and expect it to reuse your existing data. Docker Compose project names determine the named database volume.**

1. From the **old v0.4.1 directory**, find and record its actual project name using `docker compose ls` and its volume name using `docker volume ls`. Don't guess `gods-eye-v03` if you used another name.
2. Take a verified PostgreSQL backup before stopping anything. Example, from the old source directory with its real Compose project name in `OLD_PROJECT`:

```bash
export OLD_PROJECT='REPLACE_WITH_ACTUAL_PROJECT_NAME'
umask 077
mkdir -p "$HOME/gods-eye-private-backups"
chmod 700 "$HOME/gods-eye-private-backups"
docker compose -p "$OLD_PROJECT" exec -T db sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$HOME/gods-eye-private-backups/gods-eye-before-v05.dump"
test -s "$HOME/gods-eye-private-backups/gods-eye-before-v05.dump"
```

3. Privately copy your original `.env` into the **new** source folder. Preserve the existing `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL`, `CAMERA_ENCRYPTION_KEY`, `MEDIA_API_SECRET`, `PLAYBACK_SIGNING_KEY` and `TOKEN_SECRET`. Never overwrite them with newly generated secrets on an existing database.
4. Inspect the old Compose project and confirm its PostgreSQL image/version and named volume before changing services. Stop the old project's containers **without removing volumes** (`docker compose -p "$OLD_PROJECT" down` from its original Compose directory). **Never use `down -v`.**
5. In the new source folder, start the new Compose definition using **the same verified project name**, e.g. `docker compose -p "$OLD_PROJECT" up -d db media_auth mediamtx`, then verify the expected existing database and original camera/site counts **before** applying migrations.
6. From the new `backend/` after installing requirements, run `alembic current` (expect `0004`), then `alembic upgrade head` (expect `0005`). **Do not run `app.seed`.** `app.bootstrap` is idempotent but not necessary if the old local tenant already exists.
7. Start API and frontend as in Section B. Confirm the existing cameras and sites remain, and that archiving a site does not discard historical records. Preserve the backup until backup-restore and user-acceptance tests pass.

**Stop if the old database volume or PostgreSQL credentials are uncertain.** A SQLite upgrade rehearsal passed in this review, but **a real PostgreSQL v0.4.1→v0.5 migration and restore have not been verified here**. Do not migrate the only copy of your data.

## E. Local troubleshooting

| Symptom | First safe check |
|---|---|
| `Connection refused` on 5432 | `docker compose -p gods-eye-v05dev ps`; inspect Docker Desktop and existing port owner |
| `password authentication failed` | `.env` `POSTGRES_PASSWORD` must match existing volume; changing `.env` does **not** change an initialized Postgres password |
| `No module named psycopg` or `cryptography` | Activate `backend/.venv` and reinstall `backend/requirements.txt` |
| Vite `@rollup/rollup-...` missing | Remove stale `frontend/node_modules`; run clean `npm ci` on target OS; do not commit native packages |
| UI says 401 | Log in; verify development credentials and API startup; avoid uploading tokens |
| 9997 API unexpectedly answers 200 anonymously | **Stop** camera testing. Run security smoke, confirm MediaMTX auth sidecar configuration |
| Camera shows `Gateway ready` but no video | Readiness is not decoded-frame proof; inspect local MediaMTX/WebRTC and codec safely |
| `Invalid or expired session` | Log in again; session expires after one hour in local baseline |
| Error opening WHEP from another network | Expected: this alpha hard-restricts localhost; remote access is unimplemented |

## F. Exit / preservation

Use Ctrl+C for Vite, FastAPI and the optional FFmpeg publisher. From the repository root:

```bash
docker compose -p gods-eye-v05dev down
```

`down` removes containers/networks **but preserves the named database volume**. Never add `-v` unless you deliberately want to delete all PostgreSQL development data. If you reused an old project, use **that** Compose project name instead. Disable physical camera publishing before shutting down the local gateway.

## G. Git and CI

The user-provided remote is `https://github.com/Whitewolf005/God-s-eye`. This local review **has not accessed or pushed to GitHub**. Verify whether the remote already has commits (`git ls-remote --heads https://github.com/Whitewolf005/God-s-eye.git`) and use a feature branch if it does. Do **not** force-push. Review `git status --short` and `git diff --cached --stat` before committing. Never stage `.env`, recordings, actual camera logs or database backups. Require the GitHub Actions frontend clean build to pass before merging.
