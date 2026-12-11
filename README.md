# Garmin MCP

Connect your own Garmin Connect account to ChatGPT, Claude, Codex, Cursor or another MCP client. Read sleep, HRV, Body Battery, health trends and training metrics without giving the model your Garmin password.

**Development preview:** installation and API availability must be verified on your own device/account. The server uses the official Garmin Personal API for baseline tools and an unofficial Garmin Connect client for extended reads. It is not affiliated with Garmin or OpenAI.

## Возможности / Features

- Sleep stages, sleep score, HRV, heart rate, stress, SpO₂, respiration, Body Battery and activity history.
- Health Status (personal baselines and skin temperature deviation when available).
- Training readiness/status, load, VO₂ max, endurance, ECG and Health Snapshot records when supported.
- Discover additional read methods using `garmin_extended_catalog`, then request them using `garmin_extended_read`.
- Preserve raw sample arrays in extended responses. No account editing, uploading or deleting is exposed; the original FIT download tool writes only local files.

## Quick start / Установка с нуля

### 1. Install prerequisites

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/). Python 3.12 is provisioned by uv. The supplied Bash launcher targets macOS and can be tried on Linux; Windows users can use WSL. Linux/Windows have not been tested.

```bash
git clone https://github.com/mcoder33/garmin-mcp.git
cd garmin-mcp
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### 2. Authorize your own Garmin account

For the official API, create a Personal API key in [Garmin Connect settings](https://connect.garmin.com/app/settings/personalApiToken). Availability may depend on the account. Run:

```bash
.venv/bin/garmin-personal-mcp auth
.venv/bin/garmin-personal-mcp auth --check
```

Enter the key only at the local hidden prompt. The upstream client stores it under `~/.config/garmin/`.

For additional metrics such as Health Status, log in separately through the unofficial Garmin Connect client:

```bash
bash launch.command auth
bash launch.command check
```

Enter your Garmin email, password and MFA code locally when requested. Session tokens are saved under `~/.config/garmin-mcp-extended/session`. The password is not written by the launcher. The checks show availability, not your private measurements. A failed or empty probe is not proof that the device lacks that feature.

### 3. Connect a local MCP client

This is a stdio server. For Claude Desktop, Cursor or another client supporting the standard MCP configuration, add the following entry, replacing both example paths with absolute paths on your machine:

```json
{
  "mcpServers": {
    "garmin": {
      "command": "/absolute/path/garmin-mcp/.venv/bin/python",
      "args": ["/absolute/path/garmin-mcp/extended_server.py"]
    }
  }
}
```

For Codex CLI, from the cloned directory:

```bash
codex mcp add garmin -- "$PWD/.venv/bin/python" "$PWD/extended_server.py"
```

For Claude Code:

```bash
claude mcp add garmin -- "$PWD/.venv/bin/python" "$PWD/extended_server.py"
```

Restart/reload your client and verify that the tools are discovered.

### 4. Connect ChatGPT using Secure MCP Tunnel

For remote access without making your personal server publicly reachable:

1. Follow [OpenAI Secure MCP Tunnel setup](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) to create a tunnel, get a runtime API key and install the official tunnel-client. Your account/workspace must allow this.
2. Complete both Garmin authorization steps above.
3. Start the launcher:

```bash
bash launch.command
```

4. Enter your own tunnel ID and runtime key at the prompts. The launcher performs Garmin checks and starts the local stdio server through the tunnel. Stop any older client for the same tunnel before starting it.
5. In ChatGPT on the web, open Plugins, add a custom MCP server, choose Tunnel, select or enter your tunnel ID, configure access, and create the plugin. See [OpenAI connection instructions](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
6. Keep your machine and tunnel running when using the plugin. Refresh tool discovery after updating the project.

The GitHub repository is public; your personal MCP instance must remain private. Do not distribute a tunnel ID or runtime key.

## Example requests / Примеры

- Compare my sleep, resting heart rate and HRV over the past seven nights.
- Call garmin_get_health_status for today and explain my skin-temperature deviation.
- Call garmin_extended_catalog with search=training, then check which metrics actually have data.
- Compare my Body Battery samples with movement and heart rate throughout the day.

Missing values are not zero. Some features need compatible devices, baseline calibration or recent training. These consumer wellness metrics are not medical diagnoses.

## Security

- Never commit Garmin passwords, API keys, session tokens, tunnel profiles, FIT exports or real health records. Do not paste them into a chat.
- The extended library uses an authenticated session that has broader capabilities than this server exposes. Only explicitly allowlisted read methods are dispatched; this is not a security sandbox.
- Tool results contain private health data and are sent to the MCP client/model you choose. Only connect trusted clients; do not share your personal plugin with other people.
- Review source and dependencies before running them. The unofficial client may break when Garmin changes its services.
- If credentials or tokens leak, revoke them in the relevant provider and reauthorize.

## Development

```bash
.venv/bin/python -m unittest -v test_extended.py
bash -n launch.command
bash launch.command check
```

Unit tests use synthetic data. Live tests need your own Garmin login. At publication, runtime tests and live verification of the new methods are pending. Set `GARMIN_REPORT_TIMEZONE` for the preflight date if needed, and `GARMIN_EXTENDED_TOKENSTORE` to override the extended session directory.

## Upstream

- [garmin-personal-mcp](https://github.com/Mason-Levyy/garmin-personal-mcp) — official Personal API integration (MIT).
- [python-garminconnect](https://github.com/cyberjunky/python-garminconnect) — unofficial extended integration.

This project is an independent extension using those packages as dependencies.
