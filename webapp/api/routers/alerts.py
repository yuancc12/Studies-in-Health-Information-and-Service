"""Alerts list + ack + shift brief.

Auth:
    - staff → sees/acks only alerts tied to patients they are assigned to
    - admin / super_admin → unrestricted
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from dependencies.auth import get_current_user, is_admin_or_above
from services import db_service

log = logging.getLogger("alerts_router")
router = APIRouter()


class AckRequest(BaseModel):
    notes: str = ""
    actor: str = "api"


def _staff_can_see(patient_id: int | None, user: dict[str, Any]) -> bool:
    if is_admin_or_above(user):
        return True
    if patient_id is None:
        return False
    owner = db_service.get_patient_assigned_user(patient_id)
    return owner == user["user_id"]


@router.get("")
def list_alerts(
    status: str = Query("new", pattern="^(new|acked|dismissed|all)$"),
    severity: str | None = Query(None, pattern="^(info|warning|urgent)$"),
    patient_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    assigned = None if is_admin_or_above(user) else user["user_id"]
    return db_service.list_alerts(
        status=status, severity=severity, patient_id=patient_id,
        limit=limit, assigned_user_id=assigned,
    )


@router.get("/brief/snapshot")
def snapshot(
    hours_back: int = Query(8, ge=1, le=72),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    """Raw data for the shift brief (no LLM call)."""
    # Shift brief is a team-wide roll-up; admin+ only.
    if not is_admin_or_above(user):
        raise HTTPException(403, "Shift brief is admin-only")
    return db_service.shift_snapshot(hours_back=hours_back)


@router.post("/brief/generate")
def generate_brief(
    hours_back: int = Query(8, ge=1, le=72),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    """AI-written shift brief markdown + raw snapshot."""
    if not is_admin_or_above(user):
        raise HTTPException(403, "Shift brief is admin-only")
    return db_service.generate_shift_brief(hours_back=hours_back)


@router.get("/{alert_id}")
def alert_detail(
    alert_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    row = db_service.get_alert_detail(alert_id)
    if row.get("error"):
        raise HTTPException(404, row["error"])
    if not _staff_can_see(row.get("patient_id"), user):
        log.info(
            "alerts.forbidden user_id=%s alert_id=%s patient_id=%s",
            user["user_id"], alert_id, row.get("patient_id"),
        )
        raise HTTPException(403, "You are not assigned to this patient")
    return row


@router.post("/{alert_id}/ack")
def ack(
    alert_id: int,
    req: AckRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    # Scope check — load the alert first so we know which patient it's tied to.
    row = db_service.get_alert_detail(alert_id)
    if row.get("error"):
        raise HTTPException(404, row["error"])
    if not _staff_can_see(row.get("patient_id"), user):
        log.info(
            "alerts.ack_forbidden user_id=%s alert_id=%s patient_id=%s",
            user["user_id"], alert_id, row.get("patient_id"),
        )
        raise HTTPException(403, "You are not assigned to this patient")

    actor = req.actor or f"user:{user['user_id']}:{user['username']}"
    result = db_service.ack_alert(alert_id=alert_id, notes=req.notes, actor=actor)
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "ack failed"))
    log.info("alerts.ack user_id=%s alert_id=%s", user["user_id"], alert_id)
    return result
