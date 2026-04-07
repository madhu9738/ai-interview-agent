#!/usr/bin/env bash
set -euo pipefail

pkill -f "livekit-server --dev" 2>/dev/null || true
pkill -f "uvicorn backend.app.token_server:app" 2>/dev/null || true
pkill -f "python3 -m backend.app.voice_agent" 2>/dev/null || true
pkill -f "python3 -m backend.app.technical_interview_agent" 2>/dev/null || true
pkill -f "react-scripts start" 2>/dev/null || true

echo "Requested shutdown for LiveKit, token server, voice agents, and frontend."
