"""Patient document CRUD — feeds the per-patient RAG collection."""
from __future__ import annotations

import logging
import pathlib
import sys
from typing import Any

from sqlalchemy import text

sys.path.insert(0, str(pathlib.Path(__file__).parents[3] / "browser-agent-test"))
from db import engine

log = logging.getLogger("documents_service")

ALLOWED_TYPES = {"medical_order", "lab_result", "discharge_summary", "clinical_note", "other"}


def list_documents(patient_id: int) -> list[dict[str, Any]]:
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT doc_id, patient_id, title, doc_type, "
                "LEFT(content, 300) AS preview, created_by, created_at, updated_at "
                "FROM PatientDocument WHERE patient_id = :pid ORDER BY created_at DESC"
            ),
            {"pid": patient_id},
        ).fetchall()
    return [dict(r._mapping) for r in rows]


def get_document(doc_id: int) -> dict[str, Any] | None:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM PatientDocument WHERE doc_id = :did"),
            {"did": doc_id},
        ).fetchone()
    return dict(row._mapping) if row else None


def create_document(
    patient_id: int,
    title: str,
    doc_type: str,
    content: str,
    created_by: int | None = None,
) -> dict[str, Any]:
    t = (title or "").strip()
    dt = (doc_type or "other").strip().lower()
    c = (content or "").strip()

    if not t:
        return {"ok": False, "error": "title is required"}
    if dt not in ALLOWED_TYPES:
        return {"ok": False, "error": f"doc_type must be one of {sorted(ALLOWED_TYPES)}"}
    if not c:
        return {"ok": False, "error": "content is required"}

    try:
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    "INSERT INTO PatientDocument (patient_id, title, doc_type, content, created_by) "
                    "OUTPUT INSERTED.doc_id, INSERTED.created_at "
                    "VALUES (:pid, :title, :dt, :content, :by)"
                ),
                {"pid": patient_id, "title": t[:200], "dt": dt, "content": c, "by": created_by},
            ).fetchone()
        doc_id = row[0]
        _trigger_reindex(patient_id)
        return {"ok": True, "doc_id": doc_id}
    except Exception as e:
        log.exception("create_document failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def delete_document(doc_id: int, patient_id: int) -> dict[str, Any]:
    try:
        with engine.begin() as conn:
            result = conn.execute(
                text("DELETE FROM PatientDocument WHERE doc_id = :did AND patient_id = :pid"),
                {"did": doc_id, "pid": patient_id},
            )
        if result.rowcount == 0:
            return {"ok": False, "error": "document not found"}
        _trigger_reindex(patient_id)
        return {"ok": True}
    except Exception as e:
        log.exception("delete_document failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def update_document(
    doc_id: int,
    patient_id: int,
    title: str | None = None,
    doc_type: str | None = None,
    content: str | None = None,
) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if title is not None:
        t = title.strip()
        if not t:
            return {"ok": False, "error": "title cannot be empty"}
        updates["title"] = t[:200]
    if doc_type is not None:
        dt = doc_type.strip().lower()
        if dt not in ALLOWED_TYPES:
            return {"ok": False, "error": f"doc_type must be one of {sorted(ALLOWED_TYPES)}"}
        updates["doc_type"] = dt
    if content is not None:
        c = content.strip()
        if not c:
            return {"ok": False, "error": "content cannot be empty"}
        updates["content"] = c
    if not updates:
        return {"ok": False, "error": "nothing to update"}
    try:
        params = {**updates, "did": doc_id, "pid": patient_id}
        set_clause = ", ".join(f"{k} = :{k}" for k in updates)
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    f"UPDATE PatientDocument "
                    f"SET {set_clause}, updated_at = SYSDATETIME() "
                    f"WHERE doc_id = :did AND patient_id = :pid"
                ),
                params,
            )
        if result.rowcount == 0:
            return {"ok": False, "error": "document not found"}
        _trigger_reindex(patient_id)
        return {"ok": True}
    except Exception as e:
        log.exception("update_document failed")
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _trigger_reindex(patient_id: int) -> None:
    try:
        from rag_service import reindex_patient
        reindex_patient(patient_id)
    except Exception:
        log.warning("RAG reindex failed for patient %d (non-fatal)", patient_id, exc_info=True)
