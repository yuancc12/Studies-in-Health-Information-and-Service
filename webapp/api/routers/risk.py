"""Risk scoring endpoints.

GET  /api/risk/model_card   → model card JSON (authenticated)
POST /api/risk/score        → compute risk score (authenticated)
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dependencies.auth import require_any_authenticated

log = logging.getLogger("risk_router")
router = APIRouter()

# Model loaded from browser-agent-test/model/ via sys.path shim in main.py
try:
    from risk_api import MODEL_CARD as _MODEL_CARD  # type: ignore
    from risk_api import score as _score  # type: ignore
    _LOADED = True
except Exception as _load_err:
    log.warning("risk_api not available: %s", _load_err)
    _MODEL_CARD: dict = {}
    _LOADED = False


@router.get("/model_card")
def get_model_card(
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    if not _LOADED:
        raise HTTPException(
            503, detail="Risk model not loaded. Run train_and_export.py first."
        )
    return _MODEL_CARD


class ScoreRequest(BaseModel):
    values: dict[str, float] = Field(default_factory=dict)
    sensitivity: float = Field(0.80, ge=0.0, le=1.0)


@router.post("/score")
def compute_score(
    req: ScoreRequest,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    if not _LOADED:
        raise HTTPException(503, detail="Risk model not loaded.")
    try:
        return _score(req.values, sensitivity=req.sensitivity)
    except KeyError as exc:
        raise HTTPException(422, detail=f"Invalid sensitivity or missing threshold: {exc}")
    except Exception as exc:
        log.exception("score computation failed")
        raise HTTPException(500, detail=str(exc))
