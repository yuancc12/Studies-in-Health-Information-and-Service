"""Apply all SQL migrations in webapp/api/migrations/ in filename order.

Reuses the legacy `browser-agent-test/db.py` SQLAlchemy engine so we pick up
the same DATABASE_URL / DATABASE_ODBC env vars the rest of the app uses.

Migrations are idempotent (IF NOT EXISTS guards inside the SQL itself) — no
tracking table is maintained for v1.

Run:
    python webapp/api/scripts/apply_migrations.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

# ── sys.path shim: make legacy `browser-agent-test/db.py` importable ───────
_HERE = Path(__file__).resolve().parent                 # .../webapp/api/scripts
_API_ROOT = _HERE.parent                                # .../webapp/api
_REPO_ROOT = _API_ROOT.parent.parent                    # repo root
_LEGACY = (_REPO_ROOT / "browser-agent-test").resolve()

if str(_LEGACY) not in sys.path:
    sys.path.insert(0, str(_LEGACY))

# Load env the same way main.py does
try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv(_API_ROOT / ".env")
    load_dotenv(_LEGACY / ".env", override=False)
except ImportError:
    pass

from sqlalchemy import text  # noqa: E402

from db import engine  # type: ignore  # noqa: E402


MIGRATIONS_DIR = _API_ROOT / "migrations"


def split_on_go(sql: str) -> list[str]:
    """Split a T-SQL script on `GO` batch separators.

    Only `GO` lines that stand alone (optionally indented / with trailing
    whitespace) are treated as separators — `GO` inside a string literal or
    identifier won't match.
    """
    # Case-insensitive, must be the whole trimmed line.
    pattern = re.compile(r"^\s*GO\s*(?:--.*)?$", re.IGNORECASE | re.MULTILINE)
    parts = pattern.split(sql)
    return [b.strip() for b in parts if b.strip()]


def apply_file(sql_path: Path) -> None:
    print(f"\n━━ Applying {sql_path.name} ━━")
    raw = sql_path.read_text(encoding="utf-8")
    batches = split_on_go(raw)
    if not batches:
        print("  (empty file — skipped)")
        return

    # autocommit=True so each batch is its own transaction (CREATE DATABASE /
    # many DDL statements don't play nicely inside an explicit transaction).
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for i, batch in enumerate(batches, start=1):
            preview = batch.splitlines()[0][:80] if batch.splitlines() else ""
            print(f"  [{i}/{len(batches)}] {preview}")
            try:
                conn.execute(text(batch))
            except Exception as e:
                # Idempotent migrations shouldn't fail on re-run, but surface
                # the real error if one slips through.
                print(f"      ! Error in batch {i}: {type(e).__name__}: {e}")
                raise
    print(f"  ✓ {sql_path.name} done")


def main() -> int:
    if not MIGRATIONS_DIR.exists():
        print(f"No migrations directory at {MIGRATIONS_DIR}", file=sys.stderr)
        return 1

    files = sorted(
        p for p in MIGRATIONS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() == ".sql"
    )
    if not files:
        print(f"No .sql files found in {MIGRATIONS_DIR}")
        return 0

    print(f"Found {len(files)} migration file(s) in {MIGRATIONS_DIR}")
    for f in files:
        print(f"  • {f.name}")

    for f in files:
        apply_file(f)

    print("\n✓ All migrations applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
