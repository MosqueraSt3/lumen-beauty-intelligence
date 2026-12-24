#!/usr/bin/env bash
# Keep the SSH tunnel to the booking app's database open on this Mac, so the nightly Airflow run can read it.
#
#   make tunnel-autostart       install a LaunchAgent that runs `make tunnel` at login and every 30 minutes
#   make tunnel-autostart-off   remove it (the open tunnel stays until `make tunnel-close`)
#
# The tunnel script does nothing when the tunnel is already open, and reopens it when it dropped (sleep, network).
# The tunnel listens on 127.0.0.1 only; Airflow reaches it through host.docker.internal.
# macOS does not let a LaunchAgent read ~/Documents, so the agent runs a copy of scripts/tunnel.sh kept in
# ~/Library/Application Support/Lumen, with the server and port from .env written into its plist (no secrets).
# Run this again after changing scripts/tunnel.sh or those values.
set -euo pipefail

label="com.lumen.tunnel"
plist="$HOME/Library/LaunchAgents/${label}.plist"
project="$(cd "$(dirname "$0")/.." && pwd)"
log="$HOME/Library/Logs/lumen-tunnel.log"
support="$HOME/Library/Application Support/Lumen"

if [ "${1:-install}" = remove ]; then
  launchctl bootout "gui/$(id -u)/${label}" 2>/dev/null || true
  rm -f "$plist"
  echo "Tunnel autostart removed"
  exit 0
fi

: "${LUMEN_SERVER_SSH:?set LUMEN_SERVER_SSH=user@host in .env}"
mkdir -p "$(dirname "$plist")" "$(dirname "$log")" "$support"
cp "$project/scripts/tunnel.sh" "$support/tunnel.sh"
chmod 700 "$support/tunnel.sh"
cat > "$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>${label}</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>${support}/tunnel.sh</string></array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>LUMEN_SERVER_SSH</key><string>${LUMEN_SERVER_SSH}</string>
    <key>LUMEN_BOOKINGS_DB_PORT</key><string>${LUMEN_BOOKINGS_DB_PORT:-15432}</string>
    <key>LUMEN_SERVER_DB_CONTAINER</key><string>${LUMEN_SERVER_DB_CONTAINER:-nvstudio-postgres-1}</string>
    <key>PATH</key><string>/usr/bin:/bin</string>
    <key>TMPDIR</key><string>${TMPDIR:-/tmp}</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>1800</integer>
  <key>StandardOutPath</key><string>${log}</string>
  <key>StandardErrorPath</key><string>${log}</string>
</dict>
</plist>
PLIST
launchctl bootout "gui/$(id -u)/${label}" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "Tunnel autostart installed (log: ${log})"
