"""Patient CRUD + per-patient read views (chat history, alerts, brief).

Auth model:
    - staff       → sees only patients where Patient.assigned_user_id == self.user_id
    - admin / super_admin → sees all; can create / update / assign
"""
from __future__ import annotations

import logging
import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from dependencies.auth import (
    get_current_user,
    is_admin_or_above,
    require_admin_or_above,
    require_any_authenticated,
)
from services import db_service

# Legacy module — sys.path shim is applied in main.py
from agent_tools import confirm_line_push, propose_line_push  # type: ignore

log = logging.getLogger("patients_router")
router = APIRouter()
_batch_lock = threading.Lock()


# ─── schemas ───────────────────────────────────────────────────────────────
class PatientCreate(BaseModel):
    patient_no: str = Field(..., max_length=50)
    name: str = Field(..., max_length=50)
    dob: str | None = Field(None, description="ISO date YYYY-MM-DD")
    id_last4: str | None = Field(None, max_length=4)
    phone: str | None = Field(None, max_length=20)


class PatientUpdate(BaseModel):
    name: str | None = None
    dob: str | None = None
    id_last4: str | None = None
    phone: str | None = None
    is_active: bool | None = None


class AssignRequest(BaseModel):
    user_id: int | None = Field(None, description="Pass null to unassign")


class LinePushRequest(BaseModel):
    text: str = Field(..., max_length=1000)


# ─── helpers ───────────────────────────────────────────────────────────────
def _require_patient_access(patient_id: int, user: dict[str, Any], request: Request) -> None:
    """Admin+ bypass; staff only if they own this patient. Raises 403/404."""
    if is_admin_or_above(user):
        if not db_service.patient_exists(patient_id):
            raise HTTPException(404, f"patient {patient_id} not found")
        return
    owner = db_service.get_patient_assigned_user(patient_id)
    if owner is None:
        if not db_service.patient_exists(patient_id):
            raise HTTPException(404, f"patient {patient_id} not found")
        # Exists but unassigned → staff can't see it.
        log.info(
            "patients.forbidden user_id=%s patient_id=%s reason=unassigned path=%s",
            user["user_id"], patient_id, request.url.path,
        )
        raise HTTPException(403, "You are not assigned to this patient")
    if owner != user["user_id"]:
        log.info(
            "patients.forbidden user_id=%s patient_id=%s owner=%s path=%s",
            user["user_id"], patient_id, owner, request.url.path,
        )
        raise HTTPException(403, "You are not assigned to this patient")


# ─── routes ────────────────────────────────────────────────────────────────
@router.get("")
def list_patients(
    q: str = Query("", description="patient_no / name / phone search"),
    status: str = Query("all", pattern="^(all|active|inactive)$"),
    tier: str = Query("", description="risk tier filter: high|medium|low|unassessed|empty=all"),
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    assigned = None if is_admin_or_above(user) else user["user_id"]
    return db_service.list_patients(q=q, status=status, assigned_user_id=assigned, tier=tier)


@router.post("")
def create_patient(
    req: PatientCreate,
    user: dict[str, Any] = Depends(require_admin_or_above),
) -> dict:
    result = db_service.create_patient(
        patient_no=req.patient_no,
        name=req.name,
        dob=req.dob,
        id_last4=req.id_last4,
        phone=req.phone,
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "create failed"))
    log.info("patients.create user_id=%s patient_id=%s", user["user_id"], result.get("patient_id"))
    return result


@router.get("/{patient_id}")
def get_patient(
    patient_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    _require_patient_access(patient_id, user, request)
    row = db_service.get_patient(patient_id)
    if row.get("error"):
        raise HTTPException(404, row["error"])
    return row


@router.patch("/{patient_id}")
def update_patient(
    patient_id: int,
    req: PatientUpdate,
    user: dict[str, Any] = Depends(require_admin_or_above),
) -> dict:
    fields = {k: v for k, v in req.model_dump().items() if v is not None}
    result = db_service.update_patient(patient_id, **fields)
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "update failed"))
    log.info("patients.update user_id=%s patient_id=%s fields=%s",
             user["user_id"], patient_id, list(fields))
    return result


@router.delete("/{patient_id}")
def delete_patient(
    patient_id: int,
    user: dict[str, Any] = Depends(require_admin_or_above),
) -> dict:
    """Soft-delete (sets is_active=False). Hard delete isn't exposed."""
    log.info("patients.delete user_id=%s patient_id=%s", user["user_id"], patient_id)
    return db_service.delete_patient(patient_id)


@router.post("/{patient_id}/assign")
def assign_patient(
    patient_id: int,
    req: AssignRequest,
    user: dict[str, Any] = Depends(require_admin_or_above),
) -> dict:
    result = db_service.assign_patient(patient_id, req.user_id)
    if not result.get("ok"):
        err = result.get("error", "assign failed")
        if "not found" in err:
            raise HTTPException(404, err)
        raise HTTPException(400, err)
    log.info(
        "patients.assign actor=%s patient_id=%s new_owner=%s",
        user["user_id"], patient_id, req.user_id,
    )
    return result


@router.get("/{patient_id}/chat")
def patient_chat(
    patient_id: int,
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    _require_patient_access(patient_id, user, request)
    return db_service.patient_chat_history(patient_id, limit=limit)


@router.get("/{patient_id}/alerts")
def patient_alerts(
    patient_id: int,
    request: Request,
    limit: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    _require_patient_access(patient_id, user, request)
    return db_service.patient_alerts(patient_id, limit=limit)


@router.get("/{patient_id}/brief")
def patient_brief(
    patient_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    _require_patient_access(patient_id, user, request)
    row = db_service.patient_brief(patient_id)
    if row.get("error"):
        raise HTTPException(404, row["error"])
    return row


@router.post("/{patient_id}/line-push")
def patient_line_push(
    patient_id: int,
    req: LinePushRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    """Send a free-form LINE text message to this patient and log it to chat history.

    Thin wrapper around `agent_tools.propose_line_push` (which resolves the
    patient's LineBinding) + `confirm_line_push` (which dispatches + logs to
    the Message table so the chat tab reflects the staff reply on next fetch).
    """
    _require_patient_access(patient_id, user, request)

    text = (req.text or "").strip()
    if not text:
        raise HTTPException(400, "回覆內容不可為空")

    proposal_result = propose_line_push(patient_id=patient_id, text=text, reason="staff_direct")
    if not proposal_result.get("ok"):
        err = proposal_result.get("error", "proposal failed")
        log.info(
            "patients.line_push user_id=%s patient_id=%s ok=False detail=%s",
            user["user_id"], patient_id, err,
        )
        raise HTTPException(400, err)

    proposal = proposal_result["proposal"]
    actor = f"user:{user['user_id']}:{user.get('username') or ''}"
    result = confirm_line_push(proposal, actor=actor)

    ok = bool(result.get("ok"))
    log.info(
        "patients.line_push user_id=%s patient_id=%s ok=%s detail=%s",
        user["user_id"], patient_id, ok, result.get("detail") or result.get("error"),
    )
    if not ok:
        raise HTTPException(400, result.get("error", "push failed"))
    return {"ok": True, "detail": result.get("detail", "sent")}


@router.post("/{patient_id}/analyze", status_code=200)
def analyze_patient_signal(
    patient_id: int,
    request: Request,
    user: dict = Depends(require_any_authenticated),
):
    """LLM-based short-term deterioration signal + contact timing."""
    _require_patient_access(patient_id, user, request)
    try:
        from deterioration_service import analyze_patient
        return analyze_patient(patient_id)
    except Exception as exc:
        log.exception("analyze_patient_signal failed")
        raise HTTPException(500, detail="分析失敗，請稍後再試")


@router.post("/batch-risk", status_code=200)
def batch_risk_all(
    user: dict = Depends(require_admin_or_above),
):
    """Score all active patients using age + diagnosis count; rest use medians."""
    if not _batch_lock.acquire(blocking=False):
        raise HTTPException(409, "批次評估進行中，請稍後再試")
    try:
        return _batch_risk_all_inner(user)
    finally:
        _batch_lock.release()


def _batch_risk_all_inner(user: dict) -> dict:
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parents[3] / "browser-agent-test"))
    from risk_api import score as _score
    from services import risk_service
    from db import engine
    from sqlalchemy import text as sql_text
    from datetime import date

    def _age(dob):
        if not dob:
            return 61  # median
        try:
            today = date.today()
            d = dob if hasattr(dob, "year") else date.fromisoformat(str(dob))
            age = today.year - d.year - ((today.month, today.day) < (d.month, d.day))
            return max(18, min(95, int(age)))
        except Exception:
            return 61

    # Fetch all active patients + their active/suspected diagnosis counts
    with engine.connect() as conn:
        rows = conn.execute(sql_text(
            "SELECT p.patient_id, p.dob, "
            "ISNULL((SELECT COUNT(*) FROM PatientDiagnosis d "
            "  WHERE d.patient_id = p.patient_id "
            "  AND d.dx_type IN ('active','suspected')), 0) AS n_chronic "
            "FROM Patient p WHERE p.is_active = 1"
        )).fetchall()

    try:
        from risk_api import MODEL_CARD as _MC  # type: ignore
        _model_version = _MC.get("name", "unknown")
    except Exception:
        _model_version = "unknown"

    counts = {"high": 0, "medium": 0, "low": 0}
    errors = 0
    processed = 0
    for r in rows:
        try:
            pid = r.patient_id
            age = _age(r.dob)
            n_chronic = min(int(r.n_chronic), 6)
            vals = {
                "AGEY1X": age, "N_CHRONIC": n_chronic,
                "ERTOTY1": 0, "OBTOTVY1": 5, "RTHLTH1": 3, "TOTEXPY1": 4138.0,
            }
            result = _score(vals, sensitivity=0.80)
            risk_service.save_patient_risk(
                patient_id=pid,
                risk_score=result["risk"],
                tier=result["tier"],
                sensitivity=0.80,
                feature_values=vals,
                drivers=result.get("drivers", []),
                computed_by=user.get("user_id"),
                model_version=_model_version,
            )
            counts[result["tier"]] += 1
            processed += 1
        except Exception as exc:
            log.warning("batch_risk patient_id=%s error=%s", r.patient_id, exc)
            errors += 1

    log.info("batch_risk user_id=%s processed=%s high=%s medium=%s low=%s errors=%s",
             user["user_id"], processed, counts["high"], counts["medium"], counts["low"], errors)
    return {
        "processed": processed,
        "high": counts["high"],
        "medium": counts["medium"],
        "low": counts["low"],
        "errors": errors,
    }
