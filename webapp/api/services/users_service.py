"""Users table access for the auth layer.

The Users table is being added by a separate migration agent — we only
read/write via raw SQL through SQLAlchemy's bound engine, so we don't
have to declare a duplicate ORM model.

Columns (see CLAUDE task description):
    user_id INT PK
    username NVARCHAR(50) UNIQUE
    password_hash NVARCHAR(200)
    display_name NVARCHAR(100)
    role NVARCHAR(20) in ('super_admin', 'admin', 'staff')
    is_active BIT
    created_at DATETIME2
    last_login_at DATETIME2
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text

# Legacy db module — made importable via sys.path shim in main.py.
from db import session_scope  # type: ignore  # noqa: E402

from services.auth_service import hash_password

log = logging.getLogger("users_service")


def get_user_by_username(username: str) -> dict[str, Any] | None:
    """Case-insensitive lookup. Returns full row incl. password_hash."""
    uname = (username or "").strip().lower()
    if not uname:
        return None
    sql = text(
        "SELECT user_id, username, password_hash, display_name, role, "
        "       is_active, created_at, last_login_at "
        "FROM Users WHERE LOWER(username) = :uname"
    )
    with session_scope() as s:
        row = s.execute(sql, {"uname": uname}).first()
        if row is None:
            return None
        m = row._mapping
        return {
            "user_id": m["user_id"],
            "username": m["username"],
            "password_hash": m["password_hash"],
            "display_name": m["display_name"],
            "role": m["role"],
            "is_active": bool(m["is_active"]) if m["is_active"] is not None else True,
            "created_at": m["created_at"].isoformat() if m["created_at"] else None,
            "last_login_at": m["last_login_at"].isoformat() if m["last_login_at"] else None,
        }


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    sql = text(
        "SELECT user_id, username, password_hash, display_name, role, "
        "       is_active, created_at, last_login_at "
        "FROM Users WHERE user_id = :uid"
    )
    with session_scope() as s:
        row = s.execute(sql, {"uid": user_id}).first()
        if row is None:
            return None
        m = row._mapping
        return {
            "user_id": m["user_id"],
            "username": m["username"],
            "password_hash": m["password_hash"],
            "display_name": m["display_name"],
            "role": m["role"],
            "is_active": bool(m["is_active"]) if m["is_active"] is not None else True,
            "created_at": m["created_at"].isoformat() if m["created_at"] else None,
            "last_login_at": m["last_login_at"].isoformat() if m["last_login_at"] else None,
        }


def update_last_login(user_id: int) -> None:
    """Best-effort: swallow errors so a failed last_login write never blocks login."""
    try:
        with session_scope() as s:
            s.execute(
                text("UPDATE Users SET last_login_at = :now WHERE user_id = :uid"),
                {"now": datetime.utcnow(), "uid": user_id},
            )
    except Exception:
        log.exception("update_last_login failed for user_id=%s", user_id)


def list_users() -> list[dict[str, Any]]:
    """Return all users — never includes password_hash."""
    sql = text(
        "SELECT user_id, username, display_name, role, is_active, "
        "       created_at, last_login_at "
        "FROM Users ORDER BY user_id"
    )
    with session_scope() as s:
        rows = s.execute(sql).all()
        out: list[dict[str, Any]] = []
        for r in rows:
            m = r._mapping
            out.append({
                "user_id": m["user_id"],
                "username": m["username"],
                "display_name": m["display_name"],
                "role": m["role"],
                "is_active": bool(m["is_active"]) if m["is_active"] is not None else True,
                "created_at": m["created_at"].isoformat() if m["created_at"] else None,
                "last_login_at": m["last_login_at"].isoformat() if m["last_login_at"] else None,
            })
        return out


def create_user(
    *,
    username: str,
    password: str,
    display_name: str,
    role: str,
    is_active: bool = True,
) -> dict[str, Any]:
    """Create a user (super_admin use only). Enforces role whitelist and
    rejects duplicate usernames (case-insensitive)."""
    uname = (username or "").strip()
    if not uname:
        return {"ok": False, "error": "username required"}
    if role not in ("super_admin", "admin", "staff"):
        return {"ok": False, "error": f"invalid role: {role}"}
    if not password or len(password) < 6:
        return {"ok": False, "error": "password must be >= 6 chars"}

    # Duplicate check (case-insensitive).
    existing = get_user_by_username(uname)
    if existing is not None:
        return {"ok": False, "error": f"username '{uname}' already exists"}

    pw_hash = hash_password(password)
    try:
        with session_scope() as s:
            result = s.execute(
                text(
                    "INSERT INTO Users (username, password_hash, display_name, role, is_active, created_at) "
                    "OUTPUT INSERTED.user_id "
                    "VALUES (:username, :pw, :dn, :role, :active, :now)"
                ),
                {
                    "username": uname,
                    "pw": pw_hash,
                    "dn": (display_name or uname).strip(),
                    "role": role,
                    "active": 1 if is_active else 0,
                    "now": datetime.utcnow(),
                },
            )
            new_id = result.scalar()
        return {"ok": True, "user_id": int(new_id) if new_id is not None else None}
    except Exception as e:
        log.exception("create_user failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def update_user(
    user_id: int,
    *,
    display_name: str | None = None,
    role: str | None = None,
    is_active: bool | None = None,
) -> dict[str, Any]:
    """Partial update. Router enforces 'can't demote last super_admin'."""
    fields: dict[str, Any] = {}
    if display_name is not None:
        dn = display_name.strip()
        if not dn:
            return {"ok": False, "error": "display_name cannot be empty"}
        fields["display_name"] = dn
    if role is not None:
        if role not in ("super_admin", "admin", "staff"):
            return {"ok": False, "error": f"invalid role: {role}"}
        fields["role"] = role
    if is_active is not None:
        fields["is_active"] = 1 if is_active else 0
    if not fields:
        return {"ok": False, "error": "nothing to update"}

    set_clause = ", ".join(f"{k} = :{k}" for k in fields)
    params = dict(fields)
    params["uid"] = user_id
    try:
        with session_scope() as s:
            result = s.execute(
                text(f"UPDATE Users SET {set_clause} WHERE user_id = :uid"),
                params,
            )
            if result.rowcount == 0:
                return {"ok": False, "error": f"user {user_id} not found"}
        return {"ok": True}
    except Exception as e:
        log.exception("update_user failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def reset_password(user_id: int, new_password: str) -> dict[str, Any]:
    if not new_password or len(new_password) < 6:
        return {"ok": False, "error": "password must be >= 6 chars"}
    pw_hash = hash_password(new_password)
    try:
        with session_scope() as s:
            result = s.execute(
                text("UPDATE Users SET password_hash = :pw WHERE user_id = :uid"),
                {"pw": pw_hash, "uid": user_id},
            )
            if result.rowcount == 0:
                return {"ok": False, "error": f"user {user_id} not found"}
        return {"ok": True}
    except Exception as e:
        log.exception("reset_password failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def count_active_super_admins() -> int:
    with session_scope() as s:
        row = s.execute(
            text(
                "SELECT COUNT(*) FROM Users "
                "WHERE role = 'super_admin' AND is_active = 1"
            )
        ).first()
        return int(row[0]) if row else 0


__all__ = [
    "get_user_by_username",
    "get_user_by_id",
    "update_last_login",
    "list_users",
    "create_user",
    "update_user",
    "reset_password",
    "count_active_super_admins",
]
