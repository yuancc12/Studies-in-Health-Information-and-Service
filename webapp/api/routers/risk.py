"""Risk scoring endpoints.

GET  /api/risk/model_card          → model card JSON (authenticated)
GET  /api/risk/summary             → tier counts across all active patients (authenticated)
POST /api/risk/score               → compute risk score (authenticated)
POST /api/risk/explain             → compute risk score + LLM narrative (authenticated)
POST /api/patients/{id}/risk       → compute + persist patient risk (authenticated)
GET  /api/patients/{id}/risk       → patient risk history (authenticated)
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, is_admin_or_above, require_any_authenticated
from services import db_service as _db_service
from services import risk_service

log = logging.getLogger("risk_router")
router = APIRouter()
patient_risk_router = APIRouter()

# Model loaded from browser-agent-test/model/ via sys.path shim in main.py
try:
    from risk_api import MODEL_CARD as _MODEL_CARD  # type: ignore
    from risk_api import score as _score  # type: ignore
    from risk_api import score_xai as _score_xai  # type: ignore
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


@router.get("/summary")
def get_risk_summary(
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    """Return tier counts (high/medium/low/unassessed/total) across all active patients."""
    from sqlalchemy import text
    from db import engine  # type: ignore  # injected via sys.path shim

    sql = text("""
        SELECT tier, COUNT(*) as cnt
        FROM (
            SELECT p.patient_id,
                   COALESCE(
                       (SELECT TOP 1 prs.tier
                        FROM dbo.PatientRiskScore prs
                        WHERE prs.patient_id = p.patient_id
                        ORDER BY prs.created_at DESC),
                       'unassessed'
                   ) as tier
            FROM dbo.Patient p
            WHERE p.is_active = 1
        ) t
        GROUP BY tier
    """)

    try:
        with engine.connect() as conn:
            rows = conn.execute(sql).fetchall()
    except Exception as exc:
        log.exception("risk summary query failed")
        raise HTTPException(500, detail="風險統計查詢失敗")

    counts: dict[str, int] = {"high": 0, "medium": 0, "low": 0, "unassessed": 0}
    for row in rows:
        tier_key = str(row[0]).lower()
        counts[tier_key] = int(row[1])

    return {
        "high": counts.get("high", 0),
        "medium": counts.get("medium", 0),
        "low": counts.get("low", 0),
        "unassessed": counts.get("unassessed", 0),
        "total": sum(counts.values()),
    }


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
        raise HTTPException(500, detail="評分計算失敗")


# ── Patient-scoped risk endpoints ────────────────────────────────────────────

class PatientScoreRequest(BaseModel):
    values: dict[str, float] = Field(default_factory=dict)
    sensitivity: float = Field(0.80, ge=0.0, le=1.0)


@patient_risk_router.post("/{patient_id}/risk", status_code=201)
def compute_patient_risk(
    patient_id: int,
    req: PatientScoreRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    if not is_admin_or_above(user):
        owner = _db_service.get_patient_assigned_user(patient_id)
        if owner is None or owner != user["user_id"]:
            raise HTTPException(403, "You are not assigned to this patient")
    if not _LOADED:
        raise HTTPException(503, detail="Risk model not loaded.")
    try:
        result = _score(req.values, sensitivity=req.sensitivity)
    except KeyError as exc:
        raise HTTPException(422, detail=f"Invalid sensitivity or missing threshold: {exc}")
    except Exception as exc:
        log.exception("patient risk score computation failed")
        raise HTTPException(500, detail="評分計算失敗")

    try:
        saved = risk_service.save_patient_risk(
            patient_id=patient_id,
            risk_score=result["risk"],
            tier=result["tier"],
            sensitivity=req.sensitivity,
            feature_values=req.values,
            drivers=result.get("drivers", []),
            computed_by=user.get("user_id"),
            model_version=_MODEL_CARD.get("name", "unknown"),
        )
    except Exception as exc:
        log.exception("failed to persist patient risk score")
        raise HTTPException(500, detail="評分已計算但儲存失敗，請稍後再試")

    return {**result, "score_id": saved["score_id"], "created_at": saved["created_at"]}


class ExplainRequest(BaseModel):
    values: dict[str, float] = Field(default_factory=dict)
    sensitivity: float = Field(0.80, ge=0.0, le=1.0)


def _generate_xai_explanation(values: dict, result: dict) -> dict:
    import json as _json
    import os

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    _empty = {"summary": "", "risk_drivers": [], "protective_factors": [], "recommendation": "", "patient_friendly": ""}
    if not api_key:
        return {**_empty, "error": "OPENAI_API_KEY 未設定"}

    contribs = result.get("all_contributions", [])
    pos = [c for c in contribs if c["direction"] == "positive" and abs(c["contribution"]) > 0.03][:5]
    neg = [c for c in contribs if c["direction"] == "negative" and abs(c["contribution"]) > 0.01][:3]

    tier_label = {"high": "高風險", "medium": "中風險", "low": "低風險"}.get(result["tier"], result["tier"])
    pos_text = "\n".join(
        f"  - {c['label']}：該病患值 {c['value']}（族群中位數 {c['median']}），貢獻 +{c['contribution']:.3f}"
        for c in pos
    ) or "  （無顯著正向因子）"
    neg_text = "\n".join(
        f"  - {c['label']}：該病患值 {c['value']}（族群中位數 {c['median']}），貢獻 {c['contribution']:.3f}"
        for c in neg
    ) or "  （無顯著保護因子）"

    prompt = (
        "你是健康管理師的臨床輔助 AI。請根據以下住院風險評估結果，"
        "用繁體中文撰寫可解釋性說明。\n\n"
        f"評估結果：\n"
        f"  - 12 個月住院預測風險：{result['risk'] * 100:.1f}%（{tier_label}）\n"
        f"  - 族群基礎率：{result['cohort_base_rate'] * 100:.1f}%\n\n"
        f"升高風險的因子：\n{pos_text}\n\n"
        f"降低風險的保護因子：\n{neg_text}\n\n"
        "請輸出合法 JSON（不加其他文字）：\n"
        '{"summary":"一句話總結（20字內）",'
        '"risk_drivers":["具體原因1含數字","原因2","原因3"],'
        '"protective_factors":["保護因子1","保護因子2"],'
        '"recommendation":"給健康管理師的具體建議行動（1-2句）",'
        '"patient_friendly":"給病患的白話說明（2-3句，口語化，不顯示機率數字）"}'
    )

    try:
        from openai import OpenAI
        oai = OpenAI(api_key=api_key)
        resp = oai.chat.completions.create(
            model=os.getenv("STAFF_AGENT_MODEL", "gpt-6-luna"),
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=800,
            response_format={"type": "json_object"},
        )
        data = _json.loads((resp.choices[0].message.content or "{}").strip())
        return {
            "summary": str(data.get("summary", "")),
            "risk_drivers": list(data.get("risk_drivers", [])),
            "protective_factors": list(data.get("protective_factors", [])),
            "recommendation": str(data.get("recommendation", "")),
            "patient_friendly": str(data.get("patient_friendly", "")),
        }
    except Exception as exc:
        log.exception("XAI LLM explanation failed")
        return {**_empty, "error": f"{type(exc).__name__}: {exc}"}


@router.post("/explain")
def explain_risk(
    req: ExplainRequest,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    """Compute risk score + all 16 feature contributions + LLM narrative explanation."""
    if not _LOADED:
        raise HTTPException(503, detail="Risk model not loaded.")
    try:
        result = _score_xai(req.values, sensitivity=req.sensitivity)
    except KeyError as exc:
        raise HTTPException(422, detail=f"Invalid sensitivity or missing threshold: {exc}")
    except Exception as exc:
        log.exception("score_xai failed")
        raise HTTPException(500, detail="評分計算失敗")

    result["explanation"] = _generate_xai_explanation(req.values, result)
    return result


@patient_risk_router.get("/{patient_id}/risk")
def get_patient_risk_history(
    patient_id: int,
    request: Request,
    limit: int = 20,
    user: dict[str, Any] = Depends(get_current_user),
) -> list:
    if not is_admin_or_above(user):
        owner = _db_service.get_patient_assigned_user(patient_id)
        if owner is None or owner != user["user_id"]:
            raise HTTPException(403, "You are not assigned to this patient")
    return risk_service.get_patient_risk_history(patient_id, limit=min(limit, 100))
