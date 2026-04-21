# Kubernetes deployment with Argo CD

This guide walks through deploying **Ollama** + **NeuroChat** from this repository to a Kubernetes cluster using **Argo CD** and the Helm chart under `deploy/helm/collective-intelligence/`.

For generic Helm install (without Argo CD), image build commands, and storage/ingress notes, see [`deploy/README.md`](README.md). For a shorter Argo-focused checklist, see [`deploy/argocd/README.md`](argocd/README.md).

---

## Prerequisites

- **Kubernetes** access: `kubectl` and (for local Helm tests) `helm`.
- **Argo CD** installed in the cluster (commonly namespace `argocd`) and, if you use it, the **`argocd` CLI**.
- **Cluster API access from your laptop**  
  If the API is not on the public internet, use your team’s tunnel workflow. For example, the **`connect-k8s.sh`** script in [**edge-ai-dev-architecture**](https://github.com/ai-engineering-lab/edge-ai-dev-architecture) (or equivalent) typically:
  - copies/refreshes kubeconfig to something like `~/.kube/config-aws-k8s`,
  - rewrites the API `server` to `https://127.0.0.1:6443`,
  - starts **`ssh -L 6443:localhost:6443 -N ubuntu@<master>`** (leave that terminal open),
  - expects **`export KUBECONFIG=~/.kube/config-aws-k8s`** in each shell where you run `kubectl` / `argocd`.
- **Docker** (or **buildx**) and a registry (e.g. **Docker Hub**) to host **two** images built from this repo.
- **Node capacity** roughly matching `deploy/helm/collective-intelligence/values.yaml` (Ollama is memory-heavy).

---

## 1. Build and push container images

Argo CD deploys **Helm**; it does not build images. Build and push **Ollama** and **NeuroChat** images and point the chart at their repository/tag.

Default image names in `values.yaml` are:

- `aiengineeringlab/harness-ollama`
- `aiengineeringlab/harness-neurochat`

From the **repository root** (adjust tags for production, e.g. Git SHA or date):

```bash
docker buildx build --platform linux/amd64 -f docker/Dockerfile.ollama \
  -t aiengineeringlab/harness-ollama:<tag> --push .
docker buildx build --platform linux/amd64 \
  -t aiengineeringlab/harness-neurochat:<tag> --push .
```

EKS and many cloud nodes expect **`linux/amd64`**; building for your laptop’s architecture alone can cause **ImagePullBackOff** with a platform mismatch.

Committing image tags is optional if you use Argo CD Helm **parameters** (see below).

---

## 2. Align Git, branch, and Helm values

**Helper script:** from the repo root, `./scripts/k8s-argocd-deploy.sh` checks that **`deploy/helm/collective-intelligence/values.yaml`** image tags are **not** `latest` and match the **Git SHA** (same as `git rev-parse HEAD` unless you set `IMAGE_TAG`). Use **`--patch-values`** to replace `tag: latest` with the current commit SHA. Use **`--commit-push`** to **git add / commit / push** `values.yaml` to **origin** (current branch), or answer **`y`** when prompted after a patch. Use **`--dry-run`** to verify only (no kubectl, no git push). Continue with **steps 3–5** inside that script (apply Application, sync/verify).

Argo CD syncs **Git**, not your laptop.

1. **Push** this repo (including `deploy/helm/` and `deploy/argocd/`) to a remote the cluster can reach.
2. Edit **`deploy/argocd/application.yaml`**:
   - **`spec.source.repoURL`** — HTTPS or SSH URL of this repo.
   - **`spec.source.targetRevision`** — branch or tag to deploy (e.g. `feature/ai-driven-soc-automation` or `main`).
3. Ensure **`deploy/helm/collective-intelligence/values.yaml`** (or overrides) set the correct **`ollama.image`** / **`neurochat.image`** `repository` and `tag`, **or** uncomment **`spec.source.helm.parameters`** in `application.yaml` to override images without a new commit.

Default model pulled by the Ollama image entrypoint should match **`ollama.model.name`** in `values.yaml` (currently **`gemma2:2b`**).

---

## 3. Register the Git repo in Argo CD (if needed)

- **Public repo:** Often you can reference the repo URL directly in the `Application` without a separate step.
- **Private repo:** Add credentials in Argo CD (UI: **Settings → Repositories**, or `argocd repo add …` with token/SSH key).

---

## 4. Apply the Argo CD Application

With **`KUBECONFIG`** pointing at the right cluster and the API tunnel/VPN **up** (if required):

```bash
kubectl apply -n argocd -f deploy/argocd/application.yaml
```

The Application **`metadata.name`** is **`collective-intelligence`**; it deploys into namespace **`collective-intelligence`** (`CreateNamespace=true` in the spec).

---

## 5. Sync and verify

**CLI**

```bash
argocd app sync collective-intelligence
# or rely on automated sync in application.yaml
kubectl get pods -n collective-intelligence
kubectl get svc,ingress -n collective-intelligence
```

**UI** — Open Argo CD → Applications → **collective-intelligence** → confirm status **Synced** / **Healthy**.

**Ingress** — Set **`ingress.host`** (and TLS if needed) via `values.yaml` or Helm parameters so DNS points at your Ingress controller.

**Without Ingress**

```bash
kubectl -n collective-intelligence get svc
kubectl -n collective-intelligence port-forward svc/<neurochat-service-name> 8501:8501
```

Then open **http://127.0.0.1:8501** (NeuroChat). Service name depends on Helm `releaseName` (default **`neurochat`**) and chart templates.

---

## 6. First boot timing

- **Ollama** may spend **many minutes** on first start pulling **`gemma2:2b`** (or your configured model), depending on image, network, and whether persistence is enabled.
- **NeuroChat** usually waits for Ollama to be ready before serving Streamlit.

---

## 7. Optional: Hugging Face token

For higher Hub rate limits or private models, enable chart secrets per [`deploy/README.md`](README.md) (`secrets.create`, `secrets.hfToken`).

---

## 8. Private registry images

If images are private, create an image pull secret in **`collective-intelligence`** and set **`global.imagePullSecrets`** in values (see [`deploy/argocd/README.md`](argocd/README.md)).

---

## Files in this repo

| Path | Role |
|------|------|
| `deploy/helm/collective-intelligence/` | Helm chart (Ollama + NeuroChat, ingress, resources) |
| `deploy/helm/collective-intelligence/values.yaml` | Default values; edit or override via Argo parameters |
| `deploy/argocd/application.yaml` | Example **Argo CD Application** (repo, branch, path, sync policy) |
| `deploy/README.md` | Broader deploy notes (Helm CLI, storage, ingress) |
| `deploy/argocd/README.md` | Short Argo + image parameter examples |

Yes — **deploying this project to Kubernetes with Argo CD is supported** by the chart and `application.yaml` in this repository; you still need cluster access, pushed images, and a correctly configured `Application` resource as above.
