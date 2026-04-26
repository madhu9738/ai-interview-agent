#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/logs"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_DIR="$ROOT_DIR/backend"
TECHNICAL_CONFIG="$BACKEND_DIR/config/technical_interview.json"
FRONTEND_PORT="${FRONTEND_PORT:-3002}"

mkdir -p "$LOG_DIR"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

require_file() {
  if [[ ! -f "$1" ]]; then
    echo "Missing required file: $1" >&2
    exit 1
  fi
}

require_command python3
require_command npm
require_command uvicorn
require_command livekit-server
require_command lsof

require_file "$ROOT_DIR/.env"
require_file "$TECHNICAL_CONFIG"
require_file "$BACKEND_DIR/prompts/technical_interview.txt"
require_file "$FRONTEND_DIR/package.json"

find_free_port() {
  python3 - "$1" <<'PY'
import socket
import sys

port = int(sys.argv[1])
for candidate in range(port, port + 25):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", candidate))
        except OSError:
            continue
        print(candidate)
        sys.exit(0)

raise SystemExit(1)
PY
}

kill_port_if_busy() {
  local port="$1"
  local pids

  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -z "$pids" ]]; then
    return 0
  fi

  echo "Clearing port $port: $pids"
  for pid in $pids; do
    kill "$pid" 2>/dev/null || true
  done

  sleep 1

  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    echo "Force killing port $port: $pids"
    for pid in $pids; do
      kill -9 "$pid" 2>/dev/null || true
    done
  fi
}

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM

  if [[ -n "${LIVEKIT_PID:-}" ]] && kill -0 "$LIVEKIT_PID" 2>/dev/null; then
    kill "$LIVEKIT_PID" 2>/dev/null || true
  fi
  if [[ -n "${TOKEN_SERVER_PID:-}" ]] && kill -0 "$TOKEN_SERVER_PID" 2>/dev/null; then
    kill "$TOKEN_SERVER_PID" 2>/dev/null || true
  fi
  if [[ -n "${TECHNICAL_AGENT_PID:-}" ]] && kill -0 "$TECHNICAL_AGENT_PID" 2>/dev/null; then
    kill "$TECHNICAL_AGENT_PID" 2>/dev/null || true
  fi
  if [[ -n "${FRONTEND_PID:-}" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi

  wait 2>/dev/null || true
  exit "$exit_code"
}

trap cleanup EXIT INT TERM

kill_port_if_busy 7880
kill_port_if_busy 8000
kill_port_if_busy "$FRONTEND_PORT"

echo "Starting LiveKit server..."
(
  cd "$ROOT_DIR"
  exec livekit-server --dev
) >"$LOG_DIR/livekit.log" 2>&1 &
LIVEKIT_PID=$!

echo "Waiting for LiveKit to initialize..."
sleep 2

echo "Starting token server for technical interview mode..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$TECHNICAL_CONFIG" \
    INTERVIEW_AGENT_AUTOSTART_ENABLED="${INTERVIEW_AGENT_AUTOSTART_ENABLED:-true}" \
    uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000
) >"$LOG_DIR/token_server_technical.log" 2>&1 &
TOKEN_SERVER_PID=$!

echo "Starting technical interview agent..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$TECHNICAL_CONFIG" \
    python3 -m backend.app.technical_interview_agent
) >"$LOG_DIR/technical_interview_agent.log" 2>&1 &
TECHNICAL_AGENT_PID=$!

echo "Starting frontend in technical interview mode..."
FRONTEND_PORT="$(find_free_port "$FRONTEND_PORT")"
(
  cd "$FRONTEND_DIR"
  exec env PORT="$FRONTEND_PORT" \
    BROWSER=none \
    REACT_APP_AGENT_MODE=technical \
    REACT_APP_AGENT_NAME=Alex \
    npm start
) >"$LOG_DIR/frontend_technical.log" 2>&1 &
FRONTEND_PID=$!

sleep 3

if ! kill -0 "$LIVEKIT_PID" 2>/dev/null; then
  echo "LiveKit server failed to start. Check logs/livekit.log" >&2
  exit 1
fi
if ! kill -0 "$TOKEN_SERVER_PID" 2>/dev/null; then
  echo "Token server failed to start. Check logs/token_server_technical.log" >&2
  exit 1
fi
if ! kill -0 "$TECHNICAL_AGENT_PID" 2>/dev/null; then
  echo "Technical interview agent failed to start. Check logs/technical_interview_agent.log" >&2
  exit 1
fi
if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
  echo "Frontend failed to start. Check logs/frontend_technical.log" >&2
  exit 1
fi

echo "Technical interview services started."
echo "LiveKit log: $LOG_DIR/livekit.log"
echo "Token server log: $LOG_DIR/token_server_technical.log"
echo "Technical interview agent log: $LOG_DIR/technical_interview_agent.log"
echo "Frontend log: $LOG_DIR/frontend_technical.log"
echo "Conversation logs: $LOG_DIR/conversations/"
echo "Frontend URL: http://localhost:$FRONTEND_PORT"
echo "Press Ctrl+C to stop all services."

while true; do
  if ! kill -0 "$LIVEKIT_PID" 2>/dev/null; then
    echo "LiveKit server exited. Shutting everything down..."
    exit 1
  fi
  if ! kill -0 "$TOKEN_SERVER_PID" 2>/dev/null; then
    echo "Token server exited. Shutting everything down..."
    exit 1
  fi
  if ! kill -0 "$TECHNICAL_AGENT_PID" 2>/dev/null; then
    echo "Technical interview agent exited. Shutting everything down..."
    exit 1
  fi
  if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
    echo "Frontend exited. Shutting everything down..."
    exit 1
  fi
  sleep 2
done
