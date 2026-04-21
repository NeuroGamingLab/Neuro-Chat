#!/usr/bin/env bash
# Deploy collective-intelligence to Kubernetes via Argo CD (steps 2–5 of deploy/README-K8S-ARGOCD.md).
#
# Step 2 — Align Git / Helm values: ensure image tags in values.yaml are the Git SHA (not "latest").
# Step 3 — Optional Argo CD repo registration (private repos only).
# Step 4 — kubectl apply Argo CD Application.
# Step 5 — Sync (if argocd CLI available) and verify pods / services / ingress.
#
# Prerequisites: kubectl configured for the cluster; Argo CD in namespace "argocd".
# Optional: argocd CLI for "argocd app sync".
#
# Usage (from repo root):
#   ./scripts/k8s-argocd-deploy.sh
#   ./scripts/k8s-argocd-deploy.sh --patch-values              # set all image tags in values.yaml to current git SHA (or IMAGE_TAG)
#   ./scripts/k8s-argocd-deploy.sh --commit-push               # after patch, git commit + push origin (current branch)
#   ./scripts/k8s-argocd-deploy.sh --patch-values --commit-push
#   ./scripts/k8s-argocd-deploy.sh --dry-run                   # verify only; no kubectl apply or git push
#   ./scripts/k8s-argocd-deploy.sh --no-prompt                 # fail if tag: latest (no interactive patch)
#
# If values.yaml has tag: latest or any tag != current git SHA, you may be asked whether to patch (interactive terminal; skipped when CI=1 or --no-prompt).
# If values.yaml changed and is uncommitted, you will be asked whether to commit+push (unless --commit-push or --no-prompt).
#
# Environment:
#   IMAGE_TAG         — if set, require values.yaml tags to match this (default: full output of git rev-parse HEAD)
#   GIT_COMMIT_MESSAGE — optional override for the git commit message when using --commit-push

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VALUES="${ROOT}/deploy/helm/collective-intelligence/values.yaml"
APP_MANIFEST="${ROOT}/deploy/argocd/application.yaml"
ARGO_NS="${ARGO_NS:-argocd}"
APP_NAME="${APP_NAME:-collective-intelligence}"
DEST_NS="${DEST_NS:-collective-intelligence}"

PATCH_VALUES=false
DRY_RUN=false
NO_PROMPT=false
COMMIT_PUSH=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --patch-values) PATCH_VALUES=true ;;
    --dry-run) DRY_RUN=true ;;
    --no-prompt) NO_PROMPT=true ;;
    --commit-push) COMMIT_PUSH=true ;;
    -h | --help)
      sed -n '1,25p' "$0" | tail -n +2
      exit 0
      ;;
    *)
      echo "unknown option: $1" >&2
      exit 1
      ;;
  esac
  shift || true
done

cd "${ROOT}"

if ! command -v git >/dev/null 2>&1 || ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "error: run from a git clone of this repository" >&2
  exit 1
fi

if ! command -v kubectl >/dev/null 2>&1; then
  echo "error: kubectl is required" >&2
  exit 1
fi

GIT_SHA_FULL="$(git rev-parse HEAD)"
IMAGE_TAG="${IMAGE_TAG:-$GIT_SHA_FULL}"

echo "==> Step 2: Helm values — image tags must match Git SHA (not 'latest')"
echo "    Expected tag: ${IMAGE_TAG}"

if [[ ! -f "${VALUES}" ]]; then
  echo "error: missing ${VALUES}" >&2
  exit 1
fi

values_image_tags_all_match() {
  local line t
  while IFS= read -r line; do
    [[ -z "${line}" ]] && continue
    t="${line#*tag: }"
    t="${t//[[:space:]]/}"
    if [[ "${t}" != "${IMAGE_TAG}" ]]; then
      return 1
    fi
  done < <(grep '^    tag:' "${VALUES}" 2>/dev/null || true)
  return 0
}

values_need_tag_sync() {
  grep -q '^    tag: latest' "${VALUES}" 2>/dev/null && return 0
  ! values_image_tags_all_match
}

apply_image_tag_patch() {
  if ! grep -q '^    tag: ' "${VALUES}"; then
    echo "    No '    tag:' image lines in ${VALUES}; nothing to patch."
    return 0
  fi
  if values_image_tags_all_match; then
    echo "    All Helm image tags already match ${IMAGE_TAG}; nothing to patch."
    return 0
  fi
  echo "    Patching ${VALUES}: setting all '    tag:' lines to ${IMAGE_TAG}"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    sed -i '' "s/^    tag: .*$/    tag: ${IMAGE_TAG}/" "${VALUES}"
  else
    sed -i "s/^    tag: .*$/    tag: ${IMAGE_TAG}/" "${VALUES}"
  fi
}

maybe_git_commit_push_values() {
  if ${DRY_RUN}; then
    return 0
  fi
  if git diff --quiet HEAD -- "${VALUES}" 2>/dev/null; then
    echo "    Git: ${VALUES} matches HEAD (nothing to commit)."
    return 0
  fi
  local do_push=false
  if ${COMMIT_PUSH}; then
    do_push=true
  elif [[ -z "${CI:-}" ]] && [[ -t 0 ]] && [[ -t 1 ]] && ! ${NO_PROMPT}; then
    read -r -p "Commit and push values.yaml to origin? [y/N] " _git_ans
    if [[ "${_git_ans}" =~ ^[yY]$ ]]; then
      do_push=true
    fi
  fi
  if ! ${do_push}; then
    echo "    warning: ${VALUES} has uncommitted changes — Argo CD will not see new tags until you commit and push" >&2
    return 0
  fi
  echo "==> Git: commit and push ${VALUES}"
  git add "${VALUES}"
  local msg="${GIT_COMMIT_MESSAGE:-chore(deploy): pin Helm image tags to ${IMAGE_TAG}}"
  if ! git commit -m "${msg}"; then
    echo "error: git commit failed" >&2
    exit 1
  fi
  local branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if ! git push origin "${branch}"; then
    echo "error: git push failed (check remote and credentials)" >&2
    exit 1
  fi
  echo "    Pushed to origin/${branch}"
}

if ${PATCH_VALUES}; then
  apply_image_tag_patch
elif values_need_tag_sync; then
  if [[ -z "${CI:-}" ]] && [[ -t 0 ]] && [[ -t 1 ]] && ! ${NO_PROMPT}; then
    read -r -p "values.yaml image tags are not ${IMAGE_TAG} (e.g. latest or an older SHA). Patch now? [y/N] " _patch_ans
    if [[ "${_patch_ans}" =~ ^[yY]$ ]]; then
      apply_image_tag_patch
    fi
  fi
fi

if grep -q '^    tag: latest' "${VALUES}"; then
  echo "error: ${VALUES} still contains tag: latest for one or more images." >&2
  echo "       Fix by running:" >&2
  echo "         ${0} --patch-values" >&2
  echo "       or answer Y when prompted (interactive terminal), or set image tags to: ${IMAGE_TAG}" >&2
  exit 1
fi

# Every '    tag:' line in values.yaml should be the expected SHA (typically two: ollama + neurochat).
BAD=0
while IFS= read -r line; do
  t="${line#*tag: }"
  t="${t//[[:space:]]/}"
  if [[ "${t}" != "${IMAGE_TAG}" ]]; then
    echo "error: found tag '${t}' but expected '${IMAGE_TAG}' in: ${line}" >&2
    BAD=1
  fi
done < <(grep '    tag:' "${VALUES}" || true)
if [[ "${BAD}" -ne 0 ]]; then
  exit 1
fi
echo "    OK: all image tags in values.yaml match ${IMAGE_TAG}"

BRANCH="$(git rev-parse --abbrev-ref HEAD)"
TARGET_REV="$(grep -E '^[[:space:]]*targetRevision:' "${APP_MANIFEST}" | head -1 | sed -E 's/^[[:space:]]*targetRevision:[[:space:]]*//;s/[[:space:]]*$//')"
if [[ -n "${TARGET_REV}" && "${TARGET_REV}" != "${BRANCH}" ]]; then
  echo "    warning: application.yaml targetRevision (${TARGET_REV}) != current branch (${BRANCH}) — Argo syncs Git, not uncommitted local edits"
fi
echo ""

maybe_git_commit_push_values

echo "==> Step 3: Argo CD repository"
echo "    Public GitHub repos usually need no 'argocd repo add'."
echo "    For a private repo, add credentials in the Argo CD UI or: argocd repo add <url> --username ... --password ..."
echo "    (skipped by this script — do this manually if required.)"
echo ""

if ${DRY_RUN}; then
  echo "==> --dry-run: skipping kubectl apply and verification"
  exit 0
fi

echo "==> Step 4: Apply Argo CD Application"
kubectl apply -n "${ARGO_NS}" -f "${APP_MANIFEST}"
echo ""

echo "==> Step 5: Sync and verify"
if command -v argocd >/dev/null 2>&1; then
  if argocd app sync "${APP_NAME}" --retry-limit 5 2>/dev/null; then
    echo "    argocd app sync ${APP_NAME}: ok"
  else
    echo "    warning: argocd app sync failed or argocd not logged in — rely on automated sync or run: argocd login ..." >&2
  fi
else
  echo "    (argocd CLI not installed — skipping 'argocd app sync'; Application may auto-sync)"
fi

echo ""
echo "    Application status:"
kubectl get application "${APP_NAME}" -n "${ARGO_NS}" -o wide 2>/dev/null || echo "    (could not read Application — check namespace ${ARGO_NS})"

echo ""
echo "    Workloads in ${DEST_NS}:"
kubectl get pods,svc,ingress -n "${DEST_NS}" 2>/dev/null || echo "    (namespace ${DEST_NS} not ready yet — wait for sync)"

echo ""
echo "==> Done."
echo "    NeuroChat port-forward (if no Ingress): kubectl -n ${DEST_NS} get svc  # then port-forward the neurochat Service on 8501"
