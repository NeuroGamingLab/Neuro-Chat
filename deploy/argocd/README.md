# Argo CD — next steps (images already on Docker Hub)

You built and pushed:

- `docker.io/<user>/harness-ollama:<tag>`
- `docker.io/<user>/harness-neurochat:<tag>`  
  (optional: `<user>/harness-cli` for the CLI harness)

## 1. Put the manifests in Git (if not already)

Argo CD syncs **Git**, not your laptop. Commit and push this repo (including `deploy/helm/` and `deploy/argocd/`) to a remote your cluster can reach (HTTPS or SSH).

## 2. Point the Application at your repo

Edit **`deploy/argocd/application.yaml`**:

| Field | Set to |
|--------|--------|
| `spec.source.repoURL` | Your repo URL, e.g. `https://github.com/ai-engineering-lab/Harnessing-Collective-Intelligence.git` |
| `spec.source.targetRevision` | Branch or tag, e.g. `main` |

## 3. Tell Helm which images to use (Docker Hub)

**Option A — Argo CD Helm `parameters`** (no new file; good for secrets-free overrides):

Uncomment and set `parameters` under `spec.source.helm` in `application.yaml`:

```yaml
helm:
  releaseName: neurochat
  valueFiles:
    - values.yaml
  parameters:
    - name: ollama.image.repository
      value: aiengineeringlab/harness-ollama
    - name: ollama.image.tag
      value: latest
    - name: neurochat.image.repository
      value: aiengineeringlab/harness-neurochat
    - name: neurochat.image.tag
      value: latest
```

Replace `aiengineeringlab` / `latest` if yours differ.

**Option B — Git values file**  
Add e.g. `values-prod.yaml` next to `values.yaml` with those `image.repository` / `image.tag` keys, list it in `valueFiles`, and commit.

## 4. Ingress (optional)

Set hostname so you can open NeuroChat in a browser:

```yaml
parameters:
  - name: ingress.enabled
    value: "true"
  - name: ingress.host
    value: neurochat.your-cluster.example.com
  - name: ingress.className
    value: nginx   # or your IngressClass
```

`ingress.host` must be a DNS name that points to your Ingress controller’s IP / LB.

## 5. Apply the Application to the cluster

```bash
kubectl config use-context <your-cluster-context>
kubectl apply -n argocd -f deploy/argocd/application.yaml
```

Requires: Argo CD installed in namespace `argocd`, and `kubectl` credentials to the cluster.

## 6. In the Argo CD UI

Open your Argo CD URL → find **`collective-intelligence`** → **Sync** (or wait for auto-sync).  
Namespace **`collective-intelligence`** is created automatically (`CreateNamespace=true`).

## 7. First boot timing

- **Ollama** pulls **`gemma2:2b`** (per `values.yaml` / entrypoint) into the volume on first start (can take many minutes).  
- **NeuroChat** waits until Ollama responds on `/api/tags` (init container), then starts Streamlit.

## 8. If images are private on Docker Hub

Create a **`docker-registry`** secret in namespace `collective-intelligence` and set Helm value:

`global.imagePullSecrets: [{ name: regcred }]`

(or patch the chart values). Public repos do not need this.

## 9. Smoke test without Ingress

```bash
kubectl -n collective-intelligence port-forward svc/<release>-collective-intelligence-neurochat 8501:8501
```

Release name defaults to `neurochat` (`releaseName` in Application). Service name may look like `neurochat-collective-intelligence-neurochat` — confirm with:

`kubectl -n collective-intelligence get svc`

Then open **http://127.0.0.1:8501**.
