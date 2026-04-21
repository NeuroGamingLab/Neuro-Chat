# Security Audit Guard report (re-audit)

---

## Target

- **Path / repo:** `Harnessing-Collective-Intelligence-main` (Python, Streamlit, Helm, Docker)
- **Audit type:** **Full + Canada / sovereignty (steps 1–18)**
- **Date:** 2026-04-22
- **Audience:** Developers / operators / security reviewers

---

## Executive summary

This is a **repeat** of the full technical + Canada/sovereignty pass with refreshed file review. The stack remains a **local-first RAG** system (FAISS, LangChain, Ollama, optional feedback loop, YAML prompt guards). **New since the prior report:** **`.gitignore` currently excludes `llm_prompt_guard/`, `policies.yaml`, and `security-audits/`** from version control. That means **prompt-guard code and policy configuration may not ship with `git clone`**—CI/CD and peer review can **miss** the very controls this project relies on, or **Docker builds** that assume `COPY llm_prompt_guard` / `COPY policies.yaml` may **fail** on clean checkouts unless those paths are supplied another way. This is treated as a **governance and supply-chain** issue (step 6 / 10 / 12 / 17) until reverted or justified with an alternate secure distribution path.

Other themes unchanged: **weak NeuroChat passphrase**, **`OLLAMA_HOST`**-driven HTTP (**SSRF** class risk), **unpinned** Python dependencies except Streamlit/PyYAML, **ingress TLS off by default** in Helm samples, **feedback persistence** amplifying **PII** risk, and **no in-repo incident playbook**.

---

## Risk rating

**Overall:** **Risky** — primarily due to **`.gitignore` excluding prompt-guard sources and `policies.yaml`** (see Findings). If those ignore rules are **removed** or policies/guards are **explicitly** versioned and deployed by an approved alternate channel, reassess toward **Caution** for remaining items.

| Level | Meaning |
|-------|---------|
| **Safe** | No material issues found; minor nits only. |
| **Caution** | Issues that need fixes, scope limits, or monitoring before trusting in sensitive environments. |
| **Risky** | Serious vulnerability signals, exfiltration or destructive patterns, or strong supply-chain concerns—do not treat as production-ready without remediation. |

---

## Findings by category

| Category | Status | Notes |
|----------|--------|--------|
| 1 Surface & metadata | **issue** | Same as before: CLI, Streamlit, `dream_launch.py`, Helm; container listens `0.0.0.0`. |
| 2 Injection & unsafe interpretation | **clear** | `yaml.safe_load`; argv `subprocess`; regex guards. LLM prompt injection remains inherent to RAG. |
| 3 Sensitive data / exfiltration | **issue** | Chat + feedback files; CLI prints previews; **OLLAMA_HOST** URL join for `/api/tags`. |
| 4 Destructive or unsafe operations | **clear** | `clean-up.sh` is manual; no `curl \| bash` in tree. |
| 5 Obfuscation / encoding | **clear** | No suspicious encoding sweep in scripts reviewed. |
| 6 Dependencies / typosquatting | **issue** | **Unpinned** langchain/torch stack; names look legitimate. **New:** VCS may not include guard code—see below. |
| 7 Claims vs reality | **issue** | **Critical:** README/Dockerfile describe **`policies.yaml`** and **`llm_prompt_guard`** as shipped; **git may not track them** per current `.gitignore`. |
| 8 Behavioral summary | **issue** | HF downloads, Ollama HTTP, disk writes for indexes and feedback. |
| 9 Secrets & PII | **issue** | No hardcoded live keys in grep pass; HF via K8s Secret when enabled; day-based passphrase is not real auth. |
| 10 Persistence & trust | **issue** | Ignoring `security-audits/` reduces **audit trail in git**; ignoring guard dirs weakens **provenance** of security artifacts. |
| 11 Lateral / abuse | **issue** | **SSRF** via `OLLAMA_HOST` if env attacker-controlled (NeuroChat `urlopen`). |
| 12 Integrity & deception | **issue** | Helm image **tags** still use commit SHA in `values.yaml` (good); **git ignore of policy code** breaks **integrity of declared build** vs **actual repo contents**. |
| 13 Canada — jurisdiction / retention | **issue** | **SIN** and related patterns in policies (when present in deployment); retention not defined in-repo. |
| 14 Data residency | **issue** | HF / default CDN paths; K8s region not enforced in values. |
| 15 Cross-border / subprocessors | **issue** | Same as prior: HF, registries, ingress, optional cloud Ollama pulls. |
| 16 Cryptography | **issue** | TLS default off on ingress; in-cluster Ollama HTTP typical. |
| 17 Protected A/B/C | **issue** | Regex blocks ≠ authorization to handle Protected; **missing VCS policies** worsen **segregation** (unknown what ran in prod). |
| 18 Incident / spillage | **issue** | No playbook; vectorData backups need policy. |

---

## Critical finding — `.gitignore` and security artifacts

Current `.gitignore` (lines observed) includes:

```gitignore
security-audits/
llm_prompt_guard/
policies.yaml
```

**Impact:**

- **`llm_prompt_guard/`** — Core prompt/response policy engine may **not** be committed; clones lack code reviewers’ primary security module; **Dockerfile** `COPY llm_prompt_guard ./llm_prompt_guard` fails or copies empty context unless files exist only locally.
- **`policies.yaml`** — Runtime policy **not** versioned; **drift** between environments; contradicts documented “edit `policies.yaml`” workflow for team collaboration.
- **`security-audits/`** — Audit reports excluded from git (may be intentional for sensitivity; confirm **alternate** retention for compliance).

**Recommendation:** Remove these lines from `.gitignore` unless a **documented** exception applies (e.g. subtree replaced by private submodule). Track **`policies.yaml`** with **secrets removed**; use env-specific overrides for sensitive overrides.

---

## Audit notes (steps 1–8)

1. **Surface:** Entrypoints unchanged; trust boundary browser → Streamlit → Ollama/files/HF.
2. **Injection:** No shell string subprocess for user query; dream spawn uses list argv.
3. **Exposure:** User content in logs/files; treat corpora as sensitive.
4. **Destructive:** Operator scripts only.
5. **Obfuscation:** N/A.
6. **Dependencies:** Still floating versions; add lockfile.
7. **Claims vs reality:** **Strengthened concern**—Dockerfile/README claim policies + guard ship with image; **git state may contradict**.
8. **Behavior:** Same runtime profile as prior audit.

## Audit notes (steps 9–12)

9. **Secrets:** Routine patterns only in `llm_integration` (API key param)—ensure env-only in use.
10. **Trust:** Gitignore issue dominates provenance.
11. **Pivoting:** Validate **OLLAMA_HOST** to internal Ollama service only in K8s.
12. **Integrity:** Pin policies in VCS; sign or digest images if policy requires.

## Audit notes (steps 13–18)

13–18. **Canada/sovereignty:** Same structural guidance as 2026-04-21 audit: PIPEDA/provincial alignment for PI in **vectorData*** and feedback; HF cross-border; Protected content **out of scope** without formal approval; document breach path for persisted chat.

---

## Recommendations (prioritized)

1. **Revert or fix `.gitignore`:** Track **`llm_prompt_guard/`** and **`policies.yaml`** in git (or submodule with access controls). Treat current state as **deployment blocker** for teams using git as source of truth.
2. **OLLAMA_HOST** allowlist (host/scheme) before `urlopen` in NeuroChat.
3. **Lock dependencies** (`uv lock` / `pip-tools`).
4. **Ingress TLS + auth** for any non-local exposure.
5. **Re-run audit** after gitignore correction; expect rating to improve to **Caution** if no other regressions.

---

## Artifacts reviewed

- `.gitignore` (**change driver**)
- `requirements.txt`, `Dockerfile`, `docker-compose.yml`
- `neurochat.py` (Ollama fetch), `collecitve-intelligence-6.py`, `port_checker.py`, `rag_core.py`
- `deploy/helm/collective-intelligence/values.yaml` (spot)
- Prior report: `security-audits/2026-04-21-harnessing-collective-intelligence-audit.md` (logical predecessor)

---

*Security Audit Guard template; steps 13–18 are not legal advice. Confirm with legal, privacy, and security owners.*
