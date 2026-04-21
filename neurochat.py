"""
NeuroChat — Streamlit UI for the Collective Intelligence RAG chatbot.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from urllib.error import URLError
from urllib.request import Request, urlopen

import streamlit as st

from feedback_ingest_governance import (
    check_duplicate_ingest,
    feedback_batch_should_flush,
    merge_batch_texts,
    record_successful_ingest,
)
from feedback_loop_policy import (
    effective_k_feedback,
    ingest_allowed,
    load_feedback_loop_policy,
    parse_feedback_index_mode,
    prune_oldest_feedback_files,
    yaml_default_feedback_loop_enabled,
)
from rag_core import (
    build_chat_history_context,
    build_merged_vectorstore,
    make_embeddings,
    persist_feedback_to_indexes,
    prepare_feedback_ingest_text,
    run_rag_turn,
    try_load_feedback_session_index,
)
from port_checker import check_port, ollama_base_url, ollama_host_port
from neurochat_prompt_guard import (
    MSG_INPUT_POLICY_BLOCKED,
    MSG_OUTPUT_POLICY_BLOCKED,
    MSG_PROMPT_SAFETY_BLOCKED,
    effective_prompt_guard_enabled,
    guard_config_path,
    load_prompt_guard_triple,
    prompt_guard_sidebar_captions,
    yaml_default_prompt_guard_enabled,
)

_BASE = os.path.dirname(os.path.abspath(__file__))
USER_AVATAR = os.path.join(_BASE, "assets", "neurochat_user.svg")
OLLAMA_PAGE_ICON = os.path.join(_BASE, "assets", "ollama_page_icon.png")
_ASSISTANT_FALLBACK = os.path.join(_BASE, "assets", "neurochat_assistant.svg")
ASSISTANT_AVATAR = (
    OLLAMA_PAGE_ICON if os.path.isfile(OLLAMA_PAGE_ICON) else _ASSISTANT_FALLBACK
)


def _chat_avatar(role: str) -> str:
    return USER_AVATAR if role == "user" else ASSISTANT_AVATAR


def _expected_day_passphrase_5bit() -> str:
    """Calendar day of month (1-31) as binary, zero-padded to 5 bits."""
    return f"{datetime.now().date().day:05b}"


def _normalize_binary_passphrase(raw: str) -> str:
    return "".join(c for c in raw if c in "01")


st.set_page_config(
    page_title="NeuroChat",
    page_icon=OLLAMA_PAGE_ICON if os.path.isfile(OLLAMA_PAGE_ICON) else "🦙",
    layout="centered",
    initial_sidebar_state="expanded",
)

if "neurochat_unlocked" not in st.session_state:
    st.session_state["neurochat_unlocked"] = False


@st.dialog("Enter Passphrase")
def _neurochat_passphrase_dialog() -> None:
    phrase = st.text_area(
        "Enter Passphrase",
        height=96,
        label_visibility="collapsed",
        key="neurochat_passphrase_input",
    )
    if st.button("Unlock", type="primary", use_container_width=True):
        got = _normalize_binary_passphrase(phrase)
        if got == _expected_day_passphrase_5bit():
            st.session_state["neurochat_unlocked"] = True
        else:
            st.error("Incorrect passphrase.")
    if st.session_state.get("neurochat_unlocked"):
        st.rerun()


if not st.session_state["neurochat_unlocked"]:
    _neurochat_passphrase_dialog()
    st.stop()

st.markdown(
    """
<style>
    .main-header { font-size: 2rem; font-weight: 700; letter-spacing: -0.02em; }
    .subtle { opacity: 0.85; font-size: 0.95rem; }
    /* Fallback: ensure user tile reads light blue if theme overrides custom avatars */
    [data-testid="stChatMessage"][data-role="user"] [data-testid="stChatMessageAvatarContainer"],
    [data-testid="stChatMessageAvatarUser"] {
        background-color: #B3E5FC !important;
    }
    /*
     * "Designed by Tue Hoang." at the bottom of the red-bordered chat field.
     * Streamlit puts data-testid="stChatInput" on StyledChatInputContainer; its only
     * child is StyledChatInput (the bordered flex column). ::after on that child
     * renders inside the panel under the textarea + send row.
     */
    [data-testid="stChatInput"] > div::after {
        content: "Designed by Tue Hoang.";
        display: block;
        text-align: right;
        width: 100%;
        box-sizing: border-box;
        margin-top: 0.25rem;
        padding: 0.35rem 0.75rem 0.35rem 0;
        border-top: 1px solid rgba(255, 255, 255, 0.08);
        font-family: "Source Sans Pro", -apple-system, BlinkMacSystemFont, sans-serif;
        font-size: 1rem;
        font-weight: 400;
        font-style: italic;
        line-height: 1.5;
        color: var(--st-text-color-secondary, rgba(250, 250, 250, 0.55));
    }
</style>
""",
    unsafe_allow_html=True,
)

st.markdown('<p class="main-header">NeuroChat</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="subtle">Retrieval-augmented chat over your vectorData.</p>',
    unsafe_allow_html=True,
)


@st.cache_resource
def load_vector_bundle():
    """Heavy: embeddings + ingest all vectorData* once."""
    embeddings = make_embeddings()
    vs = build_merged_vectorstore(embeddings, verbose=False)
    return embeddings, vs


def fetch_ollama_model_names() -> list[str]:
    """List model names from Ollama GET /api/tags (empty if unreachable or error)."""
    url = f"{ollama_base_url()}/api/tags"
    try:
        req = Request(url, method="GET", headers={"Accept": "application/json"})
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        models = data.get("models") or []
        names: list[str] = []
        for m in models:
            n = m.get("name")
            if n:
                names.append(n)
        return sorted(set(names), key=str.lower)
    except (URLError, OSError, TimeoutError, json.JSONDecodeError, TypeError, KeyError):
        return []


def list_vectordata_filenames() -> list[tuple[str, str, list[str]]]:
    """(folder_name, short_label, sorted file names only) for One → Four."""
    order = [
        ("vectorDataOne", "One"),
        ("vectorDataTwo", "Two"),
        ("vectorDataThree", "Three"),
        ("vectorDataFour", "Four"),
    ]
    rows: list[tuple[str, str, list[str]]] = []
    for folder, label in order:
        root = os.path.join(_BASE, folder)
        files: list[str] = []
        if os.path.isdir(root):
            for name in sorted(os.listdir(root), key=str.lower):
                path = os.path.join(root, name)
                if os.path.isfile(path):
                    files.append(name)
        rows.append((folder, label, files))
    return rows


def read_vectordata_readme_objective_and_details(folder: str) -> tuple[str | None, str | None]:
    """Parse ``<folder>/readme.txt``: objective (first paragraph after header ``---``), optional details (text between a second pair of ``---`` lines)."""
    path = os.path.join(_BASE, folder, "readme.txt")
    if not os.path.isfile(path):
        return None, None
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None, None
    i = 0
    while i < len(lines) and not lines[i].strip().startswith("---"):
        i += 1
    if i < len(lines) and lines[i].strip().startswith("---"):
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    objective_parts: list[str] = []
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            break
        s = line.strip()
        if s == "---" or s.startswith("#"):
            break
        objective_parts.append(s)
        i += 1
    objective = " ".join(objective_parts).strip() or None

    while i < len(lines) and not lines[i].strip():
        i += 1
    details: str | None = None
    if i < len(lines) and lines[i].strip() == "---":
        i += 1
        inner: list[str] = []
        while i < len(lines):
            if lines[i].strip() == "---":
                break
            if lines[i].strip().startswith("#"):
                break
            if lines[i].strip():
                inner.append(lines[i].strip())
            i += 1
        details = " ".join(inner).strip() or None
    return objective, details


def save_result_to_vecthree(result_str: str) -> str:
    """Write feedback text under ``vectorDataThree/``; returns relative path for citation metadata."""
    timestamp = int(time.time())
    filename = f"vectorDataThree/result_{timestamp}.txt"
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with open(filename, "w", encoding="utf-8") as f:
        f.write(f"Date and Time: {current_time}\n\n{result_str}")
    return filename


_default_model = os.environ.get("NEUROCHAT_MODEL", "gemma2:2b")

with st.sidebar:
    st.header("Settings")
    if "neurochat_prompt_guard_enabled_ui" not in st.session_state:
        st.session_state.neurochat_prompt_guard_enabled_ui = yaml_default_prompt_guard_enabled(_BASE)
    st.toggle(
        "Prompt guard",
        key="neurochat_prompt_guard_enabled_ui",
        help="When on, runs input policy, prompt safety, and output policy using the policies YAML file.",
    )
    for line in prompt_guard_sidebar_captions(
        _BASE, st.session_state.neurochat_prompt_guard_enabled_ui
    ):
        st.caption(line)

    if "neurochat_feedback_ingest_ui" not in st.session_state:
        st.session_state.neurochat_feedback_ingest_ui = yaml_default_feedback_loop_enabled(_BASE)
    st.toggle(
        "Feedback loop (ingest replies)",
        key="neurochat_feedback_ingest_ui",
        help="When on, successful replies are summarized and added to the corpus (subject to policies.yaml caps).",
    )
    _fb = load_feedback_loop_policy(_BASE)
    st.caption(
        f"Feedback policy: max {_fb.get('max_feedback_files', 500)} files, "
        f"{_fb.get('min_interval_seconds', 0)}s min interval, "
        f"{_fb.get('max_feedback_chars_per_ingest', 8000)} chars/ingest, "
        f"index `{_fb.get('feedback_index_mode', 'merged_only')}`, "
        f"batch {_fb.get('batch_size', 1)}."
    )

    host, port = ollama_host_port()
    ollama_up = check_port()

    if ollama_up:
        catalog = fetch_ollama_model_names()
        options = list(catalog) if catalog else [_default_model]
        if _default_model not in options:
            options = [_default_model, *options]
        try:
            idx = options.index(_default_model)
        except ValueError:
            idx = 0
        model = st.selectbox(
            "Ollama model",
            options=options,
            index=idx,
            key="neurochat_ollama_model",
            help="Pulled from Ollama on this host. Chat uses the selected model.",
        )
    else:
        model = st.text_input(
            "Ollama model",
            value=_default_model,
            help="Ollama is not reachable; enter a model name for when it is back.",
        )

    temperature = st.slider("Temperature", 0.0, 1.5, 0.2, 0.05)
    max_output_tokens = st.slider(
        "Max output tokens",
        min_value=128,
        max_value=4096,
        value=672,
        step=32,
        help="Ollama `num_predict`: upper bound on generated tokens (larger allows longer answers).",
        key="neurochat_max_output_tokens",
    )
    st.caption(f"OLLAMA_HOST → `{ollama_base_url()}`")
    if not ollama_up:
        st.error(f"Cannot reach Ollama at {host}:{port}. Check Docker or `ollama serve`.")
    else:
        st.success("Ollama reachable")
        st.markdown("**Corpus files** (anonymized: vectorData One → Four)")
        for folder, label, files in list_vectordata_filenames():
            st.caption(f"**{label}** — `{folder}`")
            objective, details = read_vectordata_readme_objective_and_details(folder)
            if objective:
                st.caption(f"Objective: {objective}")
            if details:
                st.caption(f"Details: {details}")
            if files:
                for fn in files:
                    st.caption(f"  • {fn}")
            else:
                st.caption("  _(no files)_")

if not check_port():
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []

if "neurochat_last_feedback_ingest_mono" not in st.session_state:
    st.session_state.neurochat_last_feedback_ingest_mono = None

if "neurochat_feedback_batch" not in st.session_state:
    st.session_state.neurochat_feedback_batch = []

if "bundle" not in st.session_state:
    with st.spinner("Loading embedding model and building indexes (first run can take several minutes)…"):
        try:
            st.session_state.bundle = load_vector_bundle()
        except Exception as e:
            st.error(f"Failed to build vector store: {e}")
            st.stop()

embeddings, vectorstore = st.session_state.bundle
if "neurochat_merged_vs" not in st.session_state:
    st.session_state.neurochat_merged_vs = vectorstore
else:
    vectorstore = st.session_state.neurochat_merged_vs
if "neurochat_feedback_vs" not in st.session_state:
    st.session_state.neurochat_feedback_vs = try_load_feedback_session_index(embeddings)


def _try_flush_feedback_batch() -> None:
    """Persist queued feedback when batch rules say flush (timeout or full batch)."""
    pol = load_feedback_loop_policy(_BASE)
    batch: list[dict] = list(st.session_state.get("neurochat_feedback_batch") or [])
    if not batch or not feedback_batch_should_flush(pol, batch):
        return
    combined = merge_batch_texts(batch)
    if not combined.strip():
        st.session_state.neurochat_feedback_batch = []
        return
    ok_ingest, ingest_reason = ingest_allowed(
        pol,
        ui_enabled=st.session_state.neurochat_feedback_ingest_ui,
        last_ingest_monotonic=st.session_state.neurochat_last_feedback_ingest_mono,
    )
    if not ok_ingest:
        st.toast(ingest_reason, icon="ℹ️")
        return
    is_dup, dup_reason = check_duplicate_ingest(_BASE, combined, embeddings, pol)
    if is_dup:
        st.session_state.neurochat_feedback_batch = []
        st.toast(dup_reason, icon="ℹ️")
        return
    max_c = int(pol.get("max_feedback_chars_per_ingest") or 8000)
    combined = combined[:max_c]
    rel_path = save_result_to_vecthree(combined)
    mode = parse_feedback_index_mode(pol)
    merged_vs, fb_vs = persist_feedback_to_indexes(
        combined,
        rel_path,
        embeddings,
        st.session_state.neurochat_merged_vs,
        st.session_state.neurochat_feedback_vs,
        mode,
    )
    st.session_state.neurochat_merged_vs = merged_vs
    st.session_state.neurochat_feedback_vs = fb_vs
    record_successful_ingest(_BASE, combined, embeddings, pol)
    prune_oldest_feedback_files(_BASE, int(pol.get("max_feedback_files") or 500))
    st.session_state.neurochat_last_feedback_ingest_mono = time.monotonic()
    st.session_state.neurochat_feedback_batch = []


_try_flush_feedback_batch()

_pol_retrieve = load_feedback_loop_policy(_BASE)
_k_fb = effective_k_feedback(_pol_retrieve, st.session_state.neurochat_feedback_vs)

for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar=_chat_avatar(msg["role"])):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and msg.get("citations"):
            with st.expander("Sources & citations"):
                for c in msg["citations"]:
                    loc = c.get("source", "?")
                    pg = c.get("page")
                    kind = c.get("kind")
                    head = f"[{c.get('id', '?')}] `{loc}`"
                    if pg is not None:
                        head += f" — page {pg}"
                    if kind:
                        head += f" — {kind}"
                    st.markdown(head)
                    ex = c.get("excerpt") or ""
                    st.caption(ex + ("…" if len(ex) >= 360 else ""))
        elif msg["role"] == "assistant" and msg.get("preview"):
            with st.expander("Top retrieved chunk"):
                p = msg["preview"]
                st.caption(p + ("…" if len(p) >= 400 else ""))

prompt = st.chat_input("Ask about your documents…")

if prompt:
    if not check_port():
        st.warning("Ollama became unreachable.")
    else:
        st.session_state.messages.append({"role": "user", "content": prompt})
        try:
            rc = None
            if effective_prompt_guard_enabled(
                _BASE, st.session_state.neurochat_prompt_guard_enabled_ui
            ):
                cfg_path = guard_config_path(_BASE)
                if cfg_path is None:
                    raise RuntimeError("Prompt guard enabled but policies path is missing.")
                pc, pg, rc = load_prompt_guard_triple(cfg_path)
                policy_result = pc.check(prompt)
                if not policy_result["allowed"]:
                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": MSG_INPUT_POLICY_BLOCKED,
                            "preview": None,
                        }
                    )
                    st.rerun()
                guard_result = pg.check(prompt)
                if not guard_result["safe"]:
                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": MSG_PROMPT_SAFETY_BLOCKED,
                            "preview": None,
                        }
                    )
                    st.rerun()

            prior = st.session_state.messages[:-1]
            chat_block = build_chat_history_context(prior)
            with st.spinner("Thinking…"):
                result = run_rag_turn(
                    prompt,
                    vectorstore,
                    model,
                    temperature=temperature,
                    num_predict=max_output_tokens,
                    chat_history=chat_block,
                    feedback_vectorstore=st.session_state.neurochat_feedback_vs,
                    k_feedback=_k_fb,
                )
            answer = result.get("result", str(result))
            citations = result.get("citations") or []
            srcs = result.get("source_documents") or []
            preview = ""
            if srcs:
                preview = srcs[0].page_content.replace("\n", " ")[:400]

            if effective_prompt_guard_enabled(
                _BASE, st.session_state.neurochat_prompt_guard_enabled_ui
            ) and rc is not None:
                response_result = rc.check(answer)
                if not response_result["compliant"]:
                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": MSG_OUTPUT_POLICY_BLOCKED,
                            "preview": None,
                        }
                    )
                    st.rerun()

            st.session_state.messages.append(
                {
                    "role": "assistant",
                    "content": answer,
                    "citations": citations,
                    "preview": preview or None,
                }
            )
            _pol = load_feedback_loop_policy(_BASE)
            ok_ingest, ingest_reason = ingest_allowed(
                _pol,
                ui_enabled=st.session_state.neurochat_feedback_ingest_ui,
                last_ingest_monotonic=st.session_state.neurochat_last_feedback_ingest_mono,
            )
            if ok_ingest:
                with st.spinner("Summarizing feedback and updating index…"):
                    max_c = int(_pol.get("max_feedback_chars_per_ingest") or 8000)
                    ingest_text = prepare_feedback_ingest_text(
                        prompt,
                        result,
                        model,
                        temperature=temperature,
                        max_payload_chars=max_c,
                    )
                    is_dup, dup_msg = check_duplicate_ingest(
                        _BASE, ingest_text, embeddings, _pol
                    )
                    if is_dup:
                        st.toast(dup_msg, icon="ℹ️")
                    else:
                        bs = int(_pol.get("batch_size") or 1)
                        if bs <= 1:
                            rel_path = save_result_to_vecthree(ingest_text)
                            mode = parse_feedback_index_mode(_pol)
                            merged_vs, fb_vs = persist_feedback_to_indexes(
                                ingest_text,
                                rel_path,
                                embeddings,
                                st.session_state.neurochat_merged_vs,
                                st.session_state.neurochat_feedback_vs,
                                mode,
                            )
                            st.session_state.neurochat_merged_vs = merged_vs
                            st.session_state.neurochat_feedback_vs = fb_vs
                            record_successful_ingest(
                                _BASE, ingest_text, embeddings, _pol
                            )
                            prune_oldest_feedback_files(
                                _BASE, int(_pol.get("max_feedback_files") or 500)
                            )
                            st.session_state.neurochat_last_feedback_ingest_mono = (
                                time.monotonic()
                            )
                        else:
                            st.session_state.neurochat_feedback_batch.append(
                                {
                                    "text": ingest_text,
                                    "ts": time.time(),
                                }
                            )
                            _try_flush_feedback_batch()
            elif ingest_reason:
                st.toast(ingest_reason, icon="ℹ️")
        except Exception as e:
            st.session_state.messages.append(
                {"role": "assistant", "content": f"**Error:** `{e}`", "preview": None}
            )
        # Loop above already ran this pass; rerun so new messages render immediately.
        st.rerun()
