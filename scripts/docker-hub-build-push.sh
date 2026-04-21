#!/usr/bin/env bash
# Build and push aiengineeringlab/harness-ollama and aiengineeringlab/harness-neurochat
# to Docker Hub, tagged with the current Git commit SHA (not "latest").
#
# Usage (from repo root):
#   ./scripts/docker-hub-build-push.sh
#
# Requires: docker, docker compose, git, docker buildx; network for push.

set -euo pipefail

REGISTRY_PREFIX="${REGISTRY_PREFIX:-aiengineeringlab}"
IMAGE_OLLAMA="${REGISTRY_PREFIX}/harness-ollama"
IMAGE_NEUROCHAT="${REGISTRY_PREFIX}/harness-neurochat"
PLATFORM="${PLATFORM:-linux/amd64}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT}"

if ! command -v git >/dev/null 2>&1; then
  echo "error: git is required" >&2
  exit 1
fi
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "error: not a git repository: ${ROOT}" >&2
  exit 1
fi

# Full 40-char SHA (Docker tag allows it); use for reproducible deploys.
GIT_SHA="$(git rev-parse HEAD)"

echo "==> Git commit for image tags: ${GIT_SHA}"
echo "    Images: ${IMAGE_OLLAMA}:${GIT_SHA}"
echo "        ${IMAGE_NEUROCHAT}:${GIT_SHA}"
echo ""

echo "==> Step 1: Docker Hub login (username/password or token when prompted)"
docker login docker.io || {
  echo "error: docker login failed" >&2
  exit 1
}
echo ""

echo "==> Step 2: Stop project stack and remove compose-built images"
if [ -f "${ROOT}/docker-compose.yml" ]; then
  docker compose -f "${ROOT}/docker-compose.yml" down --rmi all --remove-orphans 2>/dev/null || true
else
  echo "    (no docker-compose.yml at repo root; skipping compose down)"
fi

echo "==> Step 3: Remove local ${REGISTRY_PREFIX}/harness-* images (any tag)"
for name in "${IMAGE_OLLAMA}" "${IMAGE_NEUROCHAT}"; do
  ids="$(docker images -q "${name}" 2>/dev/null || true)"
  if [ -n "${ids}" ]; then
    echo "${ids}" | xargs -n1 docker rmi -f 2>/dev/null || true
    echo "    removed: ${name}"
  else
    echo "    (none locally): ${name}"
  fi
done
echo ""

echo "==> Step 4: Build and push (${PLATFORM})"
docker buildx version >/dev/null 2>&1 || {
  echo "error: docker buildx is required" >&2
  exit 1
}

docker buildx build --platform "${PLATFORM}" \
  -f "${ROOT}/docker/Dockerfile.ollama" \
  -t "${IMAGE_OLLAMA}:${GIT_SHA}" \
  --push \
  "${ROOT}"

docker buildx build --platform "${PLATFORM}" \
  -f "${ROOT}/Dockerfile" \
  -t "${IMAGE_NEUROCHAT}:${GIT_SHA}" \
  --push \
  "${ROOT}"

echo ""
echo "==> Done. Pushed:"
echo "    ${IMAGE_OLLAMA}:${GIT_SHA}"
echo "    ${IMAGE_NEUROCHAT}:${GIT_SHA}"
echo ""
echo "Update Helm/Argo values or parameters to use tag: ${GIT_SHA}"
