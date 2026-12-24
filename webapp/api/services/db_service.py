"""Thin wrapper around legacy `browser-agent-test/db.py` + agent_tools.

Everything here is a pass-through so routers don't import legacy modules
directly — making it easier to swap the legacy backend later.

Legacy imports work because `main.py` prepends `browser-agent-test/` to
sys.path before this module loads.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

log = logging.getLogger("db_service")

# Legacy imports
from db import (  # type: ignore  # noqa: E402
    AgentAction,
    Alert,
    Conversation,
    LineBinding,
    Message,
    Patient,
    Reminder,
    audit,
    session_scope,
)

import agent_tools  # type: ignore  # noqa: E402
import shift_brief  # type: ignore  # noqa: E402

from sqlalchemy import text  # noqa: E402


# ─── Patient ownership helpers ─────────────────────────────────────────────
def get_patient_assigned_user(patient_id: int) -> int | None:
    """Return (patient_exists, assigned_user_id_or_None) in one trip is more
    useful — but routers only need the second value, so we also expose
    `patient_exists` as a thin helper below. Returns None if the row is
    missing or unassigned (callers disambiguate with `patient_exists`)."""
    with session_scope() as s:
        row = s.execute(
            text("SELECT assigned_user_id FROM Patient WHERE patient_id = :pid"),
            {"pid": patient_id},
        ).first()
        if row is None:
            return None
        val = row._mapping["assigned_user_id"]
        return int(val) if val is not None else None


def patient_exists(patient_id: int) -> bool:
    with session_scope() as s:
        row = s.execute(
            text("SELECT 1 FROM Patient WHERE patient_id = :pid"),
            {"pid": patient_id},
        ).first()
        return row is not None


def _assigned_patient_ids(user_id: int) -> set[int]:
    with session_scope() as s:
        rows = s.execute(
            text("SELECT patient_id FROM Patient WHERE assigned_user_id = :uid"),
            {"uid": user_id},
        ).all()
        return {int(r._mapping["patient_id"]) for r in rows}


def assign_patient(patient_id: int, user_id: int | None) -> dict:
    """Admin-only: set Patient.assigned_user_id. Pass None to unassign."""
    try:
        with session_scope() as s:
            # Validate patient exists
            exists = s.execute(
                text("SELECT 1 FROM Patient WHERE patient_id = :pid"),
                {"pid": patient_id},
            ).first()
            if exists is None:
                return {"ok": False, "error": f"patient {patient_id} not found"}
            # Validate user (if provided) exists and is a staff/admin
            if user_id is not None:
                u = s.execute(
                    text("SELECT role, is_active FROM Users WHERE user_id = :uid"),
                    {"uid": user_id},
                ).first()
                if u is None:
                    return {"ok": False, "error": f"user {user_id} not found"}
            s.execute(
                text("UPDATE Patient SET assigned_user_id = :uid WHERE patient_id = :pid"),
                {"uid": user_id, "pid": patient_id},
            )
        audit("patient_assign", patient_id=patient_id, actor=f"user:{user_id}")
        return {"ok": True}
    except Exception as e:
        log.exception("assign_patient failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# ─── Patients ──────────────────────────────────────────────────────────────
def list_patients(
    q: str = "",
    status: str = "all",
    assigned_user_id: int | None = None,
    tier: str = "",
) -> list[dict]:
    """If `assigned_user_id` is given, only patients assigned to that user are
    returned (used for staff role). Pass None for admin+ (see everything).
    tier: "high"|"medium"|"low"|"unassessed"|"" (empty = all)."""
    with session_scope() as s:
        qs = s.query(Patient)
        if q.strip():
            like = f"%{q.strip()}%"
            from sqlalchemy import or_
            qs = qs.filter(or_(
                Patient.patient_no.ilike(like),
                Patient.name.ilike(like),
                Patient.phone.ilike(like),
            ))
        if status == "active":
            qs = qs.filter(Patient.is_active == True)  # noqa: E712
        elif status == "inactive":
            qs = qs.filter(Patient.is_active == False)  # noqa: E712
        rows = qs.order_by(Patient.patient_id).all()
        binding_ids = {
            b.patient_id for b in s.query(LineBinding).all()
        }

        assign_rows = s.execute(
            text("""
                SELECT p.patient_id, p.assigned_user_id,
                       COALESCE(u.display_name, u.username) AS assigned_display_name
                FROM Patient p
                LEFT JOIN Users u ON u.user_id = p.assigned_user_id
            """)
        ).all()
        assign_map: dict[int, dict] = {
            int(r._mapping["patient_id"]): {
                "user_id": int(r._mapping["assigned_user_id"]) if r._mapping["assigned_user_id"] is not None else None,
                "display_name": r._mapping["assigned_display_name"],
            }
            for r in assign_rows
        }

        # Fetch latest risk tier per patient in one query
        tier_rows = s.execute(text("""
            SELECT prs.patient_id, prs.tier
            FROM dbo.PatientRiskScore prs
            WHERE prs.created_at = (
                SELECT MAX(prs2.created_at)
                FROM dbo.PatientRiskScore prs2
                WHERE prs2.patient_id = prs.patient_id
            )
        """)).all()
        tier_map: dict[int, str] = {
            int(r._mapping["patient_id"]): str(r._mapping["tier"])
            for r in tier_rows
        }

        out: list[dict] = []
        for p in rows:
            owner = assign_map.get(p.patient_id, {"user_id": None, "display_name": None})
            if assigned_user_id is not None and owner["user_id"] != assigned_user_id:
                continue
            patient_tier = tier_map.get(p.patient_id, "unassessed")
            if tier and tier != patient_tier:
                continue
            out.append({
                "patient_id": p.patient_id,
                "patient_no": p.patient_no,
                "name": p.name,
                "dob": p.dob.isoformat() if p.dob else None,
                "id_last4": p.id_last4,
                "phone": p.phone,
                "is_active": bool(p.is_active),
                "line_bound": p.patient_id in binding_ids,
                "assigned_user_id": owner["user_id"],
                "assigned_display_name": owner["display_name"],
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "risk_tier": patient_tier,
            })
        return out


def get_patient(patient_id: int) -> dict | None:
    return agent_tools.get_patient_summary(patient_id)


def create_patient(
    patient_no: str,
    name: str,
    dob: str | None = None,
    id_last4: str | None = None,
    phone: str | None = None,
) -> dict:
    try:
        with session_scope() as s:
            if s.query(Patient).filter(Patient.patient_no == patient_no).first():
                return {"ok": False, "error": f"病號 {patient_no} 已存在"}
            dob_val: date | None = None
            if dob:
                try:
                    dob_val = date.fromisoformat(dob)
                except Exception:
                    return {"ok": False, "error": f"dob 格式錯誤: {dob}"}
            p = Patient(
                patient_no=patient_no.strip(),
                name=name.strip(),
                dob=dob_val,
                id_last4=(id_last4 or "").strip() or None,
                phone=(phone or "").strip() or None,
            )
            s.add(p)
            s.flush()
            new_id = p.patient_id
        audit("patient_create", patient_id=new_id, actor="api")
        return {"ok": True, "patient_id": new_id}
    except Exception as e:
        log.exception("create_patient failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def update_patient(patient_id: int, **fields) -> dict:
    try:
        with session_scope() as s:
            p = s.get(Patient, patient_id)
            if not p:
                return {"ok": False, "error": f"patient {patient_id} not found"}
            if "name" in fields and fields["name"]:
                p.name = fields["name"].strip()
            if "dob" in fields:
                if fields["dob"]:
                    try:
                        p.dob = date.fromisoformat(fields["dob"])
                    except Exception:
                        return {"ok": False, "error": f"dob 格式錯誤: {fields['dob']}"}
                else:
                    p.dob = None
            if "id_last4" in fields:
                p.id_last4 = (fields["id_last4"] or "").strip() or None
            if "phone" in fields:
                p.phone = (fields["phone"] or "").strip() or None
            if "is_active" in fields:
                p.is_active = bool(fields["is_active"])
            p.updated_at = datetime.now()
        audit("patient_update", patient_id=patient_id, actor="api")
        return {"ok": True}
    except Exception as e:
        log.exception("update_patient failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def delete_patient(patient_id: int) -> dict:
    """Soft-delete via is_active=False (keeps historical data intact)."""
    return update_patient(patient_id, is_active=False)


def patient_chat_history(patient_id: int, limit: int = 50) -> list[dict]:
    return agent_tools.get_recent_messages(patient_id, limit=limit)


def patient_alerts(patient_id: int, limit: int = 50) -> list[dict]:
    return agent_tools.list_alerts(status="all", patient_id=patient_id, limit=limit)


def patient_brief(patient_id: int) -> dict:
    """Patient card used for the detail view."""
    summary = agent_tools.get_patient_summary(patient_id)
    if summary.get("error"):
        return summary
    recent_msgs = agent_tools.get_recent_messages(patient_id, limit=10)
    recent_alerts = agent_tools.list_alerts(status="all", patient_id=patient_id, limit=10)
    return {
        **summary,
        "recent_messages": recent_msgs,
        "recent_alerts": recent_alerts,
    }


# ─── Alerts ────────────────────────────────────────────────────────────────
def list_alerts(
    status: str = "new",
    severity: str | None = None,
    patient_id: int | None = None,
    limit: int = 50,
    assigned_user_id: int | None = None,
) -> list[dict]:
    """When `assigned_user_id` is set, filter alerts to only those whose
    Patient.assigned_user_id matches (used for staff). Admin+ passes None."""
    rows = agent_tools.list_alerts(
        status=status, severity=severity, patient_id=patient_id, limit=limit,
    )
    if assigned_user_id is None:
        return rows
    allowed = _assigned_patient_ids(assigned_user_id)
    return [r for r in rows if r.get("patient_id") in allowed]


def ack_alert(alert_id: int, notes: str = "", actor: str = "api") -> dict:
    return agent_tools.ack_alert(alert_id=alert_id, notes=notes, actor=actor)


def get_alert_detail(alert_id: int) -> dict:
    return agent_tools.get_alert_detail(alert_id)


# ─── Shift brief ───────────────────────────────────────────────────────────
def shift_snapshot(hours_back: int = 8) -> dict:
    return agent_tools.shift_snapshot(hours_back=hours_back)


def generate_shift_brief(hours_back: int = 8) -> dict:
    """Returns {markdown, snapshot, generated_at}."""
    md, snap = shift_brief._generate_brief(hours_back=hours_back)
    return {
        "markdown": md,
        "snapshot": snap,
        "generated_at": datetime.now().isoformat(),
    }


# ─── Agent activity ────────────────────────────────────────────────────────
def list_agent_activity(limit: int = 50) -> dict:
    with session_scope() as s:
        rows = (
            s.query(AgentAction, Patient, Alert)
            .join(Patient, AgentAction.patient_id == Patient.patient_id)
            .outerjoin(Alert, AgentAction.alert_id == Alert.alert_id)
            .order_by(AgentAction.agent_action_id.desc())
            .limit(limit)
            .all()
        )
        activity = [
            {
                "action_id": a.agent_action_id,
                "alert_id": a.alert_id,
                "patient_id": a.patient_id,
                "patient_name": p.name,
                "patient_no": p.patient_no,
                "severity": a.severity,
                "status": a.status,
                "plan": a.plan,
                "trace": a.trace,
                "final_summary": a.final_summary,
                "model": a.model,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "finished_at": a.finished_at.isoformat() if a.finished_at else None,
                "alert_summary": al.summary if al else None,
            }
            for a, p, al in rows
        ]

        running = s.query(AgentAction).filter(AgentAction.status == "running").count()
        completed = s.query(AgentAction).filter(AgentAction.status == "completed").count()
        failed = s.query(AgentAction).filter(AgentAction.status == "failed").count()
        total = s.query(AgentAction).count()

    return {
        "counts": {
            "running": running,
            "completed": completed,
            "failed": failed,
            "total": total,
        },
        "items": activity,
    }
