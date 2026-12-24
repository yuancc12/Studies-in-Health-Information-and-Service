"""Patient risk score persistence."""
from __future__ import annotations

import json
import logging
import pathlib
import sys
from typing import Any

from sqlalchemy import text

sys.path.insert(0, str(pathlib.Path(__file__).parents[3] / "browser-agent-test"))
from db import engine  # type: ignore

log = logging.getLogger("risk_service")


def save_patient_risk(
    patient_id: int,
    risk_score: float,
    tier: str,
    sensitivity: float,
    feature_values: dict,
    drivers: list,
    computed_by: int | None = None,
    model_version: str = "unknown",
) -> dict[str, Any]:
    fv_json = json.dumps(feature_values)
    dr_json = json.dumps(drivers)
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "INSERT INTO PatientRiskScore "
                "(patient_id, computed_by, risk_score, tier, sensitivity, feature_values, drivers, model_version) "
                "OUTPUT INSERTED.score_id, INSERTED.created_at "
                "VALUES (:pid, :by, :rs, :tier, :sens, :fv, :dr, :mv)"
            ),
            {
                "pid": patient_id,
                "by": computed_by,
                "rs": risk_score,
                "tier": tier,
                "sens": sensitivity,
                "fv": fv_json,
                "dr": dr_json,
                "mv": model_version,
            },
        ).fetchone()
    return {"score_id": row[0], "created_at": str(row[1])}


def get_patient_risk_history(patient_id: int, limit: int = 20) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT TOP (:lim) score_id, patient_id, computed_by, "
                "risk_score, tier, sensitivity, drivers, created_at "
                "FROM PatientRiskScore "
                "WHERE patient_id = :pid "
                "ORDER BY created_at DESC"
            ),
            {"pid": patient_id, "lim": limit},
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r._mapping)
        if isinstance(d.get("drivers"), str):
            try:
                d["drivers"] = json.loads(d["drivers"])
            except Exception:
                d["drivers"] = []
        d["created_at"] = str(d["created_at"]) if d["created_at"] else None
        result.append(d)
    return result
