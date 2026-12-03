#!/usr/bin/env bash
# Foreground launcher for the polymarket-mcp server.
#
#   scripts/serve.sh            HTTP mode (Streamable HTTP on 127.0.0.1:8787)
#   scripts/serve.sh --stdio    stdio mode (for MCP clients that spawn a process)
#
# Environment overrides:
#   POLYMARKET_HTTP_HOST   bind host   (default 127.0.0.1)
#   POLYMARKET_HTTP_PORT   bind port   (default 8787)
set -euo pipefail

cd "$(dirname "$0")/.."

HOST="${POLYMARKET_HTTP_HOST:-127.0.0.1}"
PORT="${POLYMARKET_HTTP_PORT:-8787}"
VENV_BIN="$PWD/.venv/bin/polymarket-mcp"

# No venv yet (fresh clone): bootstrap it with uv.
if [[ ! -x "$VENV_BIN" ]]; then
  export PATH="$HOME/.local/bin:$PATH"
  command -v uv >/dev/null 2>&1 || {
    echo "error: uv not found — install it: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
  }
  uv sync --quiet
fi

if [[ "${1:-}" == "--stdio" ]]; then
  exec "$VENV_BIN"
fi

if command -v lsof >/dev/null 2>&1 && lsof -ti tcp:"$PORT" >/dev/null 2>&1; then
  echo "warning: port $PORT is already in use." >&2
  echo "         If the launchd service is running, stop it with scripts/uninstall_launchd.sh," >&2
  echo "         or pick another port: POLYMARKET_HTTP_PORT=8788 scripts/serve.sh" >&2
fi

echo "starting polymarket-mcp (HTTP) on http://${HOST}:${PORT}/mcp  (Ctrl-C to stop)"
exec "$VENV_BIN" --http --host "$HOST" --port "$PORT"
