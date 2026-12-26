#!/usr/bin/env bash
# Build the Wasm demo, serve web/ locally, and open it in the default browser.
set -eu

root="$(cd "$(dirname "$0")/.." && pwd)"
port="${1:-8080}"
url="http://127.0.0.1:$port/"

sh "$root/scripts/build-web.sh"

sh "$root/scripts/serve.sh" "$port" >/tmp/blood-ui-web.log 2>&1 &
server_pid=$!
cleanup() {
  kill "$server_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# Wait briefly for the server to accept connections.
i=0
while [ "$i" -lt 50 ]; do
  if command -v curl >/dev/null 2>&1; then
    if curl -fsS -o /dev/null "$url" 2>/dev/null; then break; fi
  else
    sleep 0.1
  fi
  i=$((i + 1))
done

echo "blood-ui web preview: $url"
echo "Press Ctrl-C to stop the server."

if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$url" >/dev/null 2>&1 &
  elif command -v open >/dev/null 2>&1; then
    open "$url" >/dev/null 2>&1 &
  fi
fi

wait "$server_pid"
