# 🚀 AI Interview Platform — Complete End-to-End Setup Guide

**Last Updated**: April 8, 2026  
**Python Version**: 3.10.13  
**Node.js Version**: v25.2.1  
**npm Version**: 11.6.2  
**LiveKit Server**: 1.10.0

---

## Table of Contents
1. [System Requirements](#system-requirements)
2. [Prerequisites Installation](#prerequisites-installation)
3. [Repository Setup](#repository-setup)
4. [Environment Configuration](#environment-configuration)
5. [Backend Setup](#backend-setup)
6. [Frontend Setup](#frontend-setup)
7. [Starting the Platform](#starting-the-platform)
8. [Troubleshooting](#troubleshooting)

---

## System Requirements

### Minimum Specifications
- **OS**: macOS, Linux (Ubuntu 20.04+), or Windows with WSL2
- **RAM**: 4GB minimum (8GB recommended)
- **Disk Space**: 2GB free space
- **Network**: Stable internet connection for API calls

### Software Versions (Frozen)
| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.10.13 | Backend & agents |
| Node.js | v25.2.1 | Frontend runtime |
| npm | 11.6.2 | Node package manager |
| LiveKit | 1.10.0 | WebRTC media server |
| Git | Any modern version | Version control |

---

## Prerequisites Installation

### macOS Setup

```bash
# 1. Install Homebrew (if not already installed)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. Install specific Python version
brew install python@3.10

# 3. Install Node.js (will get latest stable)
brew install node

# 4. Verify versions (should match frozen versions above)
python3 --version      # Should be 3.10.13
node --version         # Should be v25.2.1 or compatible
npm --version          # Should be 11.6.2 or compatible

# 5. Verify pip
python3 -m pip --version
```

### Ubuntu/Debian Setup

```bash
# 1. Update system packages
sudo apt update && sudo apt upgrade -y

# 2. Install Python 3.10 and venv
sudo apt install -y python3.10 python3.10-venv python3.10-dev python3-pip

# 3. Set Python 3.10 as default (optional)
sudo update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.10 1

# 4. Install Node.js 25 (Latest LTS)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs

# 5. Verify versions
python3 --version
node --version
npm --version
```

### Windows (WSL2) Setup

```bash
# WSL2 follows Ubuntu/Debian instructions above
# After WSL2 installation, run the Ubuntu/Debian setup commands
```

---

## Repository Setup

### Clone the Repository

```bash
# Navigate to your desired directory
cd ~/projects  # or your preferred location

# Clone the repository
git clone https://github.com/madhu9738/ai-interview-agent.git
cd ai-interview-agent

# Verify the structure
ls -la
```

---

## Environment Configuration

### Create .env File

```bash
# Copy the example environment file
cp .env.example .env

# Edit the file with your API keys
nano .env  # or use your preferred editor (vim, code, etc.)
```

### Required Environment Variables

Add these to your `.env` file:

```env
# === LiveKit Configuration ===
LIVEKIT_URL=ws://localhost:7880
LIVEKIT_API_KEY=devkey
LIVEKIT_API_SECRET=secret
LIVEKIT_ROOM=interview-room
LIVEKIT_CANDIDATE_IDENTITY=candidate1
LIVEKIT_AGENT_IDENTITY=interview-agent

# === LLM Configuration ===
GROQ_API_KEY=your-groq-key-here
LLM_MODEL=openai/gpt-oss-120b
STT_MODEL=whisper-large-v3
STT_LANGUAGE=en

# === Cartesia TTS Configuration ===
CARTESIA_API_KEY=your-cartesia-key-here
CARTESIA_MODEL_ID=sonic-3
CARTESIA_VOICE_ID=f786b574-daa5-4673-aa0c-cbe3e8534c02
CARTESIA_VERSION=2025-04-16
TTS_LANGUAGE=en
TTS_SAMPLE_RATE=24000
TTS_CHANNELS=1

# === VAD & Timing Configuration ===
VAD_RMS_THRESHOLD=500
MIN_SPEECH_MS=600
END_OF_TURN_SILENCE_MS=1200
MAX_UTTERANCE_MS=15000
MIN_PEAK_RMS=650
DUPLICATE_TRANSCRIPT_WINDOW_SECONDS=12
SHORT_ACKNOWLEDGEMENT_WINDOW_SECONDS=8
REPLY_MIN_SECONDS=2.0
REPLY_SECONDS_PER_WORD=0.42
REPLY_TRAILING_SILENCE_SECONDS=0.75

# === Agent Configuration ===
STARTUP_GREETING=Hi, good day! I am Alex. What can we chat about today?
AGENT_CONFIG_PATH=backend/config/agent.json
```

### Important Notes
- ⚠️ **Never commit `.env` to Git** — it's in `.gitignore` for security
- Add your actual API keys for OpenAI, Groq, and Cartesia
- Keep `.env` file safe and share securely with team members only

---

## Backend Setup

### Create Python Virtual Environment

```bash
# Navigate to project root
cd ai-interview-agent

# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate  # macOS/Linux
# OR
venv\Scripts\activate     # Windows PowerShell
# OR
source venv/Scripts/activate  # Windows Git Bash
```

### Install Frozen Python Dependencies

```bash
# Ensure venv is activated
which python  # Should show path inside venv/

# Upgrade pip to latest
pip install --upgrade pip setuptools wheel

# Install exact versions from frozen requirements
pip install \
  fastapi==0.128.5 \
  groq==0.37.1 \
  livekit==1.1.3 \
  livekit-agents==1.5.1 \
  livekit-api==1.1.0 \
  livekit-blingfire==1.1.0 \
  livekit-plugins-openai==1.5.1 \
  livekit-protocol==1.1.3 \
  PyJWT==2.12.1 \
  python-dotenv==1.2.1 \
  uvicorn==0.40.0 \
  websockets==15.0.1
```

### Verify Installation

```bash
# Verify all packages are installed with correct versions
pip list | grep -E "fastapi|groq|livekit|PyJWT|uvicorn|websockets"

# Expected output:
# fastapi                          0.128.5
# groq                             0.37.1
# livekit                          1.1.3
# livekit-agents                   1.5.1
# PyJWT                            2.12.1
# python-dotenv                    1.2.1
# uvicorn                          0.40.0
# websockets                        15.0.1
```

---

## Frontend Setup

### Install Node Dependencies

```bash
# Navigate to frontend directory
cd ai-interview-agent/frontend

# Install frozen npm dependencies
npm install

# This installs:
# - react@19.2.4
# - react-dom@19.2.4
# - react-scripts@5.0.1
# - livekit-client@2.18.0
# - @testing-library/react@16.3.2
# - @testing-library/jest-dom@6.9.1
# - @testing-library/dom@10.4.1
# - @testing-library/user-event@13.5.0
# - web-vitals@2.1.4
```

### Verify Installation

```bash
# Check npm packages
npm list react react-dom react-scripts livekit-client

# Return to project root
cd ..
```

---

## LiveKit Server Setup

### Installation

**macOS:**
```bash
# Install LiveKit server
brew install livekit-server

# Verify installation
livekit-server --version  # Should be 1.10.0 or compatible
```

**Ubuntu/Linux:**
```bash
# Download and install LiveKit
curl -sSL https://get.livekit.io | bash

# Verify installation
livekit-server --version
```

**macOS (Manual Alternative):**
```bash
# Download directly
curl -sSL https://github.com/livekit/livekit-server/releases/download/v1.10.0/livekit-server_Darwin_arm64.tar.gz | tar -xz

# Make executable
chmod +x livekit-server

# Move to PATH (optional)
sudo mv livekit-server /usr/local/bin/
```

---

## Starting the Platform

### Option 1: Start All Services (Recommended)

```bash
# From project root
cd ai-interview-agent

# Make scripts executable
chmod +x start_all.sh stop_all.sh

# Start everything
./start_all.sh
```

**What this starts:**
- ✅ LiveKit server (ws://localhost:7880)
- ✅ Backend token server (http://localhost:8000)
- ✅ Voice agent (Python process)
- ✅ React frontend (http://localhost:3000)

**Expected output:**
```
[SUCCESS] LiveKit server started on ws://localhost:7880
[SUCCESS] Backend token server started on http://localhost:8000
[SUCCESS] Voice agent started
[SUCCESS] Frontend started on http://localhost:3000
```

### Option 2: Start Services Manually

```bash
# Terminal 1: LiveKit Server
livekit-server --dev

# Terminal 2: Backend (from project root with venv activated)
source venv/bin/activate
uvicorn backend.app.token_server:app --reload --host 0.0.0.0 --port 8000

# Terminal 3: Voice Agent (from project root with venv activated)
source venv/bin/activate
python -m backend.app.voice_agent

# Terminal 4: Frontend
cd frontend
npm start
```

### Option 3: Technical Interview Mode

```bash
# From project root
chmod +x start_technical_interview.sh
./start_technical_interview.sh

# This uses backend/config/technical_interview.json instead of agent.json
```

---

## Verification Checklist

After starting the platform, verify everything is working:

```bash
# 1. Check LiveKit server
curl http://localhost:7880/info

# 2. Check backend token server
curl http://localhost:8000/docs

# 3. Open frontend in browser
open http://localhost:3000  # macOS
# OR
xdg-open http://localhost:3000  # Linux
# OR manually navigate to http://localhost:3000
```

### Expected Responses
- ✅ LiveKit `/info` returns server information
- ✅ Backend `/docs` shows Swagger API documentation
- ✅ Frontend loads in browser without errors
- ✅ No errors in terminal outputs

---

## Stopping the Platform

```bash
# If using start_all.sh:
./stop_all.sh

# If running manually, press Ctrl+C in each terminal
```

---

## Creating Frozen Requirements Files

To freeze current versions for reproducibility:

```bash
# Create frozen backend requirements
source venv/bin/activate
pip freeze > backend/requirements-frozen.txt

# Create frozen frontend dependencies
cd frontend
npm list --depth=0 > dependencies-frozen.txt
cd ..
```

---

## Troubleshooting

### Python Virtual Environment Issues

**Problem:** `ModuleNotFoundError: No module named 'fastapi'`

```bash
# Solution 1: Verify venv is activated
which python  # Should show path with 'venv' in it

# Solution 2: Reinstall dependencies
source venv/bin/activate
pip install -r backend/requirements-frozen.txt

# Solution 3: Recreate venv
rm -rf venv
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements-frozen.txt
```

### Port Already in Use

**Problem:** `Address already in use`

```bash
# Find process using port 8000
lsof -i :8000

# Kill the process
kill -9 <PID>

# Or use different port
uvicorn backend.app.token_server:app --port 8001
```

### LiveKit Connection Issues

**Problem:** WebRTC connection fails

```bash
# Verify LiveKit is running
curl http://localhost:7880/info

# Restart LiveKit
livekit-server --dev --clear-state

# Check firewall settings (allow ports 7880, 7881)
```

### Frontend Not Loading

**Problem:** `npm start` fails

```bash
# Clear npm cache
npm cache clean --force

# Reinstall dependencies
rm -rf node_modules package-lock.json
npm install

# Restart
npm start
```

### API Key Issues

**Problem:** Authentication errors

```bash
# Verify .env file has all required keys
cat .env | grep -E "API_KEY|URL"

# Ensure no extra spaces around = sign
# Format should be: KEY=value
```

---

## Production Deployment

For production deployment, see:
- `TECHNICAL_INTERVIEW_ARCHITECTURE.md` for architecture details
- Docker setup (if available)
- Environment-specific configurations

---

## Support & Resources

- **Repository**: https://github.com/madhu9738/ai-interview-agent
- **LiveKit Docs**: https://docs.livekit.io/
- **FastAPI Docs**: https://fastapi.tiangolo.com/
- **React Docs**: https://react.dev/

---

## Version Lockfile

Commit this file to version control to ensure all team members use identical versions:

```bash
git add SETUP_COMPLETE.md backend/requirements-frozen.txt
git commit -m "Lock all dependency versions for reproducible setup"
```

---

**Setup Complete!** 🎉

Your AI Interview Platform is now ready to use. Start with `./start_all.sh` and navigate to `http://localhost:3000`.
