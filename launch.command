#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
case "${1:-serve}" in
  install)
    command -v uv >/dev/null || { echo 'Install uv first: https://docs.astral.sh/uv/'; exit 1; }
    if [[ ! -x .venv/bin/python ]]; then uv venv --python 3.12 .venv; fi
    uv pip install --python .venv/bin/python -r requirements.lock
    ;;
  auth-personal) exec .venv/bin/garmin-personal-mcp auth ;;
  auth) exec .venv/bin/python auth_extended.py ;;
  test) exec .venv/bin/python -m unittest discover -v ;;
  check) shift; exec .venv/bin/python verify_connection.py "$@" ;;
  serve)
    unset CONTROL_PLANE_API_KEY OPENAI_API_KEY
    exec .venv/bin/python extended_server.py
    ;;
  *) echo 'Use: launch.command [install|auth-personal|auth|test|check DATE [personal|connect]|serve]'; exit 2 ;;
esac
