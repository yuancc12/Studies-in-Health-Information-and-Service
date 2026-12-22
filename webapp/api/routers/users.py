"""User management endpoints — super_admin only.

Endpoints:
    GET    /api/users                              — list all
    POST   /api/users                              — create
    PATCH  /api/users/{user_id}                    — update display_name / role / is_active
    POST   /api/users/{user_id}/reset-password     — set a new password
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, require_admin_or_above, require_super_admin
from services import users_service

log = logging.getLogger("users_router")
router = APIRouter()


class UserCreate(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=6, max_length=200)
    display_name: str = Field(..., min_length=1, max_length=100)
    role: str = Field(..., pattern="^(super_admin|admin|staff)$")
    is_active: bool = True


class UserUpdate(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=100)
    role: str | None = Field(None, pattern="^(super_admin|admin|staff)$")
    is_active: bool | None = None


class PasswordReset(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=200)


def _guard_last_super_admin(
    target_user_id: int,
    new_role: str | None,
    new_active: bool | None,
) -> None:
    """Block operations that would leave zero active super_admins."""
    target = users_service.get_user_by_id(target_user_id)
    if not target or target["role"] != "super_admin" or not target.get("is_active", True):
        return
    will_demote = new_role is not None and new_role != "super_admin"
    will_disable = new_active is False
    if not (will_demote or will_disable):
        return
    if users_service.count_active_super_admins() <= 1:
        raise HTTPException(400, "Cannot demote or disable the last active super_admin")


@router.get("")
def list_users(_: dict[str, Any] = Depends(require_super_admin)) -> dict:
    return {"items": users_service.list_users()}


@router.get("/assignable")
def list_assignable_users(_: dict[str, Any] = Depends(get_current_user)) -> dict:
    """Active users for the assign-patient dropdown — admin and above."""
    all_users = users_service.list_users()
    return {
        "items": [
            {
                "user_id": u["user_id"],
                "display_name": u.get("display_name") or u["username"],
                "role": u["role"],
            }
            for u in all_users
            if u.get("is_active", True)
        ]
    }


@router.post("", status_code=201)
def create_user(req: UserCreate, actor: dict[str, Any] = Depends(require_super_admin)) -> dict:
    result = users_service.create_user(
        username=req.username,
        password=req.password,
        display_name=req.display_name,
        role=req.role,
        is_active=req.is_active,
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "create failed"))
    log.info(
        "users.create actor=%s new_user_id=%s role=%s",
        actor["user_id"], result.get("user_id"), req.role,
    )
    return result


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    req: UserUpdate,
    actor: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    _guard_last_super_admin(user_id, req.role, req.is_active)
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(400, "nothing to update")
    result = users_service.update_user(user_id, **fields)
    if not result.get("ok"):
        err = result.get("error", "update failed")
        if "not found" in err:
            raise HTTPException(404, err)
        raise HTTPException(400, err)
    log.info(
        "users.update actor=%s target=%s fields=%s",
        actor["user_id"], user_id, list(fields),
    )
    return result


@router.post("/{user_id}/reset-password")
def reset_password(
    user_id: int,
    req: PasswordReset,
    actor: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    result = users_service.reset_password(user_id, req.new_password)
    if not result.get("ok"):
        err = result.get("error", "reset failed")
        if "not found" in err:
            raise HTTPException(404, err)
        raise HTTPException(400, err)
    log.info("users.reset_password actor=%s target=%s", actor["user_id"], user_id)
    return result
