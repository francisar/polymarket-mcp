#!/usr/bin/env bash
# Stop the polymarket-mcp launchd service and remove its LaunchAgent definition.
set -euo pipefail

LABEL="com.polymarket.mcp"
PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"

launchctl bootout "gui/$(id -u)/${LABEL}" >/dev/null 2>&1 \
  || launchctl unload -w "$PLIST" >/dev/null 2>&1 \
  || true
rm -f "$PLIST"

echo "stopped and removed ${LABEL} (logs/ kept)"
