# Migrations

SQL Server migrations for the HealthAgent FastAPI backend.

These extend the base schema in `browser-agent-test/schema.sql` (which stays
untouched). They match the same conventions: `dbo.` prefix, `OBJECT_ID` /
`sys.indexes` existence checks, `NVARCHAR` + `N''` literals, `DATETIME2`
timestamps with `SYSDATETIME()` defaults, FKs named `FK_<Child>_<Parent>`,
indexes named `IX_<Table>_<Cols>`.

## How to run

From the repo root, with the project venv activated and `DATABASE_URL` or
`DATABASE_ODBC` configured (same env vars `browser-agent-test/db.py` uses):

```bash
# 1. Apply all migrations (idempotent, safe to re-run)
python webapp/api/scripts/apply_migrations.py

# 2. Seed the first super_admin (interactive)
python webapp/api/scripts/seed_admin.py
```

## Conventions

- **Order**: files run in filename order. Prefix with a zero-padded number
  (`001_`, `002_`, ...) so the ordering is explicit.
- **Idempotency**: every DDL statement is gated with `IF NOT EXISTS` /
  `IF OBJECT_ID(...) IS NULL` / `sys.indexes` / `sys.foreign_keys` checks.
  Re-running a migration is a no-op.
- **Batching**: use `GO` on its own line to separate batches when a later
  statement depends on an earlier one being committed (e.g. adding a column
  then adding a constraint that references it). `apply_migrations.py` splits
  on `GO` before sending each batch to the driver.
- **No tracking table (yet)**: v1 relies on idempotency rather than a
  `schema_migrations` table. Keep migrations re-runnable.

## Current migrations

| File | Adds |
|---|---|
| `001_users_and_rbac.sql` | `dbo.Users` table, `Patient.assigned_user_id` + FK + filtered index |
