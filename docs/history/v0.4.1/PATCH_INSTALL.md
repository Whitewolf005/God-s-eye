# God's Eye v0.4.1 — Safe upgrade from installed v0.4.0

**Version compatibility:** This small patch ZIP is a file overlay for **v0.4.0 only**. If your Mac still runs **v0.3.1**, do not apply just this overlay to it: use the complete `gods-eye-v0.4.1-source.zip` in a **new directory**, copy your local `.env` privately, and follow the backup, database migration, and restart procedures below. Preserve the same Docker Compose project name if you intentionally want to reuse your existing PostgreSQL volume. Never delete or replace that volume. A source-only update does not automatically upgrade the database.

**Do not install this over live customer monitoring. The CP Plus legacy RTMP publishing exception remains unsafe outside an isolated authorised LAN test.**

## 0. Preserve data and avoid leaking credentials

Stop CP Plus RTMP publishing in ezyLiv+ while applying the upgrade; stop FastAPI, React and test FFmpeg publishers with Ctrl+C. No router port forwarding. Close other local apps with access to the streams.

From your existing project directory (e.g. `~/Downloads/gods-eye-v0.3` after the v0.4 patch was applied):

```bash
cd ~/Downloads/gods-eye-v0.3
umask 077
mkdir -p ~/Downloads/gods-eye-backup
# Make a source backup excluding installed dependencies and credentials.
tar --exclude='.env' --exclude='node_modules' --exclude='.venv' \
    --exclude='runtime' --exclude='*.log' \
    -czf ~/Downloads/gods-eye-backup/pre-v041-source.tgz .
# If PostgreSQL is not already running, start only the DB:
docker compose -p gods-eye-v03 up -d db
# Store database backup on your Mac. It may contain private camera addresses.
docker compose -p gods-eye-v03 exec -T db sh -c \
  'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  > ~/Downloads/gods-eye-backup/pre-v041-database.sql
chmod 600 ~/Downloads/gods-eye-backup/pre-v041-database.sql
```

Verify the backup is nonempty (`ls -lh ~/Downloads/gods-eye-backup/`). **Do not upload the backup, `.env`, stream recordings or private keys.** `docker compose down -v` destroys database volumes; do not run it.

## 1. Apply the overlay

Only for a local tree already containing **v0.4.0**, unpack the patch ZIP's files directly into that project root:

```bash
cd ~/Downloads/gods-eye-v0.3
unzip -o ~/Downloads/gods-eye-v0.4.1-quality-patch.zip -d .
mkdir -p runtime
chmod 700 runtime
python3 scripts/preflight.py
```

The patch does not replace your `.env` and does not delete cameras, PostgreSQL data or recordings. Preserve your original operator password, Fernet key and secrets; changing them indiscriminately would invalidate sessions or make stored encrypted passwords unreadable. **If the operator password is rotated, also rotate `TOKEN_SECRET` and restart FastAPI** to invalidate previous signed sessions; use distinct strong secrets.

## 2. Upgrade PostgreSQL safely BEFORE starting FastAPI

```bash
cd ~/Downloads/gods-eye-v0.3/backend
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
alembic current
# Expect: 0004 (head)
```

A preflight check in revision `0004` **refuses duplicate non-RTSP path ownership** rather than silently deleting anything. If it stops, keep the backup, resolve the duplicate camera associations deliberately and retry; do not drop tables. We tested clean and populated **SQLite** upgrades, not your actual PostgreSQL database.

## 3. Restart the secured gateway and backend

In project root:

```bash
cd ~/Downloads/gods-eye-v0.3
docker compose -p gods-eye-v03 up -d --force-recreate media_auth mediamtx
# Do not set legacy publishing to true merely to make a test pass.
```

In another terminal:

```bash
cd ~/Downloads/gods-eye-v0.3/backend
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

FastAPI writes `runtime/auth-state.json` as a local signed allow-policy, refreshed every ~4 seconds. The media-auth container reads it via the read-only mount. If the state is missing, tampered, stale (>20 seconds), or FastAPI is down, **new browser playback authorisation is denied**. Do not weaken or remove this check to fix a login/playback error. On some host/container permission configurations the sidecar might not be able to read the 0600 host file; check permissions and Docker Desktop sharing locally without making it public.

```bash
cd ~/Downloads/gods-eye-v0.3/frontend
npm ci
npm run build
npm run dev
```

A browser already logged in with an old v0.4 token must sign in again; session tokens issued before this release intentionally no longer work.

## 4. Acceptance checks

```bash
cd ~/Downloads/gods-eye-v0.3
./scripts/security-smoke.sh
cd backend
python -m pytest -q
```

From the project root, optionally run `source backend/.venv/bin/activate && python scripts/auth-state-check.py`. It prints no camera or session information.

Next follow `MAC_ACCEPTANCE.md` to verify real RTMP A/B streams, both browser WHEP sessions, RTSP restart recovery (if available), disable/revoke, and outage/reconnection. Use an isolated trusted LAN and camera publishing only during the controlled test; return `ALLOW_LEGACY_RTMP_PUBLISH=false` afterward.

## 5. Safe stop and rollback

Stop physical RTMP publishers first; stop Python/React; stop the Compose stack without `-v`:

```bash
cd ~/Downloads/gods-eye-v0.3
docker compose -p gods-eye-v03 down --remove-orphans
```

Rollback the **source and matching database backup together**, not just the Python files: v0.4.1 changes the schema and operator-session format. Existing database volume must not be deleted unless deliberately restoring from the backup. The `0004` Alembic downgrade is intentionally non-destructive and does not automatically remove security-related data.
