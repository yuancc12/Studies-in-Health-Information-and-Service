"""Patient CRUD + per-patient read views (chat history, alerts, brief).

Auth model:
    - staff       → sees only patients where Patient.assigned_user_id == self.user_id
    - admin / super_admin → sees all; can create / update / assign
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from dependencies.auth import (
    get_current_user,
    is_admin_or_above,
    require_admin_or_above,
)
from services import db_service

log = logging.getLogger("patients_router")
router = APIRouter()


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
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    assigned = None if is_admin_or_above(user) else user["user_id"]
    return db_service.list_patients(q=q, status=status, assigned_user_id=assigned)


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
