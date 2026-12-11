#!/usr/bin/env bash
set +x
set -euo pipefail
umask 077
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
cd -- "$(dirname -- "$0")"
project_dir="$PWD"
action="${1:-connect}"
case "$action" in connect|auth|check|serve) ;; *) echo 'Use: launch.command [connect|auth|check|serve]'; exit 2 ;; esac

if [[ "$action" == serve ]]; then
  unset CONTROL_PLANE_API_KEY OPENAI_API_KEY
  export GARMIN_MCP_DOWNLOAD_DIR="$project_dir/downloads"
  exec "$project_dir/.venv/bin/python" "$project_dir/extended_server.py"
fi

command -v uv >/dev/null || { echo 'Install uv first'; exit 1; }
if [[ ! -x .venv/bin/python ]]; then uv venv --python 3.12 .venv; fi
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python auth_extended.py
if [[ "$action" == auth ]]; then exit 0; fi
.venv/bin/python verify_connection.py
if [[ "$action" == check ]]; then exit 0; fi

command -v tunnel-client >/dev/null || { echo 'Install tunnel-client first'; exit 1; }
echo 'Stop any other client for this same tunnel before continuing.'
read -r -p 'Press Enter when ready. ' ignored
read -r -p 'Tunnel ID: ' tunnel_id
[[ "$tunnel_id" =~ ^tunnel_[[:alnum:]_-]+$ ]] || { echo 'Invalid Tunnel ID'; exit 2; }
read -r -s -p 'OpenAI runtime API key (hidden): ' CONTROL_PLANE_API_KEY
printf '\n'
[[ -n "$CONTROL_PLANE_API_KEY" ]] || { echo 'Empty key'; exit 2; }
export CONTROL_PLANE_API_KEY

runtime_dir=$(mktemp -d)
trap 'rm -rf -- "$runtime_dir"' EXIT
export TUNNEL_CLIENT_PROFILE_DIR="$runtime_dir/profiles"
mkdir -p "$TUNNEL_CLIENT_PROFILE_DIR"
export GARMIN_EXTENDED_PROJECT_DIR="$project_dir"
cat > "$runtime_dir/garmin-extended-reader" <<'WRAPPER'
#!/usr/bin/env bash
exec bash "$GARMIN_EXTENDED_PROJECT_DIR/launch.command" serve
WRAPPER
chmod 700 "$runtime_dir/garmin-extended-reader"
export PATH="$runtime_dir:$PATH"
tunnel-client init --sample sample_mcp_stdio_local --profile garmin-extended \
  --tunnel-id "$tunnel_id" --mcp-command 'garmin-extended-reader'
tunnel-client doctor --profile garmin-extended --explain
echo 'Refresh plugin tools after starting. Try garmin_extended_catalog.'
tunnel-client run --profile garmin-extended
