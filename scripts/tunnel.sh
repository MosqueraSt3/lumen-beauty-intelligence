#!/usr/bin/env bash
# SSH tunnel to the booking app's database on its server (read-only role, ADR 0004).
#
#   make tunnel         open it in the background on 127.0.0.1:$LUMEN_BOOKINGS_DB_PORT
#   make tunnel-close   close it
#
# The database publishes no port on the server, not even on its loopback: this asks the server for the
# container's address and forwards to it, so nothing is ever opened to the internet.
# Needs LUMEN_SERVER_SSH (user@host) in .env and an SSH key the server accepts.
set -euo pipefail

: "${LUMEN_SERVER_SSH:?set LUMEN_SERVER_SSH=user@host in .env}"
container="${LUMEN_SERVER_DB_CONTAINER:-nvstudio-postgres-1}"
port="${LUMEN_BOOKINGS_DB_PORT:-15432}"
control="${TMPDIR:-/tmp}/lumen-tunnel-${port}.sock"

if [ "${1:-open}" = close ]; then
  ssh -S "$control" -O exit "$LUMEN_SERVER_SSH" 2>/dev/null && echo "Tunnel closed" || echo "No tunnel open"
  exit 0
fi

if ssh -S "$control" -O check "$LUMEN_SERVER_SSH" 2>/dev/null; then
  echo "Tunnel already open on 127.0.0.1:${port}"
  exit 0
fi

address="$(ssh -o BatchMode=yes -o ConnectTimeout=30 "$LUMEN_SERVER_SSH" \
  "docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' $container")"
[ -n "$address" ] || { echo "Could not find the database container ($container) on the server" >&2; exit 1; }

ssh -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -M -S "$control" -f -N \
  -L "127.0.0.1:${port}:${address}:5432" "$LUMEN_SERVER_SSH"
echo "Tunnel open on 127.0.0.1:${port}"
