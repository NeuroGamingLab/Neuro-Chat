Intended role in the design
---------------------------
Seed corpus for the merged vector store. Place .txt and .pdf files here as a second independent source of documents; the app merges indexes from vectorDataOne through vectorDataFour. This folder is one of two primary “seed” corpora alongside vectorDataOne.

---
Optional sample corpus below (the app ingests all .txt files in this folder, including this readme).
---

# Reference Architecture — AI/ML Harness (AI-Driven SOC Automation)

| Field | Value |
|-------|--------|
| **Program / product** | AI-Driven SOC Automation (`ai-poc-container`) |
| **Document type** | Reference Architecture (pattern-oriented; complements Concept of Operations) |
| **Owning team** | **AI/ML Transformation Team** |
| **Status** | Draft — for alignment with enterprise architecture, security, and program governance |

---

## 1. Purpose

This document states a **reference architecture** for the **AI/ML harness** pattern used by this program: the **integration, runtime, and operational shell** that hosts **SOC-oriented ML/AI PoCs** and optional **correlation**, separate from **core analytic algorithms** and separate from **tenant-side data-ingestion automation** in Microsoft Azure.

**It is intended for:**

- Architects and security reviewers who need a **single pattern view** (not operations runbooks).  
- Alignment with **Security Assessment & Authorization (SA&A)** evidence when paired with the Concept of Operations and technical appendices.  
- Consistent vocabulary with `docs/Harness_Engineering_Scope.md` (**harness** vs **payload**).

**It is not:** an Authority to Operate (ATO), a full Microsoft landing-zone design, or a replacement for departmental Reference Architectures where those are mandated separately.

---

## 2. Scope

**In scope**

- Logical **layers** and **trust boundaries** (harness, analytics payload, ingestion, landing zone, optional vector store).  
- **Identity pattern**: pipeline identities in Azure vs. narrow consumption on the on-premises host (see §5).  
- **Deployment posture** for the current program decision: **on-premises Mac** host for the application; **Azure** for **data-ingestion** automation (e.g. Logic Apps) per program documentation. Indicative **staging** hardware specification and **one-time** CAPEX: **`docs/dedicated-server.txt`** (**not** an appropriation authority).  
- **Pointers** to authoritative diagrams and requirements in this repository.

**Out of scope**

- Physical network diagrams (VLANs, firewall rule IDs) — remain with network owners.  
- Product-specific Microsoft tenant configuration beyond illustrative permission areas — see admin handoff.

---

## 3. Relationship to other artifacts

| Artifact | Role |
|----------|------|
| `docs/Harness_Engineering_Scope.md` | Terminology: harness-style scope (**documentation / communication**). |
| `docs/ConOps_SOC_ML_Hub_PoC_filled_draft.md` | Concept of Operations (operations, roles, data flow narrative). |
| `docs/ConOps_Logical_Network_Diagram.md` | Logical Mermaid views, including **§5.1** (pipeline identities vs. on-premises Mac). |
| `docs/MS_CLOUD_ADMIN_REQUIREMENTS_[GOVERNMENT_DEPT].md` / `docs/MS_Cloud_Admin_Requirements_[GOVERNMENT_DEPT]_OnPrem.docx` | Azure / Entra actions for ingestion and landing zones. |
| `docs/ML_ARCHITECTURE_OVERVIEW.md` | PoC modules, model inventory, technical stack. |
| `ConOps_AI-Driven-SOC-Automation_DRAFT1.docx` (or successor) | Formal ConOps package for stakeholders. |
| `docs/Business_Requirements_AI_Driven_SOC_Automation.md` | Business Requirements Document (objectives, scope, BR/NFR traceability). |
| `docs/dedicated-server.txt` | Indicative **on-premises staging** hardware spec and CAPEX (staging runtime with **production data ingestion**). |

**Precedence:** For **operational** detail, use the **ConOps** and **admin** documents. This Reference Architecture **abstracts** the same story into a **stable pattern** for reviews.

---

## 4. Architectural principles

1. **Separation of concerns** — **Ingestion automation** (Azure pipelines, identities with broad read access to security telemetry) is **not** conflated with the **on-premises application runtime** identity solely because the app runs; the Mac host **consumes** approved **landing-zone outputs** (or equivalent) unless a deliberate integration says otherwise (`docs/ConOps_Logical_Network_Diagram.md` §5.1).  
2. **Least privilege** — **Pipeline identities** are scoped and **separate** from **response / contain** identities when response automation is in scope (`docs/MS_CLOUD_ADMIN_REQUIREMENTS_[GOVERNMENT_DEPT].md` §3).  
3. **Staging-first** — The harness supports **staging** validation on **production-shaped** data via approved ingestion; offline generators remain for engineering only when documented.  
4. **Harness vs payload** — The **harness** delivers a **containerized hub**, **dispatch** to PoCs, **deployment** mechanics, and optional **Qdrant** / artifacts; **PoCs and correlation** deliver **analytic outcomes** (`docs/Harness_Engineering_Scope.md`).  
5. **Governance** — **Data minimization**, **licensing**, **records**, and **SA&A** apply regardless of harness wording.

---

## 5. Reference logical architecture (layers)

The following is a **logical** stack (not a physical rack diagram).

```
┌─────────────────────────────────────────────────────────────────────────┐
│  Clients: SOC analysts / security researchers (browser to harness UI)    │
└─────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  HARNESS (integration shell)                                              │
│  Containerized Streamlit app · hub dispatch · PORT/DATA_DIR · optional    │
│  Qdrant client · deployment (Docker / Helm references in repo)            │
└─────────────────────────────────────────────────────────────────────────┘
                                      │
          ┌───────────────────────────┼───────────────────────────┐
          ▼                           ▼                           ▼
   ┌──────────────┐           ┌──────────────┐           ┌──────────────────┐
   │  PoC payload │           │  PoC payload │           │  Cross-PoC       │
   │  (sign-in,   │   ...     │  (network,   │         │  correlation     │
   │  phishing,   │           │  insider,    │           │  (where enabled) │
   │  etc.)       │           │  etc.)      │           │                  │
   └──────────────┘           └──────────────┘           └──────────────────┘

┌─────────────────────────────────────────────────────────────────────────┐
│  DATA INGESTION (Azure — not the Streamlit process for core UI flows)   │
│  Sentinel / Log Analytics / Defender / Graph (as approved) →            │
│  Logic Apps / Functions / KQL exports → Landing zone (Blob / API / …)   │
└─────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ (read outputs / triggers per design)
                            On-premises host consumes landing outputs
```

**Figure reference:** The same relationship appears as a Mermaid diagram in `docs/ConOps_Logical_Network_Diagram.md` **§5.1** and in Word ConOps / admin handoff figures.

---

## 6. Deployment posture (program decision — current phase)

| Element | Reference pattern |
|---------|-------------------|
| **Application host** | On-premises **Mac** workstation (asset-managed); container/runtime per `Dockerfile` / `README.md`. |
| **Azure** | **Ingestion and automation** (Logic Apps, Functions, Key Vault, landing zone); **not** hosting the Streamlit workload in this phase (`docs/MS_Cloud_Admin_Requirements_[GOVERNMENT_DEPT]_OnPrem.docx`). |
| **Optional Qdrant** | Separate **approved** endpoint for vector features; data handling per GoC / departmental policy (see ConOps). |

---

## 7. Security and identity (summary)

- **Pipeline identities** (managed identity / app registrations for automation) hold **telemetry read** and **landing-zone write** appropriate to **ingestion** design.  
- **On-premises runtime** should **not** automatically receive **broad Graph / Sentinel** permissions **only** because the UI runs locally; see **§4.1** and **§5** diagram.  
- **Response automation** (contain, disable user, etc.), if used, uses **separate** higher-privilege identities — **never** shared with read-only ingest (`docs/MS_CLOUD_ADMIN_REQUIREMENTS_[GOVERNMENT_DEPT].md` §3).

Detailed control narratives belong in the **SA&A package** and ConOps, not duplicated here.

---

## 8. Ownership and maintenance

| Role | Owner |
|------|--------|
| **Reference Architecture (this document)** | **AI/ML Transformation Team** |
| **Updates** | When hosting model, ingestion pattern, or harness boundaries change materially; coordinate with IT Security / architecture when required. |

---

## 9. References (repository)

- `docs/Harness_Engineering_Scope.md`  
- `docs/ConOps_SOC_ML_Hub_PoC_filled_draft.md`  
- `docs/ConOps_Logical_Network_Diagram.md`  
- `docs/ML_ARCHITECTURE_OVERVIEW.md`  
- `docs/MS_CLOUD_ADMIN_REQUIREMENTS_[GOVERNMENT_DEPT].md`  
- `docs/PIF-AI-Driven-SOC-Automation.pdf` (program intake / timeline, where applicable)

---

## Revision

| Version | Date | Author / owner | Summary |
|---------|------|----------------|---------|
| 0.1 | 2026-04-13 | AI/ML Transformation Team | Initial Reference Architecture (AI/ML Harness): layers, principles, deployment posture, pointers to ConOps and diagrams. |

---

Designed by [AUTHOR_A], AI Engineer.
