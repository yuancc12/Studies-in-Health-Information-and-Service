"""Auth endpoints: login, me, logout.

JWT is stateless so logout is a no-op server-side — the frontend drops
the stored token/cookie.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user
from services.auth_service import create_access_token, verify_password
from services import users_service

log = logging.getLogger("auth_router")

router = APIRouter()


# ─── schemas ───────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1, max_length=200)


class UserOut(BaseModel):
    user_id: int
    username: str
    role: str
    display_name: str | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ─── routes ────────────────────────────────────────────────────────────────
@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request) -> LoginResponse:
    ip = request.client.host if request.client else "-"
    uname = req.username.strip().lower()

    user = users_service.get_user_by_username(uname)
    if not user:
        log.info("auth.login_fail reason=no_user username=%s ip=%s", uname, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")

    if not user.get("is_active", True):
        log.info(
            "auth.login_fail reason=inactive user_id=%s username=%s ip=%s",
            user["user_id"], uname, ip,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is disabled")

    if not verify_password(req.password, user["password_hash"] or ""):
        log.info(
            "auth.login_fail reason=bad_password user_id=%s username=%s ip=%s",
            user["user_id"], uname, ip,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")

    users_service.update_last_login(user["user_id"])

    token = create_access_token(
        user_id=user["user_id"],
        username=user["username"],
        role=user["role"],
    )
    log.info(
        "auth.login_ok user_id=%s username=%s role=%s ip=%s",
        user["user_id"], user["username"], user["role"], ip,
    )
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        user=UserOut(
            user_id=user["user_id"],
            username=user["username"],
            role=user["role"],
            display_name=user.get("display_name"),
        ),
    )


@router.get("/me", response_model=UserOut)
def me(user: dict[str, Any] = Depends(get_current_user)) -> UserOut:
    return UserOut(
        user_id=user["user_id"],
        username=user["username"],
        role=user["role"],
        display_name=user.get("display_name"),
    )


@router.post("/logout")
def logout(request: Request) -> dict:
    """JWT is stateless — frontend simply drops the token.
    We still log the intent so audit trails have a 'logged out' marker."""
    auth_hdr = request.headers.get("authorization", "")
    log.info("auth.logout had_token=%s", bool(auth_hdr))
    return {"ok": True, "detail": "Client should drop its token."}
