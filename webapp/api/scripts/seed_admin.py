"""Interactive CLI to create a super_admin user.

Prompts for username, display_name, and password (hidden via getpass), then
inserts into dbo.Users with role='super_admin'. Uses passlib[bcrypt] — the
same library the FastAPI backend will use at auth time.

Run:
    python webapp/api/scripts/seed_admin.py
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

# ── sys.path shim: make legacy `browser-agent-test/db.py` importable ───────
_HERE = Path(__file__).resolve().parent                 # .../webapp/api/scripts
_API_ROOT = _HERE.parent                                # .../webapp/api
_REPO_ROOT = _API_ROOT.parent.parent                    # repo root
_LEGACY = (_REPO_ROOT / "browser-agent-test").resolve()

if str(_LEGACY) not in sys.path:
    sys.path.insert(0, str(_LEGACY))

try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv(_API_ROOT / ".env")
    load_dotenv(_LEGACY / ".env", override=False)
except ImportError:
    pass

from sqlalchemy import text  # noqa: E402

from db import engine  # type: ignore  # noqa: E402

try:
    from passlib.context import CryptContext  # type: ignore
except ImportError:
    print(
        "ERROR: passlib[bcrypt] is not installed.\n"
        "       pip install 'passlib[bcrypt]'",
        file=sys.stderr,
    )
    sys.exit(2)


pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def prompt_nonempty(label: str, *, min_len: int = 1, max_len: int = 100) -> str:
    while True:
        val = input(f"{label}: ").strip()
        if not val:
            print(f"  ! {label} is required.")
            continue
        if len(val) < min_len:
            print(f"  ! {label} must be at least {min_len} characters.")
            continue
        if len(val) > max_len:
            print(f"  ! {label} must be at most {max_len} characters.")
            continue
        return val


def prompt_password() -> str:
    while True:
        pw = getpass.getpass("Password (min 8 chars, hidden): ")
        if len(pw) < 8:
            print("  ! Password must be at least 8 characters.")
            continue
        pw2 = getpass.getpass("Confirm password: ")
        if pw != pw2:
            print("  ! Passwords do not match. Try again.")
            continue
        return pw


def confirm(prompt: str) -> bool:
    ans = input(f"{prompt} [y/N]: ").strip().lower()
    return ans in ("y", "yes")


def main() -> int:
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print("  HealthAgent · seed super_admin")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # Pre-flight: make sure Users table exists
    with engine.connect() as conn:
        exists = conn.execute(text(
            "SELECT OBJECT_ID(N'dbo.Users', N'U')"
        )).scalar()
        if exists is None:
            print(
                "ERROR: dbo.Users table does not exist.\n"
                "       Run migrations first:\n"
                "         python webapp/api/scripts/apply_migrations.py",
                file=sys.stderr,
            )
            return 1

        existing_super = conn.execute(text(
            "SELECT COUNT(*) FROM dbo.Users WHERE role = N'super_admin'"
        )).scalar() or 0

    if existing_super > 0:
        print(
            f"\n!  {existing_super} super_admin account(s) already exist.\n"
            "   Creating another is usually unnecessary."
        )
        if not confirm("Continue anyway?"):
            print("Aborted.")
            return 0

    # Collect inputs
    username = prompt_nonempty("Username", min_len=3, max_len=50)
    display_name = input("Display name (optional): ").strip() or None
    password = prompt_password()

    # Check username collision
    with engine.connect() as conn:
        clash = conn.execute(
            text("SELECT user_id FROM dbo.Users WHERE username = :u"),
            {"u": username},
        ).scalar()
    if clash is not None:
        print(f"\nERROR: username {username!r} is already taken (user_id={clash}).", file=sys.stderr)
        return 1

    password_hash = pwd_ctx.hash(password)

    # Insert
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        result = conn.execute(
            text(
                "INSERT INTO dbo.Users (username, password_hash, display_name, role, is_active) "
                "OUTPUT INSERTED.user_id "
                "VALUES (:u, :h, :d, N'super_admin', 1)"
            ),
            {"u": username, "h": password_hash, "d": display_name},
        )
        new_id = result.scalar()

    print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"  ✓ super_admin created")
    print(f"    user_id  : {new_id}")
    print(f"    username : {username}")
    if display_name:
        print(f"    display  : {display_name}")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(130)
