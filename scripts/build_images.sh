#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

HUB_IMAGE="cisei/jupyterhub:reconstructed"
BASE_IMAGE="cisei/singleuser:base"
BUILDER_IMAGE="cisei/jupyterlab-extension-builder:reconstructed"
WORKSPACE_IMAGE="cisei/singleuser:workspace-reconstructed"

LOG_DIR="$(mktemp -d /tmp/cisei-jupyterhub-build.XXXXXX)"

run_step() {
    local name="$1"
    shift

    echo "===== $name ====="

    if "$@" > "$LOG_DIR/$name.log" 2>&1; then
        echo "$name: OK"
    else
        tail -n 60 "$LOG_DIR/$name.log"
        echo "ERRO: $name"
        echo "Logs: $LOG_DIR"
        exit 1
    fi
}

run_step hub \
    docker build \
    -t "$HUB_IMAGE" \
    -f "$ROOT/Dockerfile.hub" \
    "$ROOT"

run_step singleuser-base \
    docker build \
    -t "$BASE_IMAGE" \
    -f "$ROOT/images/singleuser/Dockerfile.singleuser" \
    "$ROOT/images/singleuser"

run_step extension-builder \
    docker build \
    -t "$BUILDER_IMAGE" \
    -f "$ROOT/jupyterlab-extension/Dockerfile.builder" \
    "$ROOT/jupyterlab-extension"

run_step extension-build \
    docker run --rm \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp \
    -v "$ROOT/jupyterlab-extension:/extension" \
    -w /extension \
    --entrypoint /bin/bash \
    "$BUILDER_IMAGE" \
    -c 'npm ci && npm run build:lib && jupyter labextension build .'

run_step singleuser-workspace \
    docker build \
    -t "$WORKSPACE_IMAGE" \
    -f "$ROOT/jupyterlab-extension/Dockerfile.singleuser" \
    "$ROOT/jupyterlab-extension"

echo
echo "===== IMAGENS CONSTRUIDAS ====="

for IMAGE in \
    "$HUB_IMAGE" \
    "$BASE_IMAGE" \
    "$BUILDER_IMAGE" \
    "$WORKSPACE_IMAGE"
do
    docker image inspect \
        --format '{{index .RepoTags 0}} {{.Id}}' \
        "$IMAGE"
done

echo
echo "Logs: $LOG_DIR"
echo "CONSTRUCAO CONCLUIDA: OK"
