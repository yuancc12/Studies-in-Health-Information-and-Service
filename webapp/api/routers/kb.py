"""Hospital knowledge base file management — super_admin only for mutations."""
from __future__ import annotations

import logging
import pathlib
import re
import sys
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from dependencies.auth import get_current_user, require_super_admin

router = APIRouter()
log = logging.getLogger("kb")

_HERE = pathlib.Path(__file__).resolve().parent
_KB_DIR = (_HERE.parent.parent.parent / "browser-agent-test" / "hospital_kb").resolve()


def _safe_stem(title: str) -> str:
    slug = re.sub(r"[^\w一-鿿]", "_", title.strip().lower())
    return re.sub(r"_+", "_", slug).strip("_")[:50] or "document"


def _list_files() -> list[dict[str, Any]]:
    if not _KB_DIR.exists():
        return []
    files = sorted(_KB_DIR.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
    result = []
    for f in files:
        try:
            content = f.read_text(encoding="utf-8")
            result.append({
                "filename": f.name,
                "title": f.stem.replace("_", " ").title(),
                "preview": content[:400],
                "size": f.stat().st_size,
            })
        except Exception:
            log.warning("cannot read %s", f.name)
    return result


class CreateKbRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    content: str = Field(..., min_length=1)


@router.get("")
def list_kb(user: dict[str, Any] = Depends(get_current_user)) -> list[dict]:
    return _list_files()


@router.get("/{filename}")
def get_kb_file(
    filename: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict:
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".md"):
        raise HTTPException(400, "invalid filename")
    path = _KB_DIR / filename
    if not path.exists():
        raise HTTPException(404, "file not found")
    content = path.read_text(encoding="utf-8")
    return {
        "filename": filename,
        "title": pathlib.Path(filename).stem.replace("_", " ").title(),
        "content": content,
        "size": path.stat().st_size,
    }


@router.post("", status_code=201)
def create_kb(
    req: CreateKbRequest,
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    _KB_DIR.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(req.title)
    filename = f"{stem}.md"
    path = _KB_DIR / filename
    counter = 1
    while path.exists():
        filename = f"{stem}_{counter}.md"
        path = _KB_DIR / filename
        counter += 1
    try:
        path.write_text(f"# {req.title}\n\n{req.content}\n", encoding="utf-8")
        _reindex()
        return {"ok": True, "filename": filename}
    except Exception as e:
        log.exception("create_kb failed")
        raise HTTPException(500, f"failed to write file: {e}")


@router.delete("/{filename}")
def delete_kb(
    filename: str,
    user: dict[str, Any] = Depends(require_super_admin),
) -> dict:
    if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".md"):
        raise HTTPException(400, "invalid filename")
    path = _KB_DIR / filename
    if not path.exists():
        raise HTTPException(404, "file not found")
    try:
        path.unlink()
        _reindex()
        return {"ok": True}
    except Exception as e:
        log.exception("delete_kb failed")
        raise HTTPException(500, f"failed to delete file: {e}")


def _reindex() -> None:
    try:
        _bat = str(_HERE.parent.parent.parent / "browser-agent-test")
        if _bat not in sys.path:
            sys.path.insert(0, _bat)
        from rag_service import ensure_hospital_kb
        ensure_hospital_kb(force=True)
    except Exception:
        log.warning("KB reindex failed (non-fatal)", exc_info=True)
