"""Patient ICD-10 diagnosis persistence."""
from __future__ import annotations

import logging
import pathlib
import sys
from typing import Any

from sqlalchemy import text

sys.path.insert(0, str(pathlib.Path(__file__).parents[3] / "browser-agent-test"))
from db import engine  # type: ignore

log = logging.getLogger("diagnoses_service")


def list_diagnoses(patient_id: int) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT dx_id, patient_id, icd10_code, icd10_desc, dx_type, "
                "onset_date, resolved_date, notes, recorded_by, created_at, updated_at "
                "FROM PatientDiagnosis "
                "WHERE patient_id = :pid "
                "ORDER BY created_at DESC"
            ),
            {"pid": patient_id},
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r._mapping)
        d["onset_date"] = str(d["onset_date"]) if d["onset_date"] else None
        d["resolved_date"] = str(d["resolved_date"]) if d["resolved_date"] else None
        d["created_at"] = str(d["created_at"]) if d["created_at"] else None
        d["updated_at"] = str(d["updated_at"]) if d["updated_at"] else None
        result.append(d)
    return result


def create_diagnosis(
    patient_id: int,
    icd10_code: str,
    icd10_desc: str,
    dx_type: str,
    onset_date: str | None,
    notes: str | None,
    recorded_by: int | None,
) -> dict[str, Any]:
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "INSERT INTO PatientDiagnosis "
                "(patient_id, icd10_code, icd10_desc, dx_type, onset_date, notes, recorded_by) "
                "OUTPUT INSERTED.dx_id, INSERTED.created_at "
                "VALUES (:pid, :code, :desc, :dtype, :onset, :notes, :by)"
            ),
            {
                "pid": patient_id,
                "code": icd10_code,
                "desc": icd10_desc,
                "dtype": dx_type,
                "onset": onset_date,
                "notes": notes,
                "by": recorded_by,
            },
        ).fetchone()
    return {"dx_id": row[0], "created_at": str(row[1])}


def update_diagnosis(
    dx_id: int,
    patient_id: int,
    dx_type: str | None = None,
    resolved_date: str | None = None,
    notes: str | None = None,
) -> bool:
    # Build SET clauses for only the fields that were provided
    set_parts: list[str] = ["updated_at = SYSDATETIME()"]
    params: dict[str, Any] = {"dx_id": dx_id, "pid": patient_id}

    if dx_type is not None:
        set_parts.append("dx_type = :dx_type")
        params["dx_type"] = dx_type
    if resolved_date is not None:
        set_parts.append("resolved_date = :resolved_date")
        params["resolved_date"] = resolved_date
    if notes is not None:
        set_parts.append("notes = :notes")
        params["notes"] = notes

    if len(set_parts) == 1:
        # Only the timestamp clause — nothing meaningful to update
        return False

    sql = (
        "UPDATE PatientDiagnosis "
        "SET " + ", ".join(set_parts) + " "
        "WHERE dx_id = :dx_id AND patient_id = :pid"
    )
    with engine.begin() as conn:
        result = conn.execute(text(sql), params)
    return result.rowcount == 1


def delete_diagnosis(dx_id: int, patient_id: int) -> bool:
    with engine.begin() as conn:
        result = conn.execute(
            text(
                "DELETE FROM PatientDiagnosis "
                "WHERE dx_id = :dx_id AND patient_id = :pid"
            ),
            {"dx_id": dx_id, "pid": patient_id},
        )
    return result.rowcount == 1
