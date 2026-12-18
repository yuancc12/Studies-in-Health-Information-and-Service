"""Auth helpers: password hash/verify + JWT encode/decode.

- Password hashing uses passlib (bcrypt scheme).
- JWT uses python-jose with HS256 by default.

Env vars (see .env.example):
    JWT_SECRET_KEY      — HMAC secret for HS256
    JWT_ALGORITHM       — defaults to HS256
    JWT_EXPIRE_MINUTES  — token lifetime, defaults to 480 (8h)
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from passlib.context import CryptContext

log = logging.getLogger("auth_service")

# ─── password hashing ──────────────────────────────────────────────────────
_pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return _pwd_ctx.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time bcrypt verify. Returns False on any error."""
    try:
        return _pwd_ctx.verify(plain, hashed)
    except Exception:
        return False


# ─── JWT ────────────────────────────────────────────────────────────────────
def _secret() -> str:
    key = os.getenv("JWT_SECRET_KEY", "").strip()
    if not key:
        # Keep dev-friendly, but SHOUT in the logs.
        log.warning("JWT_SECRET_KEY not set — using insecure default (dev only!)")
        return "insecure-dev-only-change-me"
    return key


def _algorithm() -> str:
    return os.getenv("JWT_ALGORITHM", "HS256").strip() or "HS256"


def _expire_minutes() -> int:
    try:
        return int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
    except ValueError:
        return 480


def create_access_token(
    *,
    user_id: int,
    username: str,
    role: str,
    extra: dict[str, Any] | None = None,
) -> str:
    """Encode an access token. Payload shape:
        { sub: "<user_id>", username, role, exp }
    """
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=_expire_minutes())
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": exp,
        "iat": now,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, _secret(), algorithm=_algorithm())


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode & verify a JWT. Raises jose.JWTError on any failure."""
    return jwt.decode(token, _secret(), algorithms=[_algorithm()])


__all__ = [
    "hash_password",
    "verify_password",
    "create_access_token",
    "decode_access_token",
    "JWTError",
]
