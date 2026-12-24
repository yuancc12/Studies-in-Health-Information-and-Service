"""RAG service: ChromaDB + OpenAI text-embedding-3-small.

Two collection types:
  hospital_kb   — static hospital knowledge base (clinical guidelines, SOPs, admin rules)
  patient_{id}  — per-patient documents (medical orders, clinical notes, uploaded PDFs)

Usage:
  from rag_service import search_hospital_kb, search_patient_docs, reindex_patient
"""
from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any

log = logging.getLogger("rag_service")

KB_DIR = Path(__file__).parent / "hospital_kb"
CHROMA_DIR = Path(__file__).parent / "chroma_db"

_client = None
_ef = None
_kb_indexed_at: float = 0.0
_patient_indexed_at: dict[int, float] = {}
_reranker = None          # lazy-loaded CrossEncoder
_kb_bm25 = None           # BM25Okapi index for hospital_kb
_kb_bm25_docs: list[dict] = []   # parallel list to _kb_bm25 corpus

PATIENT_TTL = 3600.0  # rebuild patient collection after 1 hour


def _get_client():
    global _client
    if _client is None:
        try:
            import chromadb
            CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            _client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        except ImportError:
            log.error("chromadb not installed — run: pip install chromadb")
            raise
    return _client


def _get_ef():
    global _ef
    if _ef is None:
        from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set — RAG embeddings unavailable")
        _ef = OpenAIEmbeddingFunction(
            api_key=api_key,
            model_name="text-embedding-3-small",
        )
    return _ef


def _get_reranker():
    global _reranker
    if _reranker is None:
        try:
            from sentence_transformers import CrossEncoder
            _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512)
            log.info("reranker loaded: cross-encoder/ms-marco-MiniLM-L-6-v2")
        except Exception as e:
            log.warning("reranker unavailable: %s — falling back to semantic-only", e)
            _reranker = False   # sentinel: don't retry
    return _reranker if _reranker is not False else None


def _rerank(query: str, results: list[dict], top_n: int) -> list[dict]:
    """Rerank results with cross-encoder. Returns top_n items."""
    if not results:
        return results
    reranker = _get_reranker()
    if reranker is None:
        return results[:top_n]
    pairs = [(query, r["text"]) for r in results]
    try:
        scores = reranker.predict(pairs)
        ranked = sorted(zip(scores, results), key=lambda x: -x[0])
        for score, r in ranked:
            r["rerank_score"] = round(float(score), 4)
        return [r for _, r in ranked[:top_n]]
    except Exception as e:
        log.warning("rerank failed: %s", e)
        return results[:top_n]


def _chunk_markdown(text: str, source: str, max_chars: int = 600) -> list[dict]:
    """Split markdown by ## sections, then cap at max_chars."""
    chunks: list[dict] = []
    sections = re.split(r"\n(?=## )", text)
    for sec in sections:
        lines = sec.strip().splitlines()
        heading = lines[0].lstrip("#").strip() if lines else source
        body = sec.strip()
        if len(body) <= max_chars:
            chunks.append({"text": body, "source": source, "section": heading})
        else:
            paragraphs = re.split(r"\n{2,}", body)
            buf = ""
            for para in paragraphs:
                if len(buf) + len(para) > max_chars and buf:
                    chunks.append({"text": buf.strip(), "source": source, "section": heading})
                    buf = para
                else:
                    buf = (buf + "\n\n" + para).strip()
            if buf:
                chunks.append({"text": buf.strip(), "source": source, "section": heading})
    return chunks


# ── Hospital KB ───────────────────────────────────────────────────────────────

def ensure_hospital_kb(force: bool = False) -> None:
    """Index hospital_kb/*.md if not yet indexed (idempotent)."""
    global _kb_indexed_at
    if not force and _kb_indexed_at > 0:
        return
    if not KB_DIR.exists():
        log.warning("hospital_kb/ directory not found — skipping KB index")
        return

    client = _get_client()
    ef = _get_ef()
    col = client.get_or_create_collection("hospital_kb", embedding_function=ef)
    col.delete(where={"source": {"$ne": "__never__"}})

    all_chunks: list[dict] = []
    for md_file in sorted(KB_DIR.glob("*.md")):
        text = md_file.read_text(encoding="utf-8")
        all_chunks.extend(_chunk_markdown(text, source=md_file.name))

    if not all_chunks:
        log.warning("No chunks from hospital_kb/ — nothing indexed")
        return

    ids = [f"kb_{i}" for i in range(len(all_chunks))]
    docs = [c["text"] for c in all_chunks]
    metas = [{"source": c["source"], "section": c["section"]} for c in all_chunks]
    col.add(documents=docs, ids=ids, metadatas=metas)
    _kb_indexed_at = time.time()
    log.info("hospital_kb indexed: %d chunks from %d files", len(all_chunks), len(list(KB_DIR.glob("*.md"))))

    # Build BM25 index alongside ChromaDB
    try:
        from rank_bm25 import BM25Okapi
        global _kb_bm25, _kb_bm25_docs
        tokenized = [c["text"].lower().split() for c in all_chunks]
        _kb_bm25 = BM25Okapi(tokenized)
        _kb_bm25_docs = all_chunks
        log.info("BM25 index built: %d chunks", len(all_chunks))
    except Exception as e:
        log.warning("BM25 index not built: %s", e)


def _bm25_search_kb(query: str, n: int) -> list[dict]:
    """Return top-n BM25 results from hospital KB corpus."""
    global _kb_bm25, _kb_bm25_docs
    if _kb_bm25 is None or not _kb_bm25_docs:
        return []
    try:
        tokens = query.lower().split()
        scores = _kb_bm25.get_scores(tokens)
        top_idx = sorted(range(len(scores)), key=lambda i: -scores[i])[:n]
        out = []
        for i in top_idx:
            if scores[i] > 0:
                c = _kb_bm25_docs[i]
                out.append({
                    "source": c["source"],
                    "section": c["section"],
                    "text": c["text"],
                    "bm25_score": round(float(scores[i]), 4),
                })
        return out
    except Exception as e:
        log.warning("BM25 search failed: %s", e)
        return []


def _rrf_fuse(semantic: list[dict], bm25: list[dict], k: int = 60) -> list[dict]:
    """Reciprocal Rank Fusion of two ranked lists keyed by text content."""
    scores: dict[str, float] = {}
    items: dict[str, dict] = {}
    for rank, r in enumerate(semantic):
        key = r["text"]
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        items[key] = r
    for rank, r in enumerate(bm25):
        key = r["text"]
        scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
        if key not in items:
            items[key] = r
    return sorted(items.values(), key=lambda r: -scores[r["text"]])


def search_hospital_kb(query: str, n_results: int = 5) -> list[dict]:
    """Hybrid (semantic + BM25) search with cross-encoder reranking."""
    if not query.strip():
        return []
    try:
        ensure_hospital_kb()
        col = _get_client().get_or_create_collection("hospital_kb", embedding_function=_get_ef())
        count = col.count()
        if count == 0:
            return []
        fetch_n = min(max(n_results * 3, 15), count)
        results = col.query(query_texts=[query], n_results=fetch_n)
        semantic = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            semantic.append({
                "source": meta.get("source", ""),
                "section": meta.get("section", ""),
                "text": doc,
                "distance": round(dist, 4),
            })
        bm25_hits = _bm25_search_kb(query, fetch_n)
        candidates = _rrf_fuse(semantic, bm25_hits) if bm25_hits else semantic
        return _rerank(query, candidates, n_results)
    except Exception as e:
        log.exception("search_hospital_kb failed")
        return [{"error": str(e)}]


# ── Per-patient documents ─────────────────────────────────────────────────────

def _collection_name(patient_id: int) -> str:
    return f"patient_{patient_id}"


def reindex_patient(patient_id: int) -> int:
    """Rebuild patient document collection from PatientDocument table.

    Returns number of chunks indexed.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from sqlalchemy import text as sql_text
    from db import engine

    client = _get_client()
    ef = _get_ef()
    col_name = _collection_name(patient_id)

    try:
        col = client.get_or_create_collection(col_name, embedding_function=ef)
        col.delete(where={"patient_id": {"$eq": patient_id}})
    except Exception:
        col = client.get_or_create_collection(col_name, embedding_function=ef)

    with engine.connect() as conn:
        rows = conn.execute(
            sql_text(
                "SELECT doc_id, title, doc_type, content, created_at "
                "FROM PatientDocument WHERE patient_id = :pid ORDER BY created_at"
            ),
            {"pid": patient_id},
        ).fetchall()

    if not rows:
        _patient_indexed_at[patient_id] = time.time()
        return 0

    ids, docs, metas = [], [], []
    for row in rows:
        doc_id, title, doc_type, content, created_at = row
        chunks = _chunk_markdown(content, source=title or doc_type, max_chars=500)
        for i, chunk in enumerate(chunks):
            ids.append(f"pdoc_{doc_id}_{i}")
            docs.append(chunk["text"])
            metas.append({
                "patient_id": patient_id,
                "doc_id": doc_id,
                "doc_type": doc_type or "other",
                "title": title or "",
                "created_at": str(created_at or ""),
            })

    if ids:
        col.add(documents=docs, ids=ids, metadatas=metas)

    _patient_indexed_at[patient_id] = time.time()
    log.info("patient_%d indexed: %d chunks from %d docs", patient_id, len(ids), len(rows))
    return len(ids)


def search_patient_docs(patient_id: int, query: str, n_results: int = 4) -> list[dict]:
    """Semantic search over a patient's documents.

    Auto-rebuilds the collection if stale (>1 hr) or missing.
    Returns list of {doc_type, title, text, distance}.
    """
    if not query.strip():
        return []
    try:
        last = _patient_indexed_at.get(patient_id, 0.0)
        if time.time() - last > PATIENT_TTL:
            reindex_patient(patient_id)

        col_name = _collection_name(patient_id)
        col = _get_client().get_or_create_collection(col_name, embedding_function=_get_ef())
        count = col.count()
        if count == 0:
            return []

        fetch_n = min(max(n_results * 3, 10), count)
        results = col.query(query_texts=[query], n_results=fetch_n)
        out = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            out.append({
                "doc_type": meta.get("doc_type", ""),
                "title": meta.get("title", ""),
                "text": doc,
                "distance": round(dist, 4),
            })
        return _rerank(query, out, n_results)
    except Exception as e:
        log.exception("search_patient_docs failed for patient %d", patient_id)
        return [{"error": str(e)}]
