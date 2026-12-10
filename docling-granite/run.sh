#!/usr/bin/env bash
# Start the Docling + IBM Granite example locally: http://127.0.0.1:${PORT:-8004}
#
# First run creates ./.venv and installs k9-aif from PyPI (requirements.txt), or from a local framework checkout
# when K9_FRAMEWORK_DIR is set. Settings come from ./.env (copy env-example): where Docling Serve, Granite Vision
# and Granite Guardian run. Nothing is hosted; this runs on your machine.
set -euo pipefail
cd "$(dirname "$0")"
if [ -f .env ]; then set -a; . ./.env; set +a; fi
export K9_ENV="${K9_ENV:-development}"
PORT="${PORT:-8004}"
if [ ! -x .venv/bin/python ]; then
  echo "Creating .venv (first run only)..."
  if command -v uv >/dev/null 2>&1; then uv venv -q --python 3.12 .venv; else python3 -m venv .venv; fi
  PIP=".venv/bin/python -m pip"; command -v uv >/dev/null 2>&1 && PIP="uv pip --python .venv/bin/python"
  $PIP install -q -r requirements.txt
  if [ -n "${K9_FRAMEWORK_DIR:-}" ]; then $PIP install -q -e "$K9_FRAMEWORK_DIR"; fi
fi
mkdir -p runtime
exec .venv/bin/python -m uvicorn webui.app:app --host "${HOST:-127.0.0.1}" --port "$PORT"
