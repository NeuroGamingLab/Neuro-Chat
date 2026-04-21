FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY .streamlit/config.toml .streamlit/config.toml

COPY collecitve-intelligence-6.py dream_launch.py port_checker.py rag_core.py neurochat.py neurochat_prompt_guard.py feedback_loop_policy.py feedback_ingest_governance.py ./
COPY llm_prompt_guard ./llm_prompt_guard
COPY policies.yaml ./policies.yaml
COPY assets ./assets
COPY vectorDataOne ./vectorDataOne
COPY vectorDataTwo ./vectorDataTwo
COPY vectorDataThree ./vectorDataThree
COPY vectorDataFour ./vectorDataFour

ENV OLLAMA_HOST=http://ollama:11434
# Interactive stdin for the REPL
STOPSIGNAL SIGTERM

CMD ["python", "collecitve-intelligence-6.py", "gemma2:2b"]
