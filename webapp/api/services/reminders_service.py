"""UserReminder table access — single-user self-reminders.

Distinct from the patient-scoped `Reminder` table in legacy
`browser-agent-test/db.py`. These reminders fire via LINE push to
`LINE_DEFAULT_USER_ID` (one-user system).

Columns (see migrations/002_user_reminders.sql):
    reminder_id    INT PK
    title          NVARCHAR(200)
    body           NVARCHAR(MAX) NULL
    scheduled_at   DATETIME2       — when to fire (naive UTC)
    fired_at       DATETIME2 NULL  — when pushed (NULL = pending)
    active         BIT             — 0 means cancelled
    created_at     DATETIME2
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text

# Legacy db module — made importable via sys.path shim in main.py.
from db import session_scope  # type: ignore  # noqa: E402

log = logging.getLogger("reminders_service")

# Tolerance window for "not in the past" validation — accounts for clock drift
# between the LLM that parsed the natural-language time and the server.
_PAST_TOLERANCE = timedelta(seconds=60)


def _row_to_dict(m: Any) -> dict[str, Any]:
    return {
        "reminder_id": int(m["reminder_id"]),
        "title": m["title"],
        "body": m["body"],
        "scheduled_at": m["scheduled_at"].isoformat() if m["scheduled_at"] else None,
        "fired_at": m["fired_at"].isoformat() if m["fired_at"] else None,
        "active": bool(m["active"]) if m["active"] is not None else True,
        "created_at": m["created_at"].isoformat() if m["created_at"] else None,
    }


def create(
    title: str,
    scheduled_at: datetime,
    body: str | None = None,
) -> dict[str, Any]:
    """Insert one row. scheduled_at must not be more than 60s in the past."""
    t = (title or "").strip()
    if not t:
        return {"ok": False, "error": "title required"}
    if scheduled_at is None:
        return {"ok": False, "error": "scheduled_at required"}

    # Normalize to naive UTC (migration stores naive UTC).
    when = scheduled_at
    if when.tzinfo is not None:
        when = when.astimezone(tz=None).replace(tzinfo=None)

    now = datetime.now()
    if when < now - _PAST_TOLERANCE:
        return {"ok": False, "error": f"scheduled_at is in the past: {when.isoformat()}"}

    try:
        with session_scope() as s:
            result = s.execute(
                text(
                    "INSERT INTO UserReminder (title, body, scheduled_at) "
                    "OUTPUT INSERTED.reminder_id "
                    "VALUES (:title, :body, :when)"
                ),
                {"title": t[:200], "body": body, "when": when},
            )
            rid = result.scalar()
        return {
            "ok": True,
            "reminder_id": int(rid) if rid is not None else None,
            "scheduled_at": when.isoformat(),
        }
    except Exception as e:
        log.exception("reminders_service.create failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def list_all(include_fired: bool = False) -> list[dict[str, Any]]:
    """Return rows ordered by scheduled_at ASC."""
    sql = (
        "SELECT reminder_id, title, body, scheduled_at, fired_at, active, created_at "
        "FROM UserReminder "
    )
    if not include_fired:
        sql += "WHERE active = 1 AND fired_at IS NULL "
    sql += "ORDER BY scheduled_at ASC"

    with session_scope() as s:
        rows = s.execute(text(sql)).all()
        return [_row_to_dict(r._mapping) for r in rows]


def cancel(reminder_id: int) -> dict[str, Any]:
    """Soft-cancel: set active = 0."""
    try:
        with session_scope() as s:
            result = s.execute(
                text("UPDATE UserReminder SET active = 0 WHERE reminder_id = :rid"),
                {"rid": reminder_id},
            )
            if result.rowcount == 0:
                return {"ok": False, "error": f"reminder {reminder_id} not found"}
        return {"ok": True}
    except Exception as e:
        log.exception("reminders_service.cancel failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def fetch_due(now: datetime) -> list[dict[str, Any]]:
    """Rows where active=1 AND fired_at IS NULL AND scheduled_at <= :now."""
    sql = text(
        "SELECT reminder_id, title, body, scheduled_at, fired_at, active, created_at "
        "FROM UserReminder "
        "WHERE active = 1 AND fired_at IS NULL AND scheduled_at <= :now "
        "ORDER BY scheduled_at ASC"
    )
    # Ensure naive for comparison with the stored naive-UTC column.
    cmp_now = now.replace(tzinfo=None) if now.tzinfo is not None else now
    with session_scope() as s:
        rows = s.execute(sql, {"now": cmp_now}).all()
        return [_row_to_dict(r._mapping) for r in rows]


def mark_fired(reminder_id: int) -> None:
    """Stamp fired_at = utcnow(). Swallows errors (scheduler handles retries)."""
    try:
        with session_scope() as s:
            s.execute(
                text("UPDATE UserReminder SET fired_at = :now WHERE reminder_id = :rid"),
                {"now": datetime.now(), "rid": reminder_id},
            )
    except Exception:
        log.exception("reminders_service.mark_fired failed for reminder_id=%s", reminder_id)


def fetch_due_patient(now: datetime) -> list[dict[str, Any]]:
    """Patient reminders (Reminder JOIN LineBinding) where next_fire_at <= now."""
    sql = text(
        "SELECT r.reminder_id, r.patient_id, r.title, r.body, r.next_fire_at, r.repeat_rule, "
        "       lb.line_user_id "
        "FROM Reminder r "
        "JOIN LineBinding lb ON lb.patient_id = r.patient_id "
        "WHERE r.active = 1 AND r.next_fire_at <= :now "
        "ORDER BY r.next_fire_at ASC"
    )
    cmp_now = now.replace(tzinfo=None) if now.tzinfo is not None else now
    with session_scope() as s:
        rows = s.execute(sql, {"now": cmp_now}).all()
        return [
            {
                "reminder_id": int(r._mapping["reminder_id"]),
                "patient_id": int(r._mapping["patient_id"]),
                "title": r._mapping["title"],
                "body": r._mapping["body"],
                "next_fire_at": r._mapping["next_fire_at"].isoformat() if r._mapping["next_fire_at"] else None,
                "repeat_rule": r._mapping["repeat_rule"],
                "line_user_id": r._mapping["line_user_id"],
            }
            for r in rows
        ]


def mark_patient_fired(reminder_id: int, repeat_rule: str | None) -> None:
    """Stamp last_sent_at; deactivate one-shot reminders or advance next_fire_at for repeats."""
    try:
        now_dt = datetime.now()
        with session_scope() as s:
            rule = (repeat_rule or "").lower().strip()
            days = {"daily": 1, "weekly": 7, "monthly": 30}.get(rule)
            if days:
                s.execute(
                    text(
                        "UPDATE Reminder SET last_sent_at = :now, "
                        "next_fire_at = DATEADD(day, :days, next_fire_at) "
                        "WHERE reminder_id = :rid"
                    ),
                    {"now": now_dt, "days": days, "rid": reminder_id},
                )
            else:
                s.execute(
                    text(
                        "UPDATE Reminder SET last_sent_at = :now, active = 0 "
                        "WHERE reminder_id = :rid"
                    ),
                    {"now": now_dt, "rid": reminder_id},
                )
    except Exception:
        log.exception("reminders_service.mark_patient_fired failed for reminder_id=%s", reminder_id)


__all__ = [
    "create",
    "list_all",
    "cancel",
    "fetch_due",
    "mark_fired",
    "fetch_due_patient",
    "mark_patient_fired",
]
