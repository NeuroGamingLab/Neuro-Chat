'''
Collective Intelligence with State-Machine and Dream Injector.

Key Enhancements:
- Thread Control with stop_event: The dream_state_thread function now uses a stop_event to allow controlled stopping of the thread.
- File Saving in Dream State: The generated dream state content is saved to a file with a timestamp in the filename.
- Thread Synchronization: The thread is started and then joined, ensuring the main code waits for the dream_state_thread to complete before proceeding.
- Error Handling: Added a try-except block to handle incorrect dream command format.

Note:
vectorDataOne and vectorDataTwo contains the seeds of this multi-demensional VectorDB and multi-LLM with dream injector [LLM] 
vectorDataThree contains the results of the LLM response
vectorDataFour contains the dream results
'''

import os
import sys
import time
from datetime import datetime

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Mutable so the main loop can update without ``global`` (rate-limit for feedback ingest).
_FEEDBACK_INGEST_STATE = {"last_mono": None}

import warnings

warnings.filterwarnings("ignore")

from feedback_ingest_governance import check_duplicate_ingest, record_successful_ingest
from feedback_loop_policy import (
    effective_k_feedback,
    ingest_allowed,
    load_feedback_loop_policy,
    parse_feedback_index_mode,
    prune_oldest_feedback_files,
)
from rag_core import (
    build_merged_vectorstore,
    make_embeddings,
    persist_feedback_to_indexes,
    prepare_feedback_ingest_text,
    run_rag_turn,
    try_load_feedback_session_index,
)
from port_checker import check_port, ollama_host_port
import subprocess

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python faiss-llm-feedback.py <llm model>")
        sys.exit(1)

    llm_model = sys.argv[1]
    print(f"\nReceived LLM Model: {llm_model}")

    embeddings = make_embeddings()

    print("Processing vectorDataOne–Four (merge)...")
    faiss_vectorstore_one = build_merged_vectorstore(embeddings)
    feedback_vs = try_load_feedback_session_index(embeddings)

    _host, _port = ollama_host_port()
    if not check_port():
        print(f"\nOllama is not reachable at {_host}:{_port}. Set OLLAMA_HOST if needed.")
        sys.exit(1)

    print(f"\n\nCheck for information in the vectorDataOne, vectorDataTwo, vectorDataThree, and vectorDataFour.")
    print(f"\nPrompt suggestions:\nTell me about AI/ML Harness Engineering Scope")

    while True:
        if not check_port():
            print(f"\nOllama is not reachable at {_host}:{_port}. Exiting...")
            sys.exit(1)

        query = input("\n\nEnter your query (type 'exit' to quit): ")
        if query.lower() == "exit":
            print("Exiting...")
            break
        elif query.lower().startswith("dream"):
            try:
                parts = query.split()
                seconds = int(parts[1])
                model_name = parts[2] if len(parts) > 2 else llm_model

                subprocess.Popen([sys.executable, "dream_launch.py", str(seconds), model_name])

            except ValueError:
                print("\nInvalid format for 'dream' command. Use: dream <seconds>")

        else:
            pol = load_feedback_loop_policy(_BASE_DIR)
            k_fb = effective_k_feedback(pol, feedback_vs)
            result = run_rag_turn(
                query,
                faiss_vectorstore_one,
                llm_model,
                feedback_vectorstore=feedback_vs,
                k_feedback=k_fb,
            )
            answer_text = result.get("result", str(result))
            srcs = result.get("source_documents") or []
            cites = result.get("citations") or []
            if srcs:
                preview = srcs[0].page_content.replace("\n", " ")[:240]
                print(f"\n[Top retrieved chunk preview]\n{preview}...\n")
            if cites:
                print("[Citations]")
                for c in cites[:5]:
                    print(f"  [{c.get('id')}] {c.get('source')}")
            print(f"Answer:\n{answer_text}\n")

            ok_ingest, reason = ingest_allowed(
                pol,
                ui_enabled=True,
                last_ingest_monotonic=_FEEDBACK_INGEST_STATE["last_mono"],
            )
            if ok_ingest:
                max_c = int(pol.get("max_feedback_chars_per_ingest") or 8000)
                ingest_text = prepare_feedback_ingest_text(
                    query, result, llm_model, max_payload_chars=max_c
                )
                is_dup, dup_msg = check_duplicate_ingest(
                    _BASE_DIR, ingest_text, embeddings, pol
                )
                if is_dup:
                    print(f"[Feedback ingest skipped: {dup_msg}]\n")
                else:
                    timestamp = int(time.time())
                    filename = f"vectorDataThree/result_{timestamp}.txt"
                    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    os.makedirs(os.path.dirname(filename), exist_ok=True)
                    with open(filename, "w", encoding="utf-8") as file:
                        file.write(f"Date and Time: {current_time}\n\n{ingest_text}")

                    mode = parse_feedback_index_mode(pol)
                    faiss_vectorstore_one, feedback_vs = persist_feedback_to_indexes(
                        ingest_text,
                        filename,
                        embeddings,
                        faiss_vectorstore_one,
                        feedback_vs,
                        mode,
                    )
                    record_successful_ingest(_BASE_DIR, ingest_text, embeddings, pol)
                    prune_oldest_feedback_files(
                        _BASE_DIR, int(pol.get("max_feedback_files") or 500)
                    )
                    _FEEDBACK_INGEST_STATE["last_mono"] = time.monotonic()
            else:
                print(f"[Feedback ingest skipped: {reason}]\n")
