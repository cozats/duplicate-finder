#!/usr/bin/env bash
# Developer mode only. Mac users can install the standalone app from the DMG.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
PY="$BACKEND/.venv/bin/python"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) PY="$BACKEND/.venv/Scripts/python.exe" ;;
esac

if [[ ! -x "$PY" ]]; then
  "${PYTHON:-python3}" -m venv "$BACKEND/.venv"
fi
"$PY" -m pip install -q -r "$BACKEND/requirements.txt"
if [[ ! -x "$FRONTEND/node_modules/.bin/vite" || "$FRONTEND/package-lock.json" -nt "$FRONTEND/node_modules/.package-lock.json" ]]; then
  (cd "$FRONTEND" && npm ci --no-fund --no-audit)
fi

# Keep the conventional ports when free. Never reuse an existing listener,
# including one bound to all interfaces on macOS.
PORTS=$("$PY" - <<'PY'
import socket
with socket.socket() as api, socket.socket() as web:
    for listener, port in ((api, 8000), (web, 5173)):
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            listener.bind(("127.0.0.1", 0))
    print(api.getsockname()[1], web.getsockname()[1])
PY
)
read -r DF_BACKEND_PORT WEB_PORT <<< "$PORTS"
export DF_BACKEND_PORT
URL="http://127.0.0.1:$WEB_PORT"

cleanup() {
  for pid in "${BACKEND_PID:-}" "${FRONTEND_PID:-}"; do
    if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi
  done
  wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(cd "$BACKEND" && exec "$PY" -m uvicorn main:app --host 127.0.0.1 --port "$DF_BACKEND_PORT" --no-proxy-headers --no-access-log) &
BACKEND_PID=$!
(cd "$FRONTEND" && exec ./node_modules/.bin/vite --host 127.0.0.1 --port "$WEB_PORT" --strictPort) &
FRONTEND_PID=$!

"$PY" - "$DF_BACKEND_PORT" "$WEB_PORT" <<'PY'
import socket
import sys
import time
for port in map(int, sys.argv[1:]):
    for attempt in range(120):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.25):
                break
        except OSError:
            time.sleep(.1)
    else:
        raise SystemExit(f"Server on port {port} did not start.")
PY

kill -0 "$BACKEND_PID"
kill -0 "$FRONTEND_PID"
echo "Duplicate Finder is running at $URL. Press Ctrl+C to stop."
if [[ "${DF_NO_OPEN:-0}" != 1 ]]; then
  case "$(uname -s)" in
    Darwin) open "$URL" ;;
    Linux) xdg-open "$URL" 2>/dev/null || true ;;
    MINGW*|MSYS*|CYGWIN*) start "$URL" ;;
  esac
fi

# Bash 3.2 on macOS lacks wait -n. Stop both servers if either one exits.
while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do sleep 1; done
exit 1
