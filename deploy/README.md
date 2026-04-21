# Kubernetes / Argo CD deployment

This folder contains a **Helm chart** for **Ollama** + **NeuroChat** (Streamlit), plus an **Argo CD Application** example.

## Prerequisites

- Kubernetes cluster (1.25+ recommended)
- `kubectl` and `helm` (for local testing)
- Container registry to host **two** images you build from this repo
- Enough node RAM/CPU for Ollama + embeddings (see `values.yaml` defaults)

## Build and push images

From the repository root:

```bash
export REGISTRY=your-registry.example.com/your-project

docker build -f docker/Dockerfile.ollama -t "${REGISTRY}/harness-ollama:latest" .
docker build -f Dockerfile -t "${REGISTRY}/harness-neurochat:latest" .

docker push "${REGISTRY}/harness-ollama:latest"
docker push "${REGISTRY}/harness-neurochat:latest"
```

From a local **`docker compose build`**, you can tag and push the default image names to Docker Hub with:

```bash
python3 scripts/push_dockerhub.py --user YOUR_DOCKERHUB_USER --tag latest
# or: DOCKERHUB_USER=... DOCKERHUB_TAG=latest python3 scripts/push_dockerhub.py
```

**Push note:** Large layers (~multi‑GB) may fail on some paths (VPN, proxy, or corporate Ethernet). **Pushing over plain Wi‑Fi** often succeeds when other interfaces drop long uploads to Docker Hub.

Override chart defaults (Helm):

```bash
helm upgrade --install neurochat ./deploy/helm/collective-intelligence \
  --namespace collective-intelligence --create-namespace \
  --set ollama.image.repository="${REGISTRY}/harness-ollama" \
  --set ollama.image.tag=latest \
  --set neurochat.image.repository="${REGISTRY}/harness-neurochat" \
  --set neurochat.image.tag=latest \
  --set ingress.enabled=true \
  --set ingress.host=neurochat.your-domain.com \
  --set ingress.className=nginx
```

## Hugging Face token (optional)

Higher Hub rate limits / private models:

```bash
helm upgrade --install neurochat ./deploy/helm/collective-intelligence \
  ... \
  --set secrets.create=true \
  --set secrets.hfToken="hf_..."
```

## Render manifests locally

```bash
helm template test ./deploy/helm/collective-intelligence \
  --set ingress.host=example.com \
  --set ollama.image.repository=demo/harness-ollama \
  --set neurochat.image.repository=demo/harness-neurochat
```

## Argo CD

**Full walkthrough (cluster access, images, Application, sync):** [`README-K8S-ARGOCD.md`](README-K8S-ARGOCD.md).

Step-by-step (after images are on Docker Hub): **`deploy/argocd/README.md`**.

1. Commit this repo (including `deploy/helm/` and `deploy/argocd/application.yaml`).
2. Edit `deploy/argocd/application.yaml`: set `spec.source.repoURL`, `targetRevision`, and Helm `parameters` for `aiengineeringlab/harness-ollama` and `aiengineeringlab/harness-neurochat` (or your namespace/tags).
3. Apply the Application (often in the `argocd` namespace):

   ```bash
   kubectl apply -n argocd -f deploy/argocd/application.yaml
   ```

4. In the Argo CD UI, confirm sync to namespace `collective-intelligence` (created by `CreateNamespace=true`).

## Storage

- **Ollama** uses a **PVC** (default 50Gi) for `/root/.ollama`. Set `ollama.persistence.storageClass` to your cluster’s StorageClass if the default empty string does not bind.

## Ingress

- Set `ingress.host` to your DNS name; leave empty to skip Ingress and use `kubectl port-forward` (see Helm NOTES after install).

## Model name

- Default pulled model is **`gemma2:2b`** (see `docker/ollama-entrypoint.sh`). Keep `ollama.model.name` in `values.yaml` aligned with that script and readiness checks.
