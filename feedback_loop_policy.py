"""
Feedback-loop policy: cap auto-ingest growth, optional rate limit, YAML + UI alignment.

Reads ``neurochat_feedback_loop`` from ``policies.yaml`` (same file as prompt guard).
"""

from __future__ import annotations

import glob
import os
import re
import time
from typing import Any

import yaml

YAML_SECTION = "neurochat_feedback_loop"

_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "max_feedback_files": 500,
    "min_interval_seconds": 0,
    "max_feedback_chars_per_ingest": 8000,
    # Dedup: exact SHA256 ring + optional embedding similarity vs recent ingests.
    "dedup_enabled": True,
    "dedup_exact": True,
    "dedup_embedding_threshold": 0.92,
    "dedup_embedding_cache_size": 64,
    "dedup_ring_size": 500,
    # Batching: queue summarized ingests; flush when batch full or max wait exceeded.
    "batch_size": 1,
    "batch_max_wait_seconds": 120,
    # Where FAISS writes go: merged seed index only, separate session index only, or both.
    "feedback_index_mode": "merged_only",
    # Chunks taken from ``feedback_session_index`` when combined retrieval runs (primary gets the rest).
    "retrieve_k_feedback": 3,
}


def policies_path(project_root: str) -> str | None:
    env = os.environ.get("NEUROCHAT_PROMPT_GUARD_CONFIG")
    if env and os.path.isfile(env):
        return env
    default = os.path.join(project_root, "policies.yaml")
    return default if os.path.isfile(default) else None


def _read_section(path: str) -> dict[str, Any] | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except (OSError, yaml.YAMLError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get(YAML_SECTION)
    return raw if isinstance(raw, dict) else None


def load_feedback_loop_policy(project_root: str) -> dict[str, Any]:
    """Merge YAML ``neurochat_feedback_loop`` with defaults."""
    out = dict(_DEFAULTS)
    path = policies_path(project_root)
    if not path:
        return _sanitize_policy(out)
    section = _read_section(path)
    if not section:
        return _sanitize_policy(out)
    for key in _DEFAULTS:
        if key in section:
            out[key] = section[key]
    return _sanitize_policy(out)


def _sanitize_policy(out: dict[str, Any]) -> dict[str, Any]:
    if isinstance(out.get("max_feedback_files"), int) and out["max_feedback_files"] < 1:
        out["max_feedback_files"] = _DEFAULTS["max_feedback_files"]
    if isinstance(out.get("min_interval_seconds"), (int, float)) and out["min_interval_seconds"] < 0:
        out["min_interval_seconds"] = 0
    if isinstance(out.get("max_feedback_chars_per_ingest"), int) and out["max_feedback_chars_per_ingest"] < 256:
        out["max_feedback_chars_per_ingest"] = 256
    try:
        t = float(out.get("dedup_embedding_threshold") or 0.0)
    except (TypeError, ValueError):
        t = 0.0
    out["dedup_embedding_threshold"] = max(0.0, min(t, 1.0))
    try:
        out["dedup_embedding_cache_size"] = max(0, min(int(out.get("dedup_embedding_cache_size") or 0), 512))
    except (TypeError, ValueError):
        out["dedup_embedding_cache_size"] = _DEFAULTS["dedup_embedding_cache_size"]
    try:
        out["dedup_ring_size"] = max(10, min(int(out.get("dedup_ring_size") or 500), 50_000))
    except (TypeError, ValueError):
        out["dedup_ring_size"] = _DEFAULTS["dedup_ring_size"]
    try:
        bs = int(out.get("batch_size") or 1)
    except (TypeError, ValueError):
        bs = 1
    out["batch_size"] = max(1, min(bs, 100))
    try:
        bw = float(out.get("batch_max_wait_seconds") or 0.0)
    except (TypeError, ValueError):
        bw = 0.0
    out["batch_max_wait_seconds"] = max(0.0, min(bw, 86_400.0))
    m = str(out.get("feedback_index_mode") or "merged_only").strip().lower()
    out["feedback_index_mode"] = m if m in ("merged_only", "session_only", "both") else "merged_only"
    try:
        out["retrieve_k_feedback"] = max(0, min(int(out.get("retrieve_k_feedback") or 3), 20))
    except (TypeError, ValueError):
        out["retrieve_k_feedback"] = _DEFAULTS["retrieve_k_feedback"]
    return out


def parse_feedback_index_mode(policy: dict[str, Any]) -> str:
    return str(policy.get("feedback_index_mode") or "merged_only").strip().lower()


def effective_k_feedback(policy: dict[str, Any], feedback_vectorstore: Any | None) -> int:
    """
    Chunks to pull from ``feedback_session_index`` when combined retrieval is active.
    ``feedback_vectorstore`` may be ``None`` until the first session ingest creates the index.
    """
    mode = parse_feedback_index_mode(policy)
    if mode == "merged_only" or feedback_vectorstore is None:
        return 0
    try:
        return max(0, min(int(policy.get("retrieve_k_feedback") or 3), 20))
    except (TypeError, ValueError):
        return 3


def yaml_default_feedback_loop_enabled(project_root: str) -> bool:
    """Default for the Settings toggle."""
    return bool(load_feedback_loop_policy(project_root).get("enabled", True))


def count_feedback_files(project_root: str) -> int:
    pattern = os.path.join(project_root, "vectorDataThree", "result_*.txt")
    return len(glob.glob(pattern))


_RESULT_TS = re.compile(r"result_(\d+)\.txt$", re.IGNORECASE)


def _result_ts(path: str) -> int:
    m = _RESULT_TS.search(os.path.basename(path))
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return 0
    return int(os.path.getmtime(path))


def prune_oldest_feedback_files(project_root: str, max_files: int) -> int:
    """
    Keep at most ``max_files`` ``result_*.txt`` files under ``vectorDataThree`` (newest retained).
    Returns number of files removed.
    """
    folder = os.path.join(project_root, "vectorDataThree")
    if not os.path.isdir(folder):
        return 0
    pattern = os.path.join(folder, "result_*.txt")
    paths = [p for p in glob.glob(pattern) if os.path.isfile(p)]
    if len(paths) <= max_files:
        return 0
    paths.sort(key=_result_ts)
    n_remove = len(paths) - max_files
    removed = 0
    for p in paths[:n_remove]:
        try:
            os.remove(p)
            removed += 1
        except OSError:
            continue
    return removed


def ingest_allowed(
    policy: dict[str, Any],
    *,
    ui_enabled: bool,
    last_ingest_monotonic: float | None,
) -> tuple[bool, str]:
    """
    Whether this turn may write feedback to disk + FAISS.
    ``last_ingest_monotonic`` is ``time.monotonic()`` from the prior successful ingest.
    """
    if not ui_enabled:
        return False, "Feedback ingest is off in Settings."
    if not policy.get("enabled", True):
        return False, "Feedback ingest is disabled in policies.yaml."
    interval = float(policy.get("min_interval_seconds") or 0)
    if interval > 0 and last_ingest_monotonic is not None:
        elapsed = time.monotonic() - last_ingest_monotonic
        if elapsed < interval:
            return False, f"Feedback rate limit: wait {interval - elapsed:.1f}s."
    return True, ""
