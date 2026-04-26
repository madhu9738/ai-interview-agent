#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$ROOT_DIR/logs"
FRONTEND_DIR="$ROOT_DIR/frontend"
AI_INTERVIEW_UI_DIR="$ROOT_DIR/ai-interview-ui"
BACKEND_DIR="$ROOT_DIR/backend"

TECHNICAL_CONFIG="$BACKEND_DIR/config/technical_interview.json"
CODING_CONFIG="$BACKEND_DIR/config/coding_interview.json"
FRONTEND_PORT="${FRONTEND_PORT:-3002}"
# Avoid 3000 (often taken by macOS AirPlay Receiver / other tools); override with AI_INTERVIEW_UI_PORT=...
AI_INTERVIEW_UI_PORT="${AI_INTERVIEW_UI_PORT:-3100}"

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
require_file "$CODING_CONFIG"
require_file "$FRONTEND_DIR/package.json"
require_file "$AI_INTERVIEW_UI_DIR/package.json"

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

  if [[ -n "${LIVEKIT_PID:-}" ]] && kill -0 "$LIVEKIT_PID" 2>/dev/null; then kill "$LIVEKIT_PID" 2>/dev/null || true; fi
  if [[ -n "${TOKEN_SERVER_TECH_PID:-}" ]] && kill -0 "$TOKEN_SERVER_TECH_PID" 2>/dev/null; then kill "$TOKEN_SERVER_TECH_PID" 2>/dev/null || true; fi
  if [[ -n "${TOKEN_SERVER_CODE_PID:-}" ]] && kill -0 "$TOKEN_SERVER_CODE_PID" 2>/dev/null; then kill "$TOKEN_SERVER_CODE_PID" 2>/dev/null || true; fi
  if [[ -n "${TECH_AGENT_PID:-}" ]] && kill -0 "$TECH_AGENT_PID" 2>/dev/null; then kill "$TECH_AGENT_PID" 2>/dev/null || true; fi
  if [[ -n "${CODE_AGENT_PID:-}" ]] && kill -0 "$CODE_AGENT_PID" 2>/dev/null; then kill "$CODE_AGENT_PID" 2>/dev/null || true; fi
  if [[ -n "${FRONTEND_PID:-}" ]] && kill -0 "$FRONTEND_PID" 2>/dev/null; then kill "$FRONTEND_PID" 2>/dev/null || true; fi
  if [[ -n "${AI_INTERVIEW_UI_PID:-}" ]] && kill -0 "$AI_INTERVIEW_UI_PID" 2>/dev/null; then kill "$AI_INTERVIEW_UI_PID" 2>/dev/null || true; fi

  wait 2>/dev/null || true
  exit "$exit_code"
}

trap cleanup EXIT INT TERM

kill_port_if_busy 7880
kill_port_if_busy 8000
kill_port_if_busy 8001
kill_port_if_busy "$FRONTEND_PORT"
kill_port_if_busy "$AI_INTERVIEW_UI_PORT"

echo "[1/7] Starting LiveKit server (Port 7880)..."
(
  cd "$ROOT_DIR"
  exec livekit-server --dev
) >"$LOG_DIR/livekit.log" 2>&1 &
LIVEKIT_PID=$!

echo "Waiting for LiveKit to initialize..."
sleep 2

echo "[2/7] Starting Technical Token Server (Port 8000)..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$TECHNICAL_CONFIG" \
    INTERVIEW_TYPE="technical" \
    INTERVIEW_AGENT_AUTOSTART_ENABLED="${INTERVIEW_AGENT_AUTOSTART_ENABLED:-true}" \
    uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000
) >"$LOG_DIR/token_server_technical.log" 2>&1 &
TOKEN_SERVER_TECH_PID=$!

echo "[3/7] Starting Coding Token Server (Port 8001)..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$CODING_CONFIG" \
    INTERVIEW_TYPE="coding" \
    uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8001
) >"$LOG_DIR/token_server_coding.log" 2>&1 &
TOKEN_SERVER_CODE_PID=$!

echo "[4/7] Starting Technical AI Agent..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$TECHNICAL_CONFIG" \
    INTERVIEW_TYPE="technical" \
    python3 -m backend.app.technical_interview_agent
) >"$LOG_DIR/technical_interview_agent.log" 2>&1 &
TECH_AGENT_PID=$!

echo "[5/7] Starting Coding AI Agent..."
(
  cd "$ROOT_DIR"
  exec env AGENT_CONFIG_PATH="$CODING_CONFIG" \
    INTERVIEW_TYPE="coding" \
    python3 -m backend.app.technical_interview_agent
) >"$LOG_DIR/coding_interview_agent.log" 2>&1 &
CODE_AGENT_PID=$!

echo "[6/7] Starting legacy Frontend UI (frontend/)..."
FRONTEND_PORT="$(find_free_port "$FRONTEND_PORT")"
(
  cd "$FRONTEND_DIR"
  exec env PORT="$FRONTEND_PORT" \
    BROWSER=none \
    REACT_APP_AGENT_MODE=technical \
    REACT_APP_AGENT_NAME=Alex \
    npm start
) >"$LOG_DIR/frontend_unified.log" 2>&1 &
FRONTEND_PID=$!

echo "[7/7] Starting AI Interview UI (ai-interview-ui: link generator + /interview)..."
rm -f "$LOG_DIR/ai_interview_ui.port"
(
  cd "$AI_INTERVIEW_UI_DIR"
  # Pick port immediately before bind to reduce races with other listeners.
  ui_port="$(find_free_port "${AI_INTERVIEW_UI_PORT}")"
  printf "%s" "$ui_port" >"$LOG_DIR/ai_interview_ui.port"
  exec env PORT="$ui_port" \
    BROWSER=none \
    REACT_APP_TOKEN_SERVER_URL="http://localhost:8000" \
    REACT_APP_AGENT_MODE=technical \
    REACT_APP_AGENT_NAME=Alex \
    npx react-scripts start
) >"$LOG_DIR/ai_interview_ui.log" 2>&1 &
AI_INTERVIEW_UI_PID=$!

sleep 3
if [[ -f "$LOG_DIR/ai_interview_ui.port" ]]; then
  AI_INTERVIEW_UI_PORT="$(tr -d ' \r\n' <"$LOG_DIR/ai_interview_ui.port")"
fi

if ! kill -0 "$LIVEKIT_PID" 2>/dev/null; then echo "LiveKit failed." >&2; exit 1; fi
if ! kill -0 "$TOKEN_SERVER_TECH_PID" 2>/dev/null; then echo "Technical token server failed." >&2; exit 1; fi
if ! kill -0 "$TOKEN_SERVER_CODE_PID" 2>/dev/null; then echo "Coding token server failed." >&2; exit 1; fi
if ! kill -0 "$TECH_AGENT_PID" 2>/dev/null; then echo "Technical agent failed." >&2; exit 1; fi
if ! kill -0 "$CODE_AGENT_PID" 2>/dev/null; then echo "Coding agent failed." >&2; exit 1; fi
if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then echo "Frontend failed." >&2; exit 1; fi
if ! kill -0 "$AI_INTERVIEW_UI_PID" 2>/dev/null; then echo "ai-interview-ui failed." >&2; exit 1; fi

echo "=================================================="
echo "          AI INTERVIEW PLATFORM ACTIVE            "
echo "=================================================="
echo "LiveKit Media server   : ws://localhost:7880"
echo "Technical Interview    : http://localhost:8000"
echo "Coding Interview       : http://localhost:8001"
echo "Legacy frontend        : http://localhost:$FRONTEND_PORT"
echo "AI Interview UI        : http://localhost:$AI_INTERVIEW_UI_PORT"
echo "  (link generator /links, candidate /interview — uses technical API :8000)"
echo "Press Ctrl+C to stop all services."

while true; do
  if ! kill -0 "$LIVEKIT_PID" 2>/dev/null; then echo "LiveKit server exited."; exit 1; fi
  if ! kill -0 "$TOKEN_SERVER_TECH_PID" 2>/dev/null; then echo "Technical Token server exited."; exit 1; fi
  if ! kill -0 "$TOKEN_SERVER_CODE_PID" 2>/dev/null; then echo "Coding Token server exited."; exit 1; fi
  if ! kill -0 "$TECH_AGENT_PID" 2>/dev/null; then echo "Technical agent exited."; exit 1; fi
  if ! kill -0 "$CODE_AGENT_PID" 2>/dev/null; then echo "Coding agent exited."; exit 1; fi
  if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then echo "Frontend exited."; exit 1; fi
  if ! kill -0 "$AI_INTERVIEW_UI_PID" 2>/dev/null; then echo "ai-interview-ui exited."; exit 1; fi
  sleep 2
done
