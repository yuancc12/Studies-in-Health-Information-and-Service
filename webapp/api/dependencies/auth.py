"""FastAPI auth dependencies.

Exposes:
    oauth2_scheme             — bearer token extractor
    get_current_user          — decode JWT, hydrate user dict
    require_any_authenticated — any logged-in, active user
    require_admin_or_above    — role in {'admin', 'super_admin'}
    require_super_admin       — role == 'super_admin'

On failure:
    401 → missing / invalid / expired token, inactive user
    403 → valid token but insufficient role
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer

from services.auth_service import JWTError, decode_access_token
from services.users_service import get_user_by_id

log = logging.getLogger("auth_dep")

# tokenUrl is for OpenAPI docs only; the actual login lives at /api/auth/login.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def _client_ip(request: Request | None) -> str:
    if request is None:
        return "-"
    client = request.client
    return client.host if client else "-"


def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
) -> dict[str, Any]:
    """Decode the Bearer token and load the matching active user row."""
    if not token:
        log.info("auth.missing_token path=%s ip=%s", request.url.path, _client_ip(request))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(token)
    except JWTError as e:
        log.info("auth.bad_token path=%s ip=%s err=%s", request.url.path, _client_ip(request), e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    sub = payload.get("sub")
    try:
        user_id = int(sub) if sub is not None else None
    except (TypeError, ValueError):
        user_id = None
    if user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Malformed token payload")

    user = get_user_by_id(user_id)
    if not user:
        log.info("auth.user_gone user_id=%s path=%s", user_id, request.url.path)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no longer exists")
    if not user.get("is_active", True):
        log.info("auth.user_inactive user_id=%s path=%s", user_id, request.url.path)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User is disabled")

    # Prefer the role embedded in the JWT (matches what the token was issued with),
    # but fall back to the DB value. Keep both views consistent to prevent stale-JWT
    # privilege escalation if role was downgraded in DB.
    db_role = user.get("role")
    token_role = payload.get("role")
    if db_role != token_role:
        log.info(
            "auth.role_drift user_id=%s token_role=%s db_role=%s — using DB value",
            user_id, token_role, db_role,
        )

    # Strip the password hash before anything hits a route handler.
    user.pop("password_hash", None)
    return user


def require_any_authenticated(
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return user


def require_admin_or_above(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if user.get("role") not in ("admin", "super_admin"):
        log.info(
            "auth.forbidden user_id=%s role=%s path=%s need=admin+",
            user.get("user_id"), user.get("role"), request.url.path,
        )
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin role required")
    return user


def require_super_admin(
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    if user.get("role") != "super_admin":
        log.info(
            "auth.forbidden user_id=%s role=%s path=%s need=super_admin",
            user.get("user_id"), user.get("role"), request.url.path,
        )
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Super-admin role required")
    return user


def is_admin_or_above(user: dict[str, Any]) -> bool:
    return user.get("role") in ("admin", "super_admin")


__all__ = [
    "oauth2_scheme",
    "get_current_user",
    "require_any_authenticated",
    "require_admin_or_above",
    "require_super_admin",
    "is_admin_or_above",
]
