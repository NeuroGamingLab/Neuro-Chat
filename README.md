# Harnessing Collective Intelligence

**Repository description.** Local retrieval-augmented generation (**RAG**) that merges **TXT**, **Markdown**, and **PDF** corpora into combined **FAISS** vector indexes, queries them with **LangChain** and **Ollama** (embeddings via **Hugging Face**), and optionally runs a **feedback loop** so model outputs enrich later retrieval. **NeuroChat** (`neurochat.py`) is a **Streamlit** chat UI with YAML-driven **prompt guard** and configurable feedback ingest; **`dream_launch.py`** adds an optional creative “dream” path over a separate corpus. Ships with **Docker Compose** and **Helm** / **Argo CD** examples under **`deploy/`**.

## Architecture

![Architecture diagram: seeds → chunks → embeddings, multi-index FAISS retrieval, optional dream path and loop, SME-style LLM answer, feedback into the corpus](assets/image-1.png)

*Completely self-contained, featuring Multi-VectorDB, Multi-LLM Model, Multi-Dimensional Embedding Index, and an integrated Dream Index.*

---

## vectorData folders: intended roles

| Folder | Intended role in the design |
|--------|----------------------------|
| **vectorDataOne** | **Seed corpus** — one of two sources for base knowledge in the merged vector store. Put `.txt` / `.md` / `.pdf` here that should ground retrieval. |
| **vectorDataTwo** | **Seed corpus** — a second independent document source merged into the same system (multiple corpora → one “collective” index). |
| **vectorDataThree** | **LLM answer / output store** — the app writes each QA reply to `result_<timestamp>.txt` and indexes this folder as part of the **feedback loop** so later retrieval can use prior answers. |
| **vectorDataFour** | **Dream outputs** — creative “dream” text (e.g. from `dream_launch.py`) as `dream_result_<timestamp>.txt`; indexed for the dream path, separate from normal Q&A. |

So in short:

- **vectorDataOne** and **vectorDataTwo** — **input knowledge** (documents you choose to ingest).  
- **vectorDataThree** — **persistent answers** from the interactive loop (and any extra text you place here to ingest).  
- **vectorDataFour** — **dream-generated** text, separate from standard Q&A.

Each `vectorData*/readme.txt` repeats that folder’s intended role.

---

## What runs where

| Component | Role | Requirement |
|-----------|------|-------------|
| **Python app** | Loads `.txt`/`.md`/`.pdf` from `vectorDataOne`–`vectorDataFour`, builds/merges FAISS indexes, interactive Q&A | Python **3.9+** (3.10+ recommended) |
| **Ollama** | LLM inference for answers and dream text | [Ollama](https://ollama.com) installed and running; API on **`localhost:11434`** (default) |
| **Hugging Face Hub** | Downloads the embedding model on first use | Internet access first run; model **`BAAI/bge-base-en-v1.5`** |
| **PyTorch** | Pulled in by `sentence-transformers` (CPU build is typical) | Sufficient RAM/disk for embedding runs (see below) |
| **FAISS** | Vector search (`faiss-cpu` in `requirements.txt`) | CPU; no GPU required |

Embeddings are fixed in code to **`BAAI/bge-base-en-v1.5`** (via `HuggingFaceEmbeddings`). The **Ollama model name** is whatever you pass on the command line (must exist in `ollama list`).

---

## Python dependencies

Install everything with:

```bash
pip install -r requirements.txt
```

Pinned in `requirements.txt`:

- `pdfplumber` — PDF text extraction  
- `langchain`, `langchain_core`, `langchain_huggingface`, `langchain_community` — chains, FAISS integration, Ollama LLM  
- `sentence-transformers` — required by `HuggingFaceEmbeddings` (also installs **PyTorch**, **transformers**, etc.)  
- `faiss-cpu` — approximate nearest-neighbor index  

**Disk / memory:** First embedding run downloads **`BAAI/bge-base-en-v1.5`** and PyTorch wheels if missing—plan for several GB free. Large Ollama models (e.g. tens of GB) are separate from Python deps.

---

## Prerequisites checklist

1. **Python** 3.9 or newer on your PATH.  
2. **Ollama** running (`ollama serve` or the desktop app) so **`127.0.0.1:11434`** accepts connections.  
3. **`ollama pull <model>`** for the model name you will pass to the script (example: `ollama pull llama3.1`).  
4. **Network** for the first Hugging Face download (embedding model).  
5. **Project data:** place `.txt`, `.md` (Markdown), and/or `.pdf` files under `vectorDataOne`, `vectorDataTwo`, `vectorDataThree`, and `vectorDataFour` as needed (folders may contain only readmes; empty corpora still “work” but add little to retrieval).

---

## Setup

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

Confirm Ollama:

```bash
ollama list
# optional: curl -s http://127.0.0.1:11434/api/tags
```

### Docker (Ollama + `llama3.2` + app)

Yes, you can run the stack in containers: **`docker-compose.yml`** starts an **Ollama** service that runs **`ollama pull llama3.2`** on first boot (stored in a volume), and a **harness** service that points **`OLLAMA_HOST=http://ollama:11434`** at that service.

```bash
docker compose build
docker compose up
```

- **Resources:** Default **`llama3.2`** is lighter than very large models; still ensure Docker has enough disk/memory for your model. First start may take a while while the model pulls.
- **Interactive REPL:** The main script reads from stdin — use **`docker compose run --rm harness`** (or `docker compose up` with `stdin_open` / `tty` as in the compose file) so you can type queries.
- **Local Ollama without Docker:** Unset `OLLAMA_HOST` or set it to `http://127.0.0.1:11434` (default).

### NeuroChat (Streamlit UI)

**NeuroChat** (`neurochat.py`) is the web UI for **Harnessing Collective Intelligence**. It chats against the same **LangChain** + **FAISS** retrieval stack as the CLI, answers with your chosen **Ollama** model, supports configurable prompt safety via **`policies.yaml`**, and—when the **feedback loop** is enabled—summarizes exchanges and updates the **FAISS**-backed vector indexes so later sessions can retrieve prior Q&A and retrieval improves over time. Run with **Streamlit** locally or beside Ollama in **Docker** / **Kubernetes** (see **`deploy/`**).

```bash
cd /path/to/project
source .venv/bin/activate   # after pip install -r requirements.txt
streamlit run neurochat.py
```

With Docker Compose (starts after Ollama is healthy):

```bash
docker compose up -d neurochat
```

Open **http://localhost:8501**. Use the sidebar **Ollama model** field or set **`NEUROCHAT_MODEL`** in the environment. The **Max output tokens** slider (default **672**, up to **4096**) sets Ollama `num_predict` for that session. The **`NEUROCHAT_NUM_PREDICT`** environment variable applies to the CLI (`collecitve-intelligence-6.py`) when not passing a slider.

**Prompt guard:** The sidebar **Prompt guard** toggle turns checks on or off for the current session. The **first-load default** for that toggle comes from **`neurochat_prompt_guard_enabled`** in **`policies.yaml`** (if the file is missing or the key is absent, the default is off). Checks use the vendored **`llm_prompt_guard`** stack. Set **`NEUROCHAT_PROMPT_GUARD=0`** to force-disable regardless of the toggle. Use **`NEUROCHAT_PROMPT_GUARD_CONFIG`** for an absolute path to the YAML file.

### Kubernetes / Argo CD

Helm chart (Ollama + NeuroChat, PVC, optional Ingress and HF token) and an example Argo CD `Application` live under **`deploy/`**. See **`deploy/README.md`** for building images, `helm upgrade --install`, and registering the app in Argo CD.

---

## Run the main program

The entry point is **`collecitve-intelligence-6.py`** (filename spelling as in the repo).

```bash
source .venv/bin/activate
python collecitve-intelligence-6.py <ollama-model-name>
```

**Example:**

```bash
python collecitve-intelligence-6.py llama3.1
```

The script will:

1. Build FAISS indexes from each `vectorData*` directory and merge them.  
2. Refuse to start if port **11434** is closed (Ollama not reachable).  
3. Loop on stdin: type questions, or `exit` to quit.  
4. Append each answer into `vectorDataThree/result_<timestamp>.txt` and merge it into the index through the **feedback loop**.

### Dream mode (from the same running process)

While the main program is running, you can spawn the dream helper in a **separate process**:

```text
dream <seconds> [<ollama-model>]
```

- **`<seconds>`** — how long the dream loop runs (sleep between generations is fixed in code).  
- **`[<ollama-model>]`** — optional; defaults to the same model you passed when starting the main script.

Example: `dream 120 llama3.1`

That command starts **`dream_launch.py`** in the background with the same behavior as running it directly (see below).

---

## Neural Dream Launcher: *The dream script (`dream_launch.py`)*

The dream path is **optional**. You can run it **standalone** or spawn it from the main program with the `dream …` command above.

### What it does (mechanics)

1. **Corpus scope** — It builds and queries a FAISS index from **`vectorDataFour` only** (not the merged four-folder index used by the main Q&A loop). Text and PDFs in that folder are chunked, embedded with the same Hugging Face model as the rest of the app, and stored for retrieval.

2. **Timed loop** — You pass a **duration in seconds**. Until that window ends, the script repeats a cycle every few seconds (fixed pause in code).

3. **Each cycle is RAG** — For every cycle, **`dream_launch.py`** runs a **retrieval-augmented** step: it pulls relevant chunks from that index, injects them as **context** into a **dream-specific** prompt, and asks **Ollama** to produce a **narrative** answer. So each “dream” is **grounded in retrieved snippets**, not a bare one-off prompt with no documents.

4. **Output** — Each generation is written to **`vectorDataFour/dream_result_<timestamp>.txt`**, with a header marking it as dream output.

5. **Ollama** — The script checks that **port 11434** is reachable before starting, same idea as the main program.

### How this differs from the main interactive Q&A

| | Main program (`collecitve-intelligence-6.py`) | Dream script (`dream_launch.py`) |
|---|--------------------------------|----------------------------------|
| **Index** | Merges **all four** `vectorData*` folders into one store | Uses **`vectorDataFour` only** |
| **Style** | Short, factual answers tied to the merged corpora | Creative **fiction**-style story, higher **temperature** on the LLM |
| **Prompt** | Concise “helpful answer” from context | Instructions to write an **imaginative** story from retrieved context |

### Why it is called a “dream”

In this project, **“dream” is a metaphor**, not a simulation of sleep or brain activity. The main loop is tuned for **grounded Q&A**; the dream script is tuned for **open-ended, story-like** generation while still **anchoring** the model to whatever lives in **`vectorDataFour`** via retrieval. The name signals **creative, non-literal** continuation of that material—**not** that the system models real dreaming.

### Getting useful dreams

Retrieval quality depends on **what you put in `vectorDataFour`**. If the folder only has tiny readmes or little text, retrieved context will be thin and stories may feel vague. Adding richer `.txt` / `.md` / `.pdf` content gives the model more to retrieve and weave into each dream.

### Run the dream script alone

```bash
python dream_launch.py <seconds> <ollama-model-name>
```

No extra TCP client or secondary port is required; the script runs the dream loop immediately after building the index and checking Ollama.

---

## Corpus scripts (optional maintenance)

- **`scripts/convert_fiat_to_btc.py`** — Replaces **`$…`** amounts in the `vectorDataOne`–`vectorDataFour` text files with **approximate bitcoin** values (`≈… BTC`). Uses fixed reference constants in the script: **`BTC_USD`** (USD per 1 BTC) and **`CAD_USD`** (USD per 1 CAD). Amounts written as **`$… CAD`** are treated as Canadian dollars. Edit those constants if you need a different snapshot; **do not re-run** on text that is already in BTC unless you restore the original files from git.
- **`scripts/anonymize_vector_data.py`** — Earlier one-shot pass for redactions and related corpus edits (see script docstring). Running it again can re-scale values; prefer a clean checkout if you need to re-apply.

---

## Cleanup

To remove regenerated FAISS index directories and saved run outputs:

```bash
chmod +x clean-up.sh   # once, if needed
./clean-up.sh
```

This deletes `vectorData*_index/`, `merged_vectorData_index/`, `vectorDataThree/result_*`, and `vectorDataFour/dream_*`.

---

## Troubleshooting

- **`Port 11434 is not open`** — Start Ollama; ensure nothing else blocks that port.  
- **`Could not import sentence_transformers`** — Run `pip install -r requirements.txt` inside the same venv.  
- **First run is slow / large download** — Normal: Hugging Face embedding model and possibly PyTorch.  
- **macOS `NotOpenSSLWarning` (urllib3 / LibreSSL)** — Often harmless; upgrading Python or OpenSSL can clear it.  
- **Out of memory** — Use a smaller Ollama model or close other apps; embedding uses CPU RAM.

---

## Concept (short)

The project explores **collective intelligence** by merging multiple vector stores and using a **feedback loop** to route prior model outputs into the index so later queries can retrieve them—plus an optional **dream** stream for creative generation.

Keywords: Collective Intelligence, Vectors, VectorDB, RAG, FAISS, Ollama, LangChain, Inclusivity, Machine Learning.
