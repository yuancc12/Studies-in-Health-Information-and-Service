"""System-level views: agent activity timeline, DB health.

Auth: super_admin only — these expose cross-tenant activity + infra state.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query

from dependencies.auth import require_super_admin
from services import db_service

# Legacy
from db import check_connection  # type: ignore

log = logging.getLogger("system_router")
router = APIRouter()


@router.get("/agent-activity")
def agent_activity(
    limit: int = Query(50, ge=1, le=200),
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    """Autonomous AgentAction history + status counts."""
    log.info("system.agent_activity user_id=%s limit=%s", user["user_id"], limit)
    return db_service.list_agent_activity(limit=limit)


@router.get("/db-health")
def db_health(user: dict[str, Any] = Depends(require_super_admin)) -> dict:
    ok, detail = check_connection()
    log.info("system.db_health user_id=%s ok=%s", user["user_id"], ok)
    return {"ok": ok, "detail": detail}


@router.get("/users")
def list_users(user: dict[str, Any] = Depends(require_super_admin)) -> dict:
    """Admin UI — super_admin can list all user accounts."""
    from services import users_service
    return {"items": users_service.list_users()}
