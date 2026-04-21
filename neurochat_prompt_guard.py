"""
NeuroChat prompt guard — policy checks around the RAG flow (Streamlit wiring + llm_prompt_guard).

Keeps ``neurochat.py`` focused on UI; env and YAML resolution live here.
"""

from __future__ import annotations

import os
from typing import Any

import streamlit as st
import yaml

# Shown when a step blocks; keep generic (no echoed substrings).
MSG_INPUT_POLICY_BLOCKED = (
    "This message was blocked by **input policy** and was not sent to the model."
)
MSG_PROMPT_SAFETY_BLOCKED = (
    "This message was blocked by **prompt safety** checks and was not sent to the model."
)
MSG_OUTPUT_POLICY_BLOCKED = (
    "The model reply did not pass **output policy**; it was not shown in full or saved to the corpus."
)

YAML_ENABLE_KEY = "neurochat_prompt_guard_enabled"


def guard_config_path(project_root: str) -> str | None:
    """Explicit YAML path from env, else ``<project_root>/policies.yaml`` if present."""
    env = os.environ.get("NEUROCHAT_PROMPT_GUARD_CONFIG")
    if env and os.path.isfile(env):
        return env
    default = os.path.join(project_root, "policies.yaml")
    if os.path.isfile(default):
        return default
    return None


def _read_policies_yaml(path: str) -> dict[str, Any] | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return data if isinstance(data, dict) else None
    except (OSError, yaml.YAMLError, TypeError):
        return None


def yaml_default_prompt_guard_enabled(project_root: str) -> bool:
    """
    Default for the Settings toggle: ``neurochat_prompt_guard_enabled`` in policies YAML.
    Missing file, missing key, or parse errors → ``False``.
    """
    path = guard_config_path(project_root)
    if not path:
        return False
    data = _read_policies_yaml(path)
    if data is None:
        return False
    return bool(data.get(YAML_ENABLE_KEY, False))


def effective_prompt_guard_enabled(project_root: str, ui_enabled: bool) -> bool:
    """
    Whether to run prompt guard checks for this session: **ui_enabled** (toggle) and a
    readable policies file. Env ``NEUROCHAT_PROMPT_GUARD=0|false|no|off`` forces off.
    """
    if not ui_enabled:
        return False
    v = os.environ.get("NEUROCHAT_PROMPT_GUARD", "").strip().lower()
    if v in ("0", "false", "no", "off"):
        return False
    path = guard_config_path(project_root)
    if not path:
        return False
    if _read_policies_yaml(path) is None:
        return False
    return True


@st.cache_resource
def load_prompt_guard_triple(config_path: str):
    """Load checkers from ``policies.yaml`` at ``config_path`` (absolute path)."""
    from llm_prompt_guard import PolicyChecker, PromptGuard, ResponseChecker

    return (
        PolicyChecker(config_path=config_path),
        PromptGuard(config_path=config_path),
        ResponseChecker(config_path=config_path),
    )


def prompt_guard_sidebar_captions(project_root: str, ui_enabled: bool) -> list[str]:
    """Markdown lines under the prompt guard toggle (use with ``st.caption``)."""
    v = os.environ.get("NEUROCHAT_PROMPT_GUARD", "").strip().lower()
    if v in ("0", "false", "no", "off"):
        return [
            "Prompt guard: **off** (forced by `NEUROCHAT_PROMPT_GUARD`).",
        ]

    path = guard_config_path(project_root)
    eff = effective_prompt_guard_enabled(project_root, ui_enabled)
    data_ok = _read_policies_yaml(path) is not None if path else False

    lines: list[str] = []
    if eff:
        lines.append(
            "Prompt guard: **active** (input policy, prompt safety, output policy)."
        )
    elif not ui_enabled:
        lines.append("Prompt guard: **off** (toggle).")
    else:
        lines.append(
            "Toggle is **on** but the guard is **inactive** until a valid policies file is available."
        )

    if path:
        # lines.append(f"Policies: `{path}`")
        if not data_ok:
            lines.append("Could not parse this YAML; fix it to run checks.")
    else:
        lines.append(
            "No policies file — add `policies.yaml` or set `NEUROCHAT_PROMPT_GUARD_CONFIG`."
        )

    # lines.append(
    #     f"First-load toggle default: `{YAML_ENABLE_KEY}` in YAML (this session keeps your choice)."
    # )
    return lines
