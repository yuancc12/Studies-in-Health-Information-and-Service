"""LINE webhook — delegates verbatim to the legacy FastAPI app in webhook.py.

Legacy `webhook.py` is already a FastAPI app with a `/callback` route.
We re-expose it under `/webhook/line` by calling its handler directly.
Signature verification + event dispatch logic stays in the legacy module.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Header, HTTPException, Request

# Legacy — made importable via sys.path shim in main.py
import webhook as legacy_webhook  # type: ignore

log = logging.getLogger("webhook_router")
router = APIRouter()


@router.post("/line")
async def line_callback(request: Request, x_line_signature: str | None = Header(None)) -> dict:
    """Thin passthrough: re-use the legacy signature verification + dispatcher."""
    return await legacy_webhook.callback(request, x_line_signature=x_line_signature or "")


@router.get("/line/health")
def line_health() -> dict:
    return legacy_webhook.health()
