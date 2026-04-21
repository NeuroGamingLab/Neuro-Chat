# Agent SKILL + GitHub Actions CI/CD for Argo CD (secure cloud production)

This document ties together **(1) an AI-assistant / IDE SKILL** for repeatable operations and **(2) GitHub Actions** starting from **`develop`**, through **image build and Docker Hub**, to **Kubernetes** with **Argo CD** as the control plane. It describes **two complementary methods** for moving AI workloads (Ollama + NeuroChat from this repo) into **production** with a **security-first** posture.

For step-by-step cluster setup, see [`README-K8S-ARGOCD.md`](README-K8S-ARGOCD.md), [`README.md`](README.md), and [`argocd/README.md`](argocd/README.md).

---

## 1. Repository scripts (source of truth for behavior)

| Script | Role |
|--------|------|
| [`scripts/docker-hub-build-push.sh`](../scripts/docker-hub-build-push.sh) | Builds **two** images (`harness-ollama`, `harness-neurochat`) with **buildx**, tags them with the **full Git commit SHA**, pushes to **Docker Hub** (prefix `REGISTRY_PREFIX`, default `aiengineeringlab`). Ends with a reminder to align Helm/Argo with that tag. |
| [`scripts/k8s-argocd-deploy.sh`](../scripts/k8s-argocd-deploy.sh) | Ensures [`deploy/helm/collective-intelligence/values.yaml`](helm/collective-intelligence/values.yaml) image **tags** match the expected SHA (rejects `latest`), optionally **patches** and **commit+pushes** `values.yaml`, **`kubectl apply`** the Argo CD `Application`, optional **`argocd app sync`**, then basic verification. |

Environment knobs you should document in any SKILL: `REGISTRY_PREFIX`, `PLATFORM` (default `linux/amd64`), `IMAGE_TAG`, `ARGO_NS`, `APP_NAME`, `DEST_NS`, `CI=1` (non-interactive), `GIT_COMMIT_MESSAGE`.

---

## 2. Creating an Agent SKILL from these scripts

A **SKILL** (for Cursor, Codex, or other assistants) is **procedural documentation** the agent loads when the task matches—**not** a replacement for Git or CI. Point the SKILL at this README and the two scripts.

### 2.1 What the SKILL should state

1. **When to activate** — e.g. “User wants to ship Ollama/NeuroChat images and refresh the Argo CD app,” or “bump Helm tags after a merge to `develop`.”
2. **Order of operations** — **images must exist in the registry** before the cluster can pull them; **Git** must contain the **tag** (or Argo **Helm parameters**) Argo CD reads, or sync will still point at old digests.
3. **Branch alignment** — [`deploy/argocd/application.yaml`](argocd/application.yaml) **`spec.source.targetRevision`** must track the branch Argo CD should sync (e.g. `develop` or `main`). The deploy script warns if the current Git branch differs from `targetRevision`.
4. **Interactive vs CI** — `k8s-argocd-deploy.sh` prompts unless `CI=1` or flags like `--no-prompt`, `--patch-values`, `--commit-push` are used; document that for Actions.
5. **Side effects of `docker-hub-build-push.sh`** — it runs **`docker compose down --rmi all`** and removes local `harness-*` images when `docker-compose.yml` exists. That is appropriate for a **clean local rebuild**; for **GitHub-hosted runners** it is usually harmless (ephemeral disk). For **self-hosted** runners that also host other compose stacks, call out the risk or use a workflow that only runs the **buildx push** lines.

### 2.2 Suggested SKILL file layout (example)

Place a `SKILL.md` in your team’s skills directory (Cursor: project `.cursor/skills/...` or user skills). Minimal structure:

- **Name / description** — “Build/push harness images + Argo CD GitOps deploy.”
- **Prerequisites** — Docker + buildx + registry login; for Method 2, `kubectl` and cluster access; optional `argocd` CLI.
- **Safe defaults** — never commit real **Docker Hub passwords**, **kubeconfig**, or **Argo CD tokens** into the repo; use **GitHub Actions secrets** or a **secret manager**.
- **Steps** — link to sections 3 and 4 below (Method 1 vs Method 2).
- **Verification** — `kubectl get application …`, pods in `collective-intelligence`, optional port-forward to NeuroChat on **8501** (see [`README-K8S-ARGOCD.md`](README-K8S-ARGOCD.md)).

For general SKILL authoring patterns, see your IDE’s skill documentation (e.g. Cursor “create skill” guidance).

---

## 3. Method 1 — GitOps-first (recommended for secure production)

**Idea:** GitHub Actions (or another CI system) **builds and pushes** images. **Only Git** is updated with the new image **tags** (direct push to `develop` or a **PR** into `develop`/`main`). **Argo CD** syncs from Git; the cluster **pulls** images from Docker Hub. **No** `kubectl apply` from GitHub-hosted runners is *required* if Argo is already watching the repo.

### 3.1 Why this is “secure by default”

- **Short-lived credentials** in CI: registry login for push only.
- **No cluster admin API** exposed to the public internet from GitHub’s IP range (unless you deliberately add it).
- **Full audit trail**: image SHA in Git matches what Argo applied; rollbacks are Git reverts.
- **Argo CD** enforces desired state; drift is visible.

### 3.2 Typical flow from `develop`

1. Merge or push to **`develop`** (or open PR from feature branch).
2. **Workflow** runs: checkout → login to Docker Hub → buildx build/push both images tagged with **`${{ github.sha }}`** (same semantics as `docker-hub-build-push.sh`).
3. Second job or step: **patch** `deploy/helm/collective-intelligence/values.yaml` `ollama.image.tag` and `neurochat.image.tag` to that SHA (e.g. with `sed` or `yq`), then **commit + push** to `develop` (requires `contents: write` or a PAT/GitHub App), **or** open a PR for human review (stronger governance).
4. Argo CD **detects** the new commit on `targetRevision` and **syncs**; pods pull new images if tags changed.

### 3.3 GitHub Actions outline (conceptual)

```yaml
# .github/workflows/develop-cd.yml  (example — create in repo when ready)
on:
  push:
    branches: [develop]
  workflow_dispatch:

permissions:
  contents: read   # or write if the workflow commits tag bumps

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: docker/setup-buildx-action@v3
      - uses: docker/login-action@v3
        with:
          username: ${{ secrets.DOCKERHUB_USERNAME }}
          password: ${{ secrets.DOCKERHUB_TOKEN }}
      # Repeat buildx for docker/Dockerfile.ollama and ./Dockerfile; tag :${{ github.sha }}; --push
```

A separate job **`bump-helm-tags`** may `git commit` only if you grant **`permissions: contents: write`** and configure `git config user.name` / `user.email` for the bot.

**Secrets to configure in the GitHub repo:** `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` (fine-grained PAT recommended). Do **not** store kubeconfig in Actions for Method 1 unless you have a separate, reviewed reason.

---

## 4. Method 2 — Push-based deploy (runner or operator with cluster access)

**Idea:** After images exist in Docker Hub, a **trusted environment** runs **`./scripts/k8s-argocd-deploy.sh`** with **`kubectl`** (and optionally **`argocd`**) to align `values.yaml`, apply the Application, and sync.

### 4.1 When this is used

- **Self-hosted GitHub Actions runner** inside the VPC that has `KUBECONFIG` (or OIDC to the cloud provider) with **least privilege** (namespace-scoped RBAC where possible).
- **Release engineer laptop** after `docker-hub-build-push.sh`, with VPN/tunnel to the API server (see tunnel notes in [`README-K8S-ARGOCD.md`](README-K8S-ARGOCD.md)).

### 4.2 Example invocations (from repo root)

```bash
# After images for this commit are already on Docker Hub:
./scripts/k8s-argocd-deploy.sh --patch-values --commit-push

# CI (non-interactive):
export CI=1
./scripts/k8s-argocd-deploy.sh --patch-values --commit-push --no-prompt
```

Use **`--dry-run`** first to validate tags and manifests without applying.

### 4.3 Security considerations for Method 2

- Treat **kubeconfig** and **Argo CD tokens** like production secrets; rotate on schedule.
- Prefer **OIDC** from cloud CI to the cluster over long-lived static kubeconfigs where your platform supports it.
- Restrict who can run workflows that hold **cluster credentials**.

---

## 5. Comparing the two methods

| Aspect | Method 1 — GitOps-first | Method 2 — Push from runner / laptop |
|--------|-------------------------|--------------------------------------|
| **Cluster API from GitHub** | Usually **not** required | Often **yes** (self-hosted runner or equivalent) |
| **Source of truth** | **Git** commit + registry digest | Git + explicit **kubectl/argocd** |
| **Blast radius if CI is compromised** | Registry push + possibly Git write | Same **plus** cluster apply/sync |
| **Best for** | Production, multi-env promotion | Bootstrap, hotfix, or locked-down networks |

Many teams use **Method 1 for steady-state production** and keep **Method 2** for **initial bootstrap** or **break-glass** operations, documenting both in the same SKILL.

---

## 6. `develop` as the integration branch

Convention used in this README:

- **`develop`** — integration branch; Actions on `push` to `develop` build and push images and (optionally) bump Helm tags.
- **Argo CD `targetRevision`** — set to `develop` while iterating, or to **`main`/tags** for stricter promotion; keep [`application.yaml`](argocd/application.yaml) aligned with policy.

Image tags should remain **immutable SHAs** (as the shell scripts do), not floating **`latest`**, so Argo CD and rollbacks remain deterministic.

---

## 7. Optional: Hugging Face token in cluster

The Helm chart can mount **`HF_TOKEN`** for Hub rate limits or private models (see [`README.md`](README.md) / values). Supply via **Kubernetes Secret** or sealed secrets / external secrets operator—**never** commit real tokens.

---

## 8. Related files

- [`scripts/docker-hub-build-push.sh`](../scripts/docker-hub-build-push.sh)
- [`scripts/k8s-argocd-deploy.sh`](../scripts/k8s-argocd-deploy.sh)
- [`deploy/README-K8S-ARGOCD.md`](README-K8S-ARGOCD.md)
- [`deploy/helm/collective-intelligence/values.yaml`](helm/collective-intelligence/values.yaml)
- [`deploy/argocd/application.yaml`](argocd/application.yaml)

---

## Summary

- **SKILL** = documented playbook linking **build/push** and **Argo CD** steps, with safety and branch/tag rules.
- **Method 1** = **CI → Docker Hub → Git-only tag bump → Argo CD sync** (strong default for **secure cloud production**).
- **Method 2** = **CI or human runs `k8s-argocd-deploy.sh`** where **`kubectl` / `argocd`** are available (bootstrap or controlled runners).

Implement **`.github/workflows/…`** when you are ready to automate; this file is the **design reference** for that implementation and for any **SKILL.md** you add alongside it.
