#!/usr/bin/env bash
# Install (or refresh) the macOS launchd LaunchAgent for polymarket-mcp:
# starts at login (RunAtLoad) and auto-restarts after a crash (KeepAlive).
#
#   scripts/install_launchd.sh
#
# Idempotent: safe to run again to update the definition.
# Environment overrides: POLYMARKET_HTTP_HOST, POLYMARKET_HTTP_PORT
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ "$(uname)" != "Darwin" ]]; then
  echo "error: launchd is macOS-only. On Linux, use a systemd user unit instead." >&2
  exit 1
fi

LABEL="com.polymarket.mcp"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
VENV_BIN="$PWD/.venv/bin/polymarket-mcp"
HOST="${POLYMARKET_HTTP_HOST:-127.0.0.1}"
PORT="${POLYMARKET_HTTP_PORT:-8787}"
UID_="$(id -u)"

if [[ ! -x "$VENV_BIN" ]]; then
  echo "error: $VENV_BIN not found — run 'uv sync' first" >&2
  exit 1
fi

mkdir -p "$HOME/Library/LaunchAgents" logs

# Replace any previous installation (idempotent reinstall).
launchctl bootout "gui/${UID_}/${LABEL}" >/dev/null 2>&1 || true

# Wait for the old instance to release the port (uvicorn exits gracefully,
# and a still-bound port makes the fresh instance crash on startup).
for _ in $(seq 1 15); do
  if ! lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>

    <key>ProgramArguments</key>
    <array>
        <string>${VENV_BIN}</string>
        <string>--http</string>
        <string>--host</string>
        <string>${HOST}</string>
        <string>--port</string>
        <string>${PORT}</string>
    </array>

    <!-- start automatically at login -->
    <key>RunAtLoad</key>
    <true/>

    <!-- restart automatically if the process crashes -->
    <key>KeepAlive</key>
    <true/>

    <!-- wait at least 5s between restarts (crash-loop guard) -->
    <key>ThrottleInterval</key>
    <integer>5</integer>

    <key>StandardOutPath</key>
    <string>${PWD}/logs/mcp.stdout.log</string>

    <key>StandardErrorPath</key>
    <string>${PWD}/logs/mcp.stderr.log</string>

    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
</dict>
</plist>
EOF

launchctl bootstrap "gui/${UID_}" "$PLIST" 2>/dev/null || launchctl load -w "$PLIST"

# Wait for the service to come up and answer its health check.
for _ in $(seq 1 30); do
  if curl -sf "http://${HOST}:${PORT}/health" >/dev/null 2>&1; then
    echo "installed and healthy: http://${HOST}:${PORT}/mcp"
    echo "status:"
    launchctl list | grep "${LABEL}" || true
    exit 0
  fi
  sleep 1
done

echo "error: service did not answer /health within 15s — check logs/ and 'launchctl list ${LABEL}'" >&2
exit 1
