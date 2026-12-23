"""Patient document endpoints — super_admin only for create/update/delete."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, require_super_admin
from services import documents_service

router = APIRouter()


class CreateDocRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    doc_type: str = Field(..., description="medical_order|lab_result|discharge_summary|clinical_note|other")
    content: str = Field(..., min_length=1)


@router.get("/{patient_id}/documents")
def list_documents(
    patient_id: int,
    user: dict[str, Any] = Depends(get_current_user),
) -> list[dict]:
    return documents_service.list_documents(patient_id)


@router.get("/{patient_id}/documents/{doc_id}")
def get_document(
    patient_id: int,
    doc_id: int,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    doc = documents_service.get_document(doc_id)
    if not doc or doc["patient_id"] != patient_id:
        raise HTTPException(404, "document not found")
    return doc


@router.post("/{patient_id}/documents", status_code=201)
def create_document(
    patient_id: int,
    req: CreateDocRequest,
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    result = documents_service.create_document(
        patient_id=patient_id,
        title=req.title,
        doc_type=req.doc_type,
        content=req.content,
        created_by=user["user_id"],
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "create failed"))
    return result


class UpdateDocRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    doc_type: Optional[str] = None
    content: Optional[str] = Field(None, min_length=1)


@router.patch("/{patient_id}/documents/{doc_id}")
def update_document(
    patient_id: int,
    doc_id: int,
    req: UpdateDocRequest,
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    result = documents_service.update_document(
        doc_id=doc_id,
        patient_id=patient_id,
        title=req.title,
        doc_type=req.doc_type,
        content=req.content,
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "update failed"))
    return result


@router.delete("/{patient_id}/documents/{doc_id}")
def delete_document(
    patient_id: int,
    doc_id: int,
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    result = documents_service.delete_document(doc_id=doc_id, patient_id=patient_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "delete failed"))
    return result
