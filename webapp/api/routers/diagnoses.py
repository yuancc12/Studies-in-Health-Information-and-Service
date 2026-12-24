"""Patient ICD-10 diagnosis endpoints — any authenticated user."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dependencies.auth import require_any_authenticated
from services import diagnoses_service

router = APIRouter()


class DiagnosisCreate(BaseModel):
    icd10_code: str = Field(..., min_length=2, max_length=10)
    icd10_desc: str = Field(..., min_length=1, max_length=200)
    dx_type: str = Field("active")
    onset_date: str | None = None   # ISO date string or null
    notes: str | None = None


class DiagnosisUpdate(BaseModel):
    dx_type: str | None = None
    resolved_date: str | None = None
    notes: str | None = None


@router.get("/{patient_id}/diagnoses")
def list_diagnoses(
    patient_id: int,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> list[dict]:
    return diagnoses_service.list_diagnoses(patient_id)


@router.post("/{patient_id}/diagnoses", status_code=201)
def create_diagnosis(
    patient_id: int,
    req: DiagnosisCreate,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    result = diagnoses_service.create_diagnosis(
        patient_id=patient_id,
        icd10_code=req.icd10_code,
        icd10_desc=req.icd10_desc,
        dx_type=req.dx_type,
        onset_date=req.onset_date,
        notes=req.notes,
        recorded_by=user["user_id"],
    )
    return result


@router.patch("/{patient_id}/diagnoses/{dx_id}")
def update_diagnosis(
    patient_id: int,
    dx_id: int,
    req: DiagnosisUpdate,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    updated = diagnoses_service.update_diagnosis(
        dx_id=dx_id,
        patient_id=patient_id,
        dx_type=req.dx_type,
        resolved_date=req.resolved_date,
        notes=req.notes,
    )
    if not updated:
        raise HTTPException(404, "diagnosis not found")
    return {"ok": True}


@router.delete("/{patient_id}/diagnoses/{dx_id}")
def delete_diagnosis(
    patient_id: int,
    dx_id: int,
    user: dict[str, Any] = Depends(require_any_authenticated),
) -> dict:
    deleted = diagnoses_service.delete_diagnosis(dx_id=dx_id, patient_id=patient_id)
    if not deleted:
        raise HTTPException(404, "diagnosis not found")
    return {"ok": True}
