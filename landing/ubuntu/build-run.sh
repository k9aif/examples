#!/usr/bin/env bash
# examples.k9x.ai landing page (the list of examples): build and run helper, single container.
# Same structure as k9x_openai_bedrock/openai/ubuntu/build-run.sh (build/start/stop/logs/all).
#
# The container listens on 127.0.0.1:${HOST_PORT} only. Cloudflare Tunnel publishes it as the catch-all route of
# examples.k9x.ai (after the per-example path routes such as ^/openai(/.*)?$ -> localhost:8121).
#
# Commands:
#   build   build the image
#   start   start the container (port 8120, override with HOST_PORT)
#   stop    stop the container
#   logs    tail logs
#   all     build + start

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"                 # .../k9-aif-examples/landing

IMAGE="k9x-examples-landing:latest"
CONTAINER="k9x-examples-landing"
HOST_PORT="${HOST_PORT:-8120}"

cmd="${1:-help}"
case "$cmd" in

  build)
    echo "Building $IMAGE (context: $APP_DIR) ..."
    sudo podman build -t "$IMAGE" -f "$APP_DIR/ubuntu/Containerfile" "$APP_DIR"
    echo "Build complete: $IMAGE"
    ;;

  start)
    echo "Starting $CONTAINER on 127.0.0.1:$HOST_PORT ..."
    sudo podman rm -f "$CONTAINER" 2>/dev/null || true
    sudo podman run -d \
      --name "$CONTAINER" \
      --restart=always \
      -p "127.0.0.1:${HOST_PORT}:8120" \
      "$IMAGE"
    for _ in $(seq 1 20); do
      curl -sf "http://127.0.0.1:${HOST_PORT}/health" >/dev/null 2>&1 && break
      sleep 1
    done
    echo "health: $(curl -s "http://127.0.0.1:${HOST_PORT}/health" || echo 'not answering')"
    echo "  Local:  http://127.0.0.1:${HOST_PORT}"
    echo "  Public: https://examples.k9x.ai/ (tunnel catch-all route -> localhost:${HOST_PORT})"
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
