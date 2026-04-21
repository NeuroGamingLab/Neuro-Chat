'''
Summary: dream_launch.py runs the dream state: retrieval-grounded creative text from vectorDataFour.

Usage:
  python dream_launch.py <seconds in dream state> <ollama model name>

Requires Ollama (see OLLAMA_HOST, default http://127.0.0.1:11434) and the same embedding setup as the main app.
'''
import os
import sys
import time
from datetime import datetime

from langchain_core.prompts import PromptTemplate
from langchain_community.llms import Ollama
from langchain_classic.chains import RetrievalQA

from rag_core import make_embeddings, process_vector_data
from port_checker import check_port, ollama_base_url, ollama_host_port
import warnings

warnings.filterwarnings("ignore")

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")


def generate_dream_state(dream_qa_chain):
    """Use RetrievalQA so the LLM receives real chunks from vectorDataFour."""
    question = (
        "From the retrieved context only: pick a pivotal moment or strong theme and write "
        "an imaginative fictional story inspired by it. Do not invent facts that contradict the context."
    )
    out = dream_qa_chain({"query": question})
    return out.get("result", str(out))

def dream_loop(dream_qa_chain, duration_sec):
    start_time = time.time()
    while time.time() - start_time < duration_sec:
        dream_state_content = generate_dream_state(dream_qa_chain)
        timestamp = int(time.time())
        filename = f"vectorDataFour/dream_result_{timestamp}.txt"
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        with open(filename, 'w', encoding='utf-8') as file:
            file.write(f"The DREAM Date and Time: {current_time}\n\n{dream_state_content}")

        print(f"\nDream saved to {filename}\n")
        time.sleep(5)

    print("Exiting dream state...")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python dream_launch.py <seconds in the dream state> <llm model>")
        sys.exit(1)

    duration = int(sys.argv[1])
    model_name = sys.argv[2]

    _h, _p = ollama_host_port()
    if not check_port():
        print(f"\nOllama is not reachable at {_h}:{_p}. Start Ollama or set OLLAMA_HOST.")
        sys.exit(1)

    print("Launching Dream (vectorDataFour)...")
    embeddings = make_embeddings()
    vectorDataFour_index = "vectorDataFour_index"
    faiss_vectorstore_four = process_vector_data("./vectorDataFour", vectorDataFour_index, embeddings)
    faiss_retriever_four = faiss_vectorstore_four.as_retriever(search_kwargs={"k": 5})

    dream_template = """You are in a dream state. The following context was retrieved from the vector database. Use it as the sole grounding for your answer.

Context:
{context}

Question: {question}

Write a vivid, imaginative fictional story (several paragraphs) that grows out of the context. If the context is empty or too thin, say briefly that the dream has no images to build on."""

    QA_CHAIN_PROMPT_DREAM = PromptTemplate(
        input_variables=["context", "question"],
        template=dream_template,
    )

    dream_llm = Ollama(
        model=model_name,
        base_url=ollama_base_url(),
        temperature=1.2,
    )

    dream_qa_chain = RetrievalQA.from_chain_type(
        llm=dream_llm,
        retriever=faiss_retriever_four,
        chain_type_kwargs={"prompt": QA_CHAIN_PROMPT_DREAM},
    )

    dream_loop(dream_qa_chain, duration)
