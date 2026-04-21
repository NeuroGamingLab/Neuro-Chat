# Security Audit Guard report

---

## Target

- **Path / repo:** `Harnessing-Collective-Intelligence-main` (full tree: Python app, `llm_prompt_guard`, `deploy/helm`, Docker)
- **Audit type:** **Full + Canada / sovereignty (steps 1–18)** — README and `policies.yaml` reference Canadian identifiers (SIN), classification-style prompt guards, and container/K8s deployment; cross-border LLM/embedding usage is in scope.
- **Date:** 2026-04-21
- **Audience:** Developers / research operators deploying locally or to shared clusters

---

## Executive summary

**Harnessing Collective Intelligence / NeuroChat** is a local-first RAG stack: Streamlit UI and CLI query merged **FAISS** indexes, call **Ollama** over HTTP, optionally ingest feedback into disk and indexes, and apply YAML **prompt guards**. There is **no substitute for organizational policy**: the codebase shows **defense-in-depth patterns** (safe YAML load, argv-style subprocess calls, policy regexes) but **NeuroChat’s unlock is weak**, **ingress/TLS and auth are not on by default in Helm**, **`OLLAMA_HOST` is fully attacker-controlled if the process env is compromised** and enables **SSRF-style fetches** to arbitrary URLs from the NeuroChat process, and **Python dependencies are largely unpinned**, increasing supply-chain drift. No hardcoded cloud/API secrets were observed in reviewed files; **HF tokens** are intended to be injected via Kubernetes Secrets.

**Overall posture:** acceptable for **trusted local development** with **Caution** before production or regulated data until auth, TLS, network allowlisting for LLM endpoints, pinning, and data-classification practices are addressed.

---

## Risk rating

**Overall:** **Caution**

| Level | Meaning |
|-------|---------|
| **Safe** | No material issues found; minor nits only. |
| **Caution** | Issues that need fixes, scope limits, or monitoring before trusting in sensitive environments. |
| **Risky** | Serious vulnerability signals, exfiltration or destructive patterns, or strong supply-chain concerns—do not treat as production-ready without remediation. |

---

## Findings by category

| Category | Status (clear / issue / N/A) | Notes |
|----------|------------------------------|--------|
| Surface & metadata | **issue** | Multiple entrypoints (CLI, Streamlit, `dream_launch.py`, Helm); Streamlit binds `0.0.0.0` in containers—expected but increases exposure if ports are reachable. |
| Injection & unsafe interpretation | **clear** | No SQL; subprocess uses argument lists (`dream_launch.py` spawn); `yaml.safe_load` for policies. Regex guard blocks obvious `eval`/`exec` patterns in responses. **Residual:** LLM prompt injection remains a product-level risk for any RAG app. |
| Sensitive data / exfiltration | **issue** | Queries/answers can be printed (CLI) and written under `vectorDataThree/`; feedback loop **persists** content for retrieval—high risk if users paste **PII/PHI/Protected** data. NeuroChat fetches Ollama tags via **`OLLAMA_HOST`**-derived URL (`neurochat.py`)—see SSRF. |
| Destructive or unsafe operations | **clear** | `clean-up.sh` uses `rm -rf` on index dirs and globs—**operator-driven** only, not invoked by the app. Helm `docker compose down --rmi all` in `scripts/docker-hub-build-push.sh` is aggressive for shared runners (documented in deploy README). |
| Obfuscation / encoding | **clear** | No suspicious base64 payloads in reviewed scripts. |
| Dependencies / typosquatting | **issue** | `requirements.txt` pins only Streamlit and PyYAML; **langchain/torch/transformers stack floats**—reproducibility and incident response harder. Names appear legitimate (no obvious typosquat). |
| Claims vs reality | **issue** | Prompt guard and `policies.yaml` imply strong safety; **effectiveness depends on regex** and cannot replace auth, classification workflow, or data minimization for GC Protected content. |
| Behavioral summary | **issue** | Runtime: local file read for corpora, optional HF Hub download, HTTP to Ollama, optional external JSON from **`OLLAMA_HOST`**. Feedback writes to repo paths. |
| Secrets & PII (step 9) | **issue** | No live API keys found in reviewed sources. **HF_TOKEN** supplied via Helm Secret pattern when enabled—good. **Passphrase** in NeuroChat is derived from calendar day (5-bit binary)—**not** a security boundary. |
| Persistence & trust hooks (step 10) | **clear** | No unexpected git hooks or cron in repo. CI workflows not present in tree reviewed. |
| Lateral movement / abuse (step 11) | **issue** | If Streamlit or env is attacker-controlled, **`OLLAMA_HOST=http://169.254.169.254/...`** (example) could abuse cloud metadata URL patterns—**mitigate** with fixed sidecar URLs, network policy, or **disallow non-Ollama schemes/hosts** in app config. |
| Integrity & deception (step 12) | **clear** | Helm `values.yaml` uses **image tags with commit SHA** (`0727c7cd…`)—good provenance signal; compose/Ollama still use moving `latest` bases elsewhere—track separately. |
| Jurisdiction & retention — Canada (step 13) | **issue** | **Policies** include **SIN** and Canadian-framed rules—align runtime **logging, backups, and retention** of `vectorData*` and feedback files with **PIPEDA / provincial** expectations if processing personal information; **not documented** in-repo as privacy program. |
| Data residency & replication (step 14) | **issue** | **Hugging Face Hub** and default PyTorch/transformers download paths may use **non-Canadian** infrastructure unless org routes via mirror/private cache. **Kubernetes `values`** do not pin regions; **Ollama PVC** optional—define **primary region** for clusters holding corpora. |
| Cross-border & subprocessors (step 15) | **issue** | **Ollama** (local), **HF** (embeddings), optional **cloud** if models pulled remotely. **Argo CD / ingress / nginx** add operators—list in privacy assessments. No documented **DPA** coverage in repo. |
| Cryptography & key sovereignty (step 16) | **issue** | **Ingress TLS disabled by default** (`values.yaml`); enable TLS for any non-local exposure. **Streamlit** cookies/session—not audited in depth; treat as **HTTP application** risks. |
| Protected A/B/C & segregation (step 17) | **issue** | Policies **block classification strings** in prompts—**positive** guardrail—but **do not** authorize processing **Protected** data in an unmanaged deployment. **Segregation** of dev/stage/prod indexes and **no Protected** in public models must be **organizational**, not code-only. |
| Incident, breach, spillage (step 18) | **issue** | No **incident playbook**, breach notification mapping, or **spillage** procedure in-repo; **feedback fingerprints** (`vectorDataThree/.feedback_fingerprints.json` per README patterns) may help forensics if preserved—define retention. |

---

## Audit notes (steps 1–8)

1. **Surface & metadata:** Monorepo: `neurochat.py`, `collecitve-intelligence-6.py`, `rag_core.py`, `dream_launch.py`, `llm_prompt_guard/`, `deploy/helm/collective-intelligence/`, `docker-compose.yml`, `scripts/*.sh`. Trust boundary: **user/browser → Streamlit → Ollama/HF/filesystem**.

2. **Injection:** User queries flow to retrieval + LLM; **policy** regex layer only. **`subprocess.Popen([sys.executable, "dream_launch.py", seconds, model_name])`**—list argv, no shell—**model name** should stay alphanumeric (Ollama convention); low shell-injection risk.

3. **Sensitive data:** **Printing** retrieved chunk previews and answers in CLI; Streamlit chat displays messages. **Risk** when corpora or prompts contain secrets.

4. **Destructive ops:** `clean-up.sh` destructive; **explicit** operator use.

5. **Obfuscation:** None flagged.

6. **Dependencies:** Many unpinned top-level deps; **Docker** layers bake `pip install -r requirements.txt`—lockfile absent.

7. **Claims vs reality:** README presents optional guard and feedback loop; **guards are pattern-based**, not completeness guarantees.

8. **Behavioral:** Startup may **download** embedding models; **writes** FAISS indexes and feedback artifacts under project directories.

---

## Audit notes (steps 9–12)

9. **Secrets:** Grep-style review of `*.py`, `*.yml`, `*.yaml`, `*.sh` found **no live API tokens**; Helm uses `secretKeyRef` for HF token. Docker Hub scripts prompt interactive login.

10. **Persistence:** Standard project files only.

11. **Pivoting:** **`fetch_ollama_model_names`** builds URL from `OLLAMA_HOST` + `/api/tags`—**SSRF** class risk if env is untrusted; Kubernetes should set **explicit** internal service URL only.

12. **Integrity:** Image tags by Git SHA in Helm values—good; document recomputation when retagging.

---

## Audit notes (steps 13–18 — Canada / sovereignty)

13. **Jurisdiction / retention:** **SIN** rules in `policies.yaml` indicate awareness of Canadian ID formats; operators need **lawful basis**, **retention limits**, and **secondary use** controls for chat logs and **feedback loop** persistence.

14. **Residency:** Default HF and public model endpoints may cross borders—**air-gapped mirrors** or **Canada-region clusters** if contract requires.

15. **Subprocessors:** Enumerate **Hugging Face**, **container registry**, **Argo CD**, **ingress controller**, **Ollama** model registry sources in DPIA/subprocessor register.

16. **Crypto:** Enforce **TLS** on ingress; consider **mTLS** or network policies for Ollama service in-cluster.

17. **Protected:** Regex blocks are **not** accreditation to handle **Protected B/C**; assume **unclassified** deployment until authority says otherwise.

18. **Incident:** Add **runbook**: revoke K8s secrets, rotate HF tokens, scope **vectorData** backups, **notify** per PIPEDA/Quebec Law 25 if personal data in scope; **Indigenous/community** datasets need agreement-specific clauses (not in repo).

---

## Runtime guard notes

Not applicable (static review only).

---

## Recommendations

1. **Authentication & network:** Replace day-based passphrase with **real IdP/OIDC** or VPN for any non-local NeuroChat; put **NetworkPolicy** / firewall so only the UI tier reaches Ollama.
2. **OLLAMA_HOST:** Validate scheme/host (e.g. allowlist cluster DNS name for Ollama service only) before `urlopen` to **`/api/tags`** to reduce SSRF.
3. **Dependencies:** Add **`pip-tools`/`uv` lockfile** or pin major versions in `requirements.txt` for reproducible builds.
4. **TLS:** Set **`ingress.tls: true`** and cert manager integration in production Helm values.
5. **Data:** Classify whether **`vectorData*`** may hold personal information; if yes, document **retention**, **encryption at rest** for PVCs, and **minimize** feedback-loop persistence for sensitive chats.
6. **Canada / GC:** If processing **Canadian PI** or **Protected**-class data, complete **privacy assessment** and **residency** choices before production; treat **HF public Hub** as a **cross-border subprocessor** unless mirrored.

---

## Artifacts reviewed

- `README.md`, `requirements.txt`, `policies.yaml`
- `neurochat.py`, `neurochat_prompt_guard.py`, `rag_core.py`, `collecitve-intelligence-6.py`, `dream_launch.py`, `port_checker.py`, `feedback_* .py`
- `llm_prompt_guard/*.py`
- `Dockerfile`, `docker-compose.yml`, `docker/Dockerfile.ollama`, `docker/ollama-entrypoint.sh`
- `.dockerignore`, `clean-up.sh`
- `deploy/helm/collective-intelligence/values.yaml`, `templates/neurochat-deployment.yaml`, `templates/secret.yaml`, `templates/ingress.yaml`, `templates/ollama-deployment.yaml`
- `scripts/docker-hub-build-push.sh`, `scripts/k8s-argocd-deploy.sh` (spot)

---

*This report follows the Security Audit Guard template. Steps 13–18 are not legal advice; confirm with legal, privacy, and security owners.*
