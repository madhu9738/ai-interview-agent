# 🚀 AI Interview Platform — Setup Guide (Azure / Ubuntu)

## Prerequisites

| Tool | Version | Notes |
|------|---------|-------|
| Python | 3.10+ | Backend agents & token servers |
| Node.js | 18+ | React frontend |
| LiveKit Server | Latest | Local WebRTC media server |
| Git | Any | To clone the repo |

---

## Step 1 — Install System Dependencies

```bash
# Update packages
sudo apt update && sudo apt upgrade -y

# Install Python & pip
sudo apt install -y python3 python3-pip python3-venv

# Install Node.js 18 (via NodeSource)
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# Verify versions
python3 --version   # Should be 3.10+
node --version      # Should be v18+
npm --version
```

---

## Step 2 — Install LiveKit Server

```bash
# Download and install LiveKit server binary
curl -sSL https://get.livekit.io | bash

# Verify
livekit-server --version
```

---

## Step 3 — Clone the Repository

```bash
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent
```

---

## Step 4 — Configure Environment Variables

```bash
# Copy the example env file (create one if it doesn't exist)
cp .env.example .env 2>/dev/null || touch .env

# Edit with your API keys
nano .env
```

Add all required keys to `.env`:

```env
# LiveKit (use the defaults for local LiveKit server)
LIVEKIT_URL=ws://localhost:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret

# OpenAI (or compatible LLM provider)
OPENAI_API_KEY=sk-...

# Cartesia TTS
CARTESIA_API_KEY=...

# (Optional) Groq for faster inference
GROQ_API_KEY=...
```

> ⚠️ **Never commit `.env` to Git — it is already in `.gitignore`.**

---

## Step 5 — Install Python Dependencies

```bash
# Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate

# Install all backend dependencies
pip install -r backend/requirements.txt
```

---

## Step 6 — Install Frontend Dependencies

```bash
cd frontend
npm install
cd ..
```

---

## Step 7 — Start the Platform

```bash
# Make the startup script executable
chmod +x start_platform.sh stop_all.sh

# Start everything
./start_platform.sh
```

This will start all 6 services:

| Service | Port | Description |
|---------|------|-------------|
| LiveKit Server | 7880 | WebRTC media server |
| Technical Token Server | 8000 | Token + state for technical interview |
| Coding Token Server | 8001 | Token + state for coding interview |
| Technical AI Agent | — | AI interviewer (technical) |
| Coding AI Agent | — | AI interviewer (coding) |
| React Frontend | 3002 | Web UI |

---

## Step 8 — Open Firewall Ports (Azure)

In the **Azure Portal → VM → Networking → Add inbound port rule**, open:

| Port | Protocol | Purpose |
|------|----------|---------|
| 3002 | TCP | Frontend UI |
| 7880 | TCP | LiveKit WebRTC |
| 8000 | TCP | Technical token server |
| 8001 | TCP | Coding token server |

Then access the app at: `http://<YOUR_VM_PUBLIC_IP>:3002`

---

## Step 9 — (Optional) Run as Background Service

To keep the platform running after you close the terminal:

```bash
# Install tmux
sudo apt install -y tmux

# Start a new session
tmux new -s interview

# Run the platform inside tmux
./start_platform.sh

# Detach from tmux (keep it running in background)
# Press: Ctrl+B then D

# Reattach later
tmux attach -t interview
```

---

## Stopping the Platform

```bash
./stop_all.sh
# or press Ctrl+C inside the terminal where start_platform.sh is running
```

---

## GPU Note (H100)

The H100 GPU is **not required** for the current setup — all AI inference is handled by external APIs (OpenAI, Cartesia). The GPU would only be needed if you want to:

- Run a **local LLM** (e.g., LLaMA, Mistral) instead of OpenAI API
- Run a **local TTS model** instead of Cartesia API

For now, the platform runs entirely on CPU and uses cloud APIs, so the H100 is available for other workloads on the same machine.

---

## Updating to Latest Code

```bash
cd ai-interview-agent
git pull origin main
pip install -r backend/requirements.txt   # if backend deps changed
cd frontend && npm install && cd ..       # if frontend deps changed
./start_platform.sh
```
