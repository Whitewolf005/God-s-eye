# God's Eye — Local database schema (v0.4.1)

This development application uses PostgreSQL with versioned Alembic migrations, not a production multi-tenant database. Existing tables include `tenants`, `sites`, `cameras`, `detection_events`, `camera_health`, `camera_health_transitions`; revision `0004` also introduces `operator_sessions` and security fields on cameras.

## Migration revisions

- `0001`: initial local developer schema.
- `0002`: RTSP source settings on cameras (credentials encrypted with the configured Fernet key).
- `0003`: source readiness and transition history (gateway state only).
- `0004`: camera access versions, gateway cleanup tracking, revocable operator sessions, and a **global unique partial index on non-RTSP `media_path`**.

Revision `0004` checks for duplicate non-RTSP stream ownership before changing the schema. It deliberately fails if duplicate physical stream paths already exist; review and repair camera associations after backing up, then retry. Never automatically delete live camera records to make a migration succeed.

Camera `host`, `stream_path`, `username` and `port` are stored as local metadata, so the database and its backups are sensitive even when API responses mask these fields. `encrypted_password` is Fernet-encrypted but can only be decrypted using the original `CAMERA_ENCRYPTION_KEY`.

`operator_sessions` stores opaque session IDs, revocation state, creation time and expiration. Browser-video tickets additionally reference camera access versions and session IDs; a separate atomic, signed, short-lived policy snapshot under the ignored `runtime/` folder synchronizes authorisation to the media-auth sidecar. Snapshots do not contain LAN IP addresses, upstream RTSP URLs or passwords.

`detection_events` currently hold development **simulated** events, not actual AI detections. Their `status` records review outcomes and must never be presented as human-verified real incidents. The `tenant_id` field is not proof of production-grade tenant isolation or role-based authorisation; the application remains a single-local-operator demo.

**Backup policy:** back up the entire PostgreSQL database before applying revision `0004`. Secure backup files with `umask 077`/mode 0600 and do not upload them. For an old version rollback, restore both the matching source and database backup. The migration downgrade intentionally does not drop sensitive tables or data.
