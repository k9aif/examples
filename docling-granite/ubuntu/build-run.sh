#!/usr/bin/env bash
# Docling + IBM Granite example: build and run helper, single container (same structure as the OpenAI example's).
#
# Requires docling-granite/.env on this host (copy env-example). In the container:
#   DOCLING_URL / GRANITE_VISION_URL  the Mac mini's LAN address (containers can't resolve .local names)
#   GUARDIAN_URL                      http://host.containers.internal:11434 (Ollama on this host)
#
# The container listens on 127.0.0.1:${HOST_PORT} only. Cloudflare Tunnel publishes it:
#   examples.k9x.ai, path ^/docling-granite(/.*)?$ -> localhost:8123 (above the examples.k9x.ai catch-all)
#
# Commands:
#   build   build the image
#   start   start the container (port 8123, override with HOST_PORT)
#   stop    stop the container
#   logs    tail logs
#   all     build + start

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"                 # .../k9-aif-examples/docling-granite

IMAGE="k9x-docling-granite:latest"
CONTAINER="k9x-docling-granite"
HOST_PORT="${HOST_PORT:-8123}"

cmd="${1:-help}"
case "$cmd" in

  build)
    VERSION="examples $(git -C "$APP_DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
    echo "Building $IMAGE ($VERSION) ..."
    sudo podman build -t "$IMAGE" --build-arg "APP_VERSION=$VERSION" -f "$APP_DIR/ubuntu/Containerfile" "$APP_DIR"
    echo "Build complete: $IMAGE"
    ;;

  start)
    [[ -f "$APP_DIR/.env" ]] || { echo "Missing $APP_DIR/.env -- copy env-example there and set the endpoints first."; exit 1; }
    echo "Starting $CONTAINER on 127.0.0.1:$HOST_PORT ..."
    sudo podman rm -f "$CONTAINER" 2>/dev/null || true
    sudo podman run -d \
      --name "$CONTAINER" \
      --restart=always \
      -p "127.0.0.1:${HOST_PORT}:8123" \
      --env-file "$APP_DIR/.env" \
      -e K9_ENV=production \
      -e SIGNALS_ENV=prod \
      -e BASE_PATH="${BASE_PATH:-/docling-granite}" \
      "$IMAGE"
    for _ in $(seq 1 40); do
      curl -sf "http://127.0.0.1:${HOST_PORT}/health" >/dev/null 2>&1 && break
      sleep 2
    done
    echo "health: $(curl -s "http://127.0.0.1:${HOST_PORT}/health" || echo 'not answering; ./ubuntu/build-run.sh logs')"
    echo "  Local:  http://127.0.0.1:${HOST_PORT}${BASE_PATH:-/docling-granite}/"
    echo "  Public: https://examples.k9x.ai${BASE_PATH:-/docling-granite}/ (tunnel path route -> localhost:${HOST_PORT})"
    ;;

  stop)
    sudo podman stop "$CONTAINER" 2>/dev/null || true
    echo "Stopped."
    ;;

  logs)
    sudo podman logs -f "$CONTAINER"
    ;;

  all)
    "$0" build
    "$0" start
    ;;

  help|*)
    echo "Usage: $0 <command>"
    echo ""
    echo "  build   build the Podman image ($IMAGE)"
    echo "  start   start the container on 127.0.0.1:${HOST_PORT} (override with HOST_PORT=...)"
    echo "  stop    stop the container"
    echo "  logs    tail logs"
    echo "  all     build + start"
    ;;
esac
