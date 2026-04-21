"""
Shared RAG utilities: embeddings, FAISS ingest, retrieve-and-generate (Ollama) for NeuroChat and CLI.
"""

from __future__ import annotations

import os
from typing import Any, List

import pdfplumber
from langchain_community.llms import Ollama
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from port_checker import ollama_base_url

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

RETRIEVER_K = 10
MERGED_INDEX_NAME = "merged_vectorData_index"
# Chat-ingested feedback only (separate from merged seed corpora); see ``feedback_index_mode`` in policies.
FEEDBACK_SESSION_INDEX_NAME = "feedback_session_index"

# Feedback loop: optional LLM summarization before FAISS ingest (see ``prepare_feedback_ingest_text``).
FEEDBACK_INGEST_INPUT_MAX = 12000
FEEDBACK_FALLBACK_MAX = 8000

_FEEDBACK_SUMMARIZE_PROMPT = """You compress Q&A exchanges for retrieval indexing. Given the text below, write one dense paragraph (at most ~400 words) that preserves:
- what the user asked
- the assistant's substantive answer
- important terms and facts from any retrieved excerpts

Rules: plain text only; no preamble, labels, or meta-commentary.

---
{text}"""


def _feedback_summarize_enabled() -> bool:
    raw = os.environ.get("NEUROCHAT_FEEDBACK_SUMMARIZE", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _feedback_summarize_num_predict() -> int:
    raw = os.environ.get("NEUROCHAT_FEEDBACK_SUMMARY_TOKENS", "512").strip()
    try:
        n = int(raw)
    except ValueError:
        return 512
    return n if n > 32 else 512


def build_feedback_ingest_payload(query: str, result: dict[str, Any]) -> str:
    """Structured text for feedback ingest (question, answer, truncated source excerpts)."""
    answer = result.get("result", str(result))
    srcs = result.get("source_documents") or []
    lines: list[str] = [
        f"User question:\n{query}\n",
        f"Assistant answer:\n{answer}\n",
    ]
    if srcs:
        lines.append("Retrieved excerpts:\n")
        for i, d in enumerate(srcs[:5], 1):
            excerpt = (getattr(d, "page_content", None) or "")[:1500]
            if excerpt.strip():
                lines.append(f"[Source {i}] {excerpt}\n")
    return "\n".join(lines)


def summarize_feedback_for_ingest(
    text: str,
    model: str,
    *,
    temperature: float = 0.15,
    num_predict: int | None = None,
) -> str:
    """Call Ollama to compress feedback text before embedding."""
    capped = text[:FEEDBACK_INGEST_INPUT_MAX]
    n = num_predict if num_predict is not None else _feedback_summarize_num_predict()
    llm = Ollama(
        model=model,
        base_url=ollama_base_url(),
        temperature=temperature,
        num_predict=n,
    )
    prompt = _FEEDBACK_SUMMARIZE_PROMPT.format(text=capped)
    invoke = getattr(llm, "invoke", None)
    out = invoke(prompt) if callable(invoke) else llm(prompt)
    if isinstance(out, str):
        return out.strip()
    return str(out).strip()


def prepare_feedback_ingest_text(
    query: str,
    result: dict[str, Any],
    model: str,
    *,
    temperature: float = 0.15,
    max_payload_chars: int | None = None,
) -> str:
    """
    Build feedback text for ``load_new_data`` / disk: structured payload, optionally
    summarized by the chat model when ``NEUROCHAT_FEEDBACK_SUMMARIZE`` is enabled (default).
    """
    cap = max_payload_chars if max_payload_chars is not None else FEEDBACK_FALLBACK_MAX
    payload = build_feedback_ingest_payload(query, result)
    if not _feedback_summarize_enabled():
        return payload[:cap]

    try:
        summary = summarize_feedback_for_ingest(payload, model, temperature=temperature)
    except Exception:
        summary = ""

    if summary and len(summary) >= 32:
        return summary[:cap]

    return payload[:cap]

# LangChain's Ollama LLM defaults num_predict to a small value (~128 tokens); raise via env if needed.
def _ollama_num_predict() -> int:
    raw = os.environ.get("NEUROCHAT_NUM_PREDICT", "2048").strip()
    try:
        n = int(raw)
    except ValueError:
        return 2048
    return n if n > 0 else 2048


QA_TEMPLATE_MULTITURN = """You are a helpful assistant grounded in the numbered context passages below.

Prior conversation (for follow-up questions only; do not treat as factual ground truth):
{chat_history}

Use ONLY the numbered passages as sources for facts. Paraphrase or quote them. When you use a fact from a passage, add an inline citation using its bracket label, e.g. [1] or [1][3]. If the context is empty or off-topic, say so briefly. Do not invent citation numbers, file paths, or sources not listed below.

Context:
{context}

Current question: {question}

Helpful Answer:"""


class BgeQueryEmbeddings(HuggingFaceEmbeddings):
    """BGE retrieval: queries must use the model card's search prefix; documents stay plain."""

    _QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def embed_query(self, text: str) -> List[float]:
        return super().embed_query(self._QUERY_PREFIX + text)


def make_embeddings() -> BgeQueryEmbeddings:
    return BgeQueryEmbeddings(
        model_name="BAAI/bge-base-en-v1.5",
        encode_kwargs={"normalize_embeddings": True},
    )


def _is_text_markdown(filename: str) -> bool:
    lower = filename.lower()
    return lower.endswith(".txt") or lower.endswith(".md") or lower.endswith(".markdown")


def load_text_documents(directory_path: str) -> list[Document]:
    """Load files as LangChain ``Document``s with ``source`` / ``page`` metadata for citations."""
    documents: list[Document] = []
    corpus = os.path.basename(os.path.normpath(directory_path))
    for filename in os.listdir(directory_path):
        file_path = os.path.join(directory_path, filename)
        if not os.path.isfile(file_path):
            continue
        src = f"{corpus}/{filename}"
        if _is_text_markdown(filename):
            with open(file_path, "r", encoding="utf-8") as file:
                content = file.read()
            documents.append(
                Document(page_content=content, metadata={"source": src, "corpus": corpus})
            )
        elif filename.endswith(".pdf"):
            with pdfplumber.open(file_path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    content = page.extract_text()
                    if content:
                        documents.append(
                            Document(
                                page_content=content,
                                metadata={
                                    "source": src,
                                    "corpus": corpus,
                                    "page": page_num,
                                },
                            )
                        )
    return documents


def process_vector_data(directory_path, index_name, embeddings):
    text_documents = load_text_documents(directory_path)
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120)
    all_splits = text_splitter.split_documents(text_documents)
    faiss_vectorstore = FAISS.from_documents(documents=all_splits, embedding=embeddings)
    faiss_vectorstore.save_local(index_name)
    return faiss_vectorstore


def try_load_feedback_session_index(embeddings) -> FAISS | None:
    """Load separate session-feedback FAISS dir if present."""
    path = FEEDBACK_SESSION_INDEX_NAME
    if not os.path.isdir(path):
        return None
    try:
        return FAISS.load_local(path, embeddings, allow_dangerous_deserialization=True)
    except Exception:
        return None


def ingest_feedback_chunk(
    text_data: str,
    faiss_vectorstore: FAISS | None,
    index_name: str,
    embeddings,
    *,
    metadata: dict[str, Any] | None = None,
    extra_doc_metadata: dict[str, Any] | None = None,
) -> FAISS:
    """
    Append (or create) feedback chunks on disk. If ``faiss_vectorstore`` is ``None``, builds a new index.
    """
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=120)
    meta: dict[str, Any] = {"kind": "feedback"}
    if metadata:
        meta.update(metadata)
    if extra_doc_metadata:
        meta.update(extra_doc_metadata)
    all_splits = text_splitter.split_documents(
        [Document(page_content=text_data, metadata=meta)]
    )
    if faiss_vectorstore is None:
        vs = FAISS.from_documents(documents=all_splits, embedding=embeddings)
        vs.save_local(index_name)
        return vs
    faiss_vectorstore.add_documents(documents=all_splits, embedding=embeddings)
    faiss_vectorstore.save_local(index_name)
    return faiss_vectorstore


def load_new_data(
    text_data: str,
    faiss_vectorstore: FAISS,
    index_name: str,
    embeddings,
    *,
    metadata: dict[str, Any] | None = None,
):
    """Append feedback text to an existing store (legacy API; use ``ingest_feedback_chunk`` for new code)."""
    return ingest_feedback_chunk(
        text_data,
        faiss_vectorstore,
        index_name,
        embeddings,
        metadata=metadata,
    )


def persist_feedback_to_indexes(
    ingest_text: str,
    rel_path: str,
    embeddings,
    merged_vs: FAISS,
    feedback_vs: FAISS | None,
    feedback_index_mode: str,
) -> tuple[FAISS, FAISS | None]:
    """
    Write ingest text to merged FAISS, session-feedback index, or both (disk + in-memory stores).
    ``feedback_index_mode``: ``merged_only`` | ``session_only`` | ``both``.
    """
    meta: dict[str, Any] = {"source": rel_path, "kind": "feedback"}
    fb_partition = {"corpus_partition": "feedback"}
    mode = feedback_index_mode.strip().lower()
    if mode not in ("merged_only", "session_only", "both"):
        mode = "merged_only"
    if mode in ("merged_only", "both"):
        merged_vs = ingest_feedback_chunk(
            ingest_text, merged_vs, MERGED_INDEX_NAME, embeddings, metadata=dict(meta)
        )
    if mode in ("session_only", "both"):
        feedback_vs = ingest_feedback_chunk(
            ingest_text,
            feedback_vs,
            FEEDBACK_SESSION_INDEX_NAME,
            embeddings,
            metadata=dict(meta),
            extra_doc_metadata=fb_partition,
        )
    return merged_vs, feedback_vs


def build_merged_vectorstore(embeddings, verbose: bool = True) -> FAISS:
    """Ingest vectorDataOne–Four, merge, save under MERGED_INDEX_NAME."""
    if verbose:
        print("Processing vectorDataOne...")
    faiss_vectorstore_one = process_vector_data("./vectorDataOne", "vectorDataOne_index", embeddings)
    if verbose:
        print("Processing vectorDataTwo...")
    faiss_vectorstore_two = process_vector_data("./vectorDataTwo", "vectorDataTwo_index", embeddings)
    if verbose:
        print("Processing vectorDataThree...")
    faiss_vectorstore_three = process_vector_data("./vectorDataThree", "vectorDataThree_index", embeddings)
    if verbose:
        print("Processing vectorDataFour...")
    faiss_vectorstore_four = process_vector_data("./vectorDataFour", "vectorDataFour_index", embeddings)
    faiss_vectorstore_one.merge_from(faiss_vectorstore_two)
    faiss_vectorstore_one.merge_from(faiss_vectorstore_three)
    faiss_vectorstore_one.merge_from(faiss_vectorstore_four)
    faiss_vectorstore_one.save_local(MERGED_INDEX_NAME)
    return faiss_vectorstore_one


def _chat_history_turns_limit() -> int:
    raw = os.environ.get("NEUROCHAT_CHAT_HISTORY_TURNS", "4").strip()
    try:
        n = int(raw)
    except ValueError:
        return 4
    return max(0, min(n, 32))


def _chat_history_chars_limit() -> int:
    raw = os.environ.get("NEUROCHAT_CHAT_HISTORY_CHARS", "3500").strip()
    try:
        n = int(raw)
    except ValueError:
        return 3500
    return max(256, min(n, 32000))


def build_chat_history_context(prior_messages: list[dict[str, Any]]) -> str:
    """
    Format prior user/assistant turns (excludes the current user message) for the RAG prompt.
    Oldest→newest; truncated by ``NEUROCHAT_CHAT_HISTORY_CHARS`` from the end.
    """
    if not prior_messages:
        return ""
    max_turns = _chat_history_turns_limit()
    max_chars = _chat_history_chars_limit()
    chunks: list[str] = []
    i = len(prior_messages) - 1
    turns = 0
    while i >= 0 and turns < max_turns:
        if prior_messages[i].get("role") != "assistant":
            i -= 1
            continue
        a = str(prior_messages[i].get("content", ""))
        if i > 0 and prior_messages[i - 1].get("role") == "user":
            u = str(prior_messages[i - 1].get("content", ""))
            chunks.insert(0, f"User: {u}\nAssistant: {a}")
            i -= 2
            turns += 1
        else:
            i -= 1
    text = "\n\n".join(chunks).strip()
    if len(text) > max_chars:
        text = text[-max_chars:]
    return text


def format_numbered_context(docs: list[Document]) -> tuple[str, list[dict[str, Any]]]:
    """Build LLM context with [n] labels and parallel citation metadata for the UI."""
    citations: list[dict[str, Any]] = []
    parts: list[str] = []
    per_chunk_cap = 2800
    for i, doc in enumerate(docs, 1):
        meta = doc.metadata or {}
        src = meta.get("source", "unknown")
        page = meta.get("page")
        kind = meta.get("kind")
        partition = meta.get("corpus_partition")
        loc = str(src)
        if partition == "feedback":
            loc = f"[session feedback] {loc}"
        if page is not None:
            loc = f"{loc} (page {page})"
        body = doc.page_content or ""
        snippet = body if len(body) <= per_chunk_cap else body[:per_chunk_cap] + "…"
        parts.append(f"[{i}] {loc}\n{snippet}")
        excerpt = body[:360] + ("…" if len(body) > 360 else "")
        entry: dict[str, Any] = {"id": i, "source": str(src), "excerpt": excerpt}
        if page is not None:
            entry["page"] = page
        if kind:
            entry["kind"] = kind
        if partition:
            entry["corpus_partition"] = partition
        citations.append(entry)
    context = "\n\n---\n\n".join(parts)
    return context, citations


def _retrieve_docs(vectorstore: FAISS, query: str, k: int) -> list[Document]:
    retriever = vectorstore.as_retriever(search_kwargs={"k": k})
    invoke_r = getattr(retriever, "invoke", None)
    if callable(invoke_r):
        out = invoke_r(query)
        return list(out) if out is not None else []
    return list(retriever.get_relevant_documents(query))


def run_rag_turn(
    query: str,
    faiss_vectorstore: FAISS,
    llm_model: str,
    *,
    temperature: float = 0.2,
    num_predict: int | None = None,
    chat_history: str = "",
    k: int | None = None,
    feedback_vectorstore: FAISS | None = None,
    k_feedback: int | None = None,
) -> dict[str, Any]:
    """
    Retrieve → numbered context with metadata → single LLM call. Same retriever design as before,
    with optional multi-turn ``chat_history`` and inline [n] citations in the answer.

    If ``feedback_vectorstore`` is set and ``k_feedback`` > 0, takes ``k - k_feedback`` chunks
    from the primary (merged corpus) store and ``k_feedback`` from the session-feedback store.
    """
    k_total = k if k is not None else RETRIEVER_K
    k_fb = k_feedback if k_feedback is not None else 0
    if feedback_vectorstore is None or k_fb <= 0:
        docs = _retrieve_docs(faiss_vectorstore, query, k_total)
    else:
        k_fb = min(k_fb, k_total)
        k_main = max(1, k_total - k_fb)
        docs_main = _retrieve_docs(faiss_vectorstore, query, k_main)
        docs_fb = _retrieve_docs(feedback_vectorstore, query, k_fb)
        docs = list(docs_main) + list(docs_fb)
    context, citations = format_numbered_context(docs)
    ch = (chat_history or "").strip() or "(none)"
    n = num_predict if num_predict is not None else _ollama_num_predict()
    prompt = PromptTemplate(
        input_variables=["chat_history", "context", "question"],
        template=QA_TEMPLATE_MULTITURN,
    )
    prompt_text = prompt.format(chat_history=ch, context=context, question=query)
    llm = Ollama(
        model=llm_model,
        base_url=ollama_base_url(),
        temperature=temperature,
        num_predict=n,
    )
    invoke = getattr(llm, "invoke", None)
    raw = invoke(prompt_text) if callable(invoke) else llm(prompt_text)
    answer = raw.strip() if isinstance(raw, str) else str(raw).strip()
    return {
        "result": answer,
        "source_documents": docs,
        "citations": citations,
        "retrieval_k": k_total,
    }
