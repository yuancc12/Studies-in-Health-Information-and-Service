"""One-shot schema applier for HealthAgent.

Reads schema.sql and executes it against SQLEXPRESS via Windows auth.
Splits on 'GO' batch separator since pyodbc can't execute multiple batches.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

import pyodbc

SERVER = r".\SQLEXPRESS"
DRIVER = "ODBC Driver 18 for SQL Server"
SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def connect(db: str = "master") -> pyodbc.Connection:
    """Connect using Windows auth. TrustServerCertificate for self-signed."""
    conn_str = (
        f"DRIVER={{{DRIVER}}};"
        f"SERVER={SERVER};"
        f"DATABASE={db};"
        f"Trusted_Connection=yes;"
        f"TrustServerCertificate=yes;"
    )
    return pyodbc.connect(conn_str, autocommit=True)


def split_batches(sql: str) -> list[str]:
    """Split T-SQL on GO separator (case-insensitive, on its own line)."""
    parts = re.split(r"^\s*GO\s*$", sql, flags=re.IGNORECASE | re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def main() -> int:
    if not SCHEMA_FILE.exists():
        print(f"ERROR: schema file not found: {SCHEMA_FILE}", file=sys.stderr)
        return 1

    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    batches = split_batches(sql)
    print(f"[info] schema.sql loaded, {len(batches)} batches")

    # Step 1 — connect to master to run CREATE DATABASE
    print(f"[info] connecting to {SERVER} (master)...")
    try:
        conn = connect("master")
    except pyodbc.Error as e:
        print(f"ERROR connecting: {e}", file=sys.stderr)
        return 2

    cur = conn.cursor()

    # Find & run the CREATE DATABASE batch first (batch 0 in our schema)
    db_name = "HealthAgent"
    for i, batch in enumerate(batches):
        if "CREATE DATABASE" in batch.upper():
            print(f"[run ] batch {i+1}/{len(batches)}  CREATE DATABASE")
            try:
                cur.execute(batch)
            except pyodbc.Error as e:
                print(f"  WARN: {e}")
            break

    cur.close()
    conn.close()

    # Step 2 — reconnect to HealthAgent DB and run the rest
    print(f"[info] reconnecting to {db_name}...")
    conn = connect(db_name)
    cur = conn.cursor()

    ok = 0
    warn = 0
    for i, batch in enumerate(batches):
        if "CREATE DATABASE" in batch.upper():
            continue
        head = batch.split("\n", 1)[0][:60]
        try:
            cur.execute(batch)
            # Drain any rowsets produced (e.g. the final SELECT)
            try:
                while True:
                    try:
                        rows = cur.fetchall()
                        if rows:
                            for r in rows:
                                print(f"    {r}")
                    except pyodbc.ProgrammingError:
                        pass
                    if not cur.nextset():
                        break
            except Exception:
                pass
            ok += 1
            print(f"[ok  ] batch {i+1}/{len(batches)}  {head}")
        except pyodbc.Error as e:
            warn += 1
            print(f"[warn] batch {i+1}/{len(batches)}  {head}")
            print(f"       -> {e}")

    cur.close()
    conn.close()

    print("━" * 50)
    print(f"done: {ok} ok, {warn} warn")
    print(f"database: {db_name}  on  {SERVER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
