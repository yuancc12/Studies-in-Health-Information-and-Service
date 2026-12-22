"""Self-reminder endpoints (UserReminder table).

One-user system: all reminders push to LINE_DEFAULT_USER_ID at fire time.
Any authenticated user can list/create/cancel.

Endpoints:
    GET    /api/reminders?include_fired=false  — list
    POST   /api/reminders                      — create
    DELETE /api/reminders/{id}                 — cancel (soft)
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user
from services import reminders_service

log = logging.getLogger("reminders_router")
router = APIRouter()


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    scheduled_at: datetime
    body: str | None = Field(None, max_length=4000)


@router.get("")
def list_reminders(
    include_fired: bool = Query(False),
    _: dict[str, Any] = Depends(get_current_user),
) -> dict:
    return {"items": reminders_service.list_all(include_fired=include_fired)}


@router.post("", status_code=201)
def create_reminder(
    req: ReminderCreate,
    actor: dict[str, Any] = Depends(get_current_user),
) -> dict:
    result = reminders_service.create(
        title=req.title,
        scheduled_at=req.scheduled_at,
        body=req.body,
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "create failed"))
    log.info(
        "reminders.create actor=%s reminder_id=%s at=%s",
        actor.get("user_id"), result.get("reminder_id"), result.get("scheduled_at"),
    )
    return result


@router.delete("/{reminder_id}")
def cancel_reminder(
    reminder_id: int,
    actor: dict[str, Any] = Depends(get_current_user),
) -> dict:
    result = reminders_service.cancel(reminder_id)
    if not result.get("ok"):
        err = result.get("error", "cancel failed")
        if "not found" in err:
            raise HTTPException(404, err)
        raise HTTPException(400, err)
    log.info("reminders.cancel actor=%s reminder_id=%s", actor.get("user_id"), reminder_id)
    return result
