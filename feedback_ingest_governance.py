"""
Feedback ingest governance: deduplication (exact hash + optional embedding ring), batch flush helpers.

State is stored under ``vectorDataThree/.feedback_fingerprints.json`` (gitignored via ``vectorDataThree/*`` patterns or local only).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from typing import Any

_WS = re.compile(r"\s+")


def normalize_ingest_text(text: str) -> str:
    return _WS.sub(" ", (text or "").strip()).lower()


def sha256_fingerprint(text: str) -> str:
    n = normalize_ingest_text(text)
    return hashlib.sha256(n.encode("utf-8")).hexdigest()


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _fingerprints_path(project_root: str) -> str:
    return os.path.join(project_root, "vectorDataThree", ".feedback_fingerprints.json")


def _load_state(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        return {"sha256_ring": [], "embeddings_ring": []}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError, TypeError):
        return {"sha256_ring": [], "embeddings_ring": []}
    if not isinstance(data, dict):
        return {"sha256_ring": [], "embeddings_ring": []}
    return {
        "sha256_ring": list(data.get("sha256_ring") or []),
        "embeddings_ring": list(data.get("embeddings_ring") or []),
    }


def _save_state(path: str, state: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=0)
    os.replace(tmp, path)


def _push_ring(lst: list[Any], item: Any, max_len: int) -> None:
    lst.append(item)
    while len(lst) > max_len:
        lst.pop(0)


def check_duplicate_ingest(
    project_root: str,
    ingest_text: str,
    embeddings: Any | None,
    policy: dict[str, Any],
) -> tuple[bool, str]:
    """
    Return (is_duplicate, reason). Uses SHA256 ring; optional embedding cosine vs recent ingests.
    """
    if not policy.get("dedup_enabled", True):
        return False, ""

    fp = sha256_fingerprint(ingest_text)
    path = _fingerprints_path(project_root)
    state = _load_state(path)
    ring: list[str] = [str(x) for x in state.get("sha256_ring") or []]
    if policy.get("dedup_exact", True) and fp in ring:
        return True, "Duplicate feedback (exact match with a recent ingest)."

    thresh = float(policy.get("dedup_embedding_threshold") or 0.0)
    cache_sz = int(policy.get("dedup_embedding_cache_size") or 64)
    if thresh <= 0.0 or embeddings is None or cache_sz <= 0:
        return False, ""

    enc_ring = state.get("embeddings_ring") or []
    if not enc_ring:
        return False, ""

    sample = ingest_text[:4000]
    try:
        invoke = getattr(embeddings, "embed_query", None)
        if not callable(invoke):
            return False, ""
        vec = invoke(sample)
        if not isinstance(vec, list):
            vec = list(vec)
    except Exception:
        return False, ""

    for prev in enc_ring:
        if not isinstance(prev, list) or len(prev) != len(vec):
            continue
        sim = _cosine(vec, [float(x) for x in prev])
        if sim >= thresh:
            return True, f"Duplicate feedback (similar to a recent ingest, sim≥{thresh:.2f})."

    return False, ""


def record_successful_ingest(
    project_root: str,
    ingest_text: str,
    embeddings: Any | None,
    policy: dict[str, Any],
) -> None:
    """Append fingerprint state after a successful ingest."""
    path = _fingerprints_path(project_root)
    state = _load_state(path)
    ring_sz = int(policy.get("dedup_ring_size") or 500)
    fp = sha256_fingerprint(ingest_text)
    _push_ring(state.setdefault("sha256_ring", []), fp, ring_sz)

    thresh = float(policy.get("dedup_embedding_threshold") or 0.0)
    cache_sz = int(policy.get("dedup_embedding_cache_size") or 64)
    if thresh > 0.0 and embeddings is not None and cache_sz > 0:
        try:
            invoke = getattr(embeddings, "embed_query", None)
            if callable(invoke):
                vec = invoke(ingest_text[:4000])
                if not isinstance(vec, list):
                    vec = list(vec)
                _push_ring(state.setdefault("embeddings_ring", []), [float(x) for x in vec], cache_sz)
        except Exception:
            pass

    _save_state(path, state)


def feedback_batch_should_flush(policy: dict[str, Any], batch: list[dict[str, Any]]) -> bool:
    """Whether pending batch items should be written now."""
    if not batch:
        return False
    bs = int(policy.get("batch_size") or 1)
    if bs <= 1:
        return True
    if len(batch) >= bs:
        return True
    wait = float(policy.get("batch_max_wait_seconds") or 0.0)
    if wait <= 0.0:
        return False
    oldest = float(min(float(x.get("ts", 0.0)) for x in batch))
    return (time.time() - oldest) >= wait


def merge_batch_texts(batch: list[dict[str, Any]]) -> str:
    parts = [str(x.get("text", "")).strip() for x in batch if str(x.get("text", "")).strip()]
    return "\n\n---\n\n".join(parts)
