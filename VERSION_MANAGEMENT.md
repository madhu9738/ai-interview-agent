# AI Interview Platform - Version Management Guide

## Frozen Versions (April 8, 2026)

### System Tools
- **Python**: 3.10.13
- **Node.js**: v25.2.1
- **npm**: 11.6.2
- **LiveKit Server**: 1.10.0
- **Git**: Any modern version

### Python Backend Packages
All packages are frozen to specific versions in `requirements-frozen.txt`

**Core Dependencies:**
- fastapi==0.128.5
- uvicorn==0.40.0
- websockets==15.0.1
- groq==0.37.1
- PyJWT==2.12.1
- python-dotenv==1.2.1

**LiveKit Ecosystem:**
- livekit==1.1.3
- livekit-agents==1.5.1
- livekit-api==1.1.0
- livekit-plugins-openai==1.5.1
- livekit-protocol==1.1.3

### Frontend Dependencies
All packages are locked in `frontend/package.json`

**Key Libraries:**
- react@19.2.4
- react-dom@19.2.4
- react-scripts@5.0.1
- livekit-client@2.18.0
- @testing-library/react@16.3.2

## Setup Instructions

### Method 1: Automated Quick Start (Recommended)
```bash
cd ai-interview-agent
chmod +x QUICK_START.sh
./QUICK_START.sh
```

### Method 2: Manual Step-by-Step
Follow the detailed instructions in `SETUP_COMPLETE.md`

### Method 3: From Frozen Files
```bash
# Backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-frozen.txt

# Frontend
cd frontend
npm install
cd ..
```

## Verifying Versions

### Check Python Packages
```bash
source venv/bin/activate
pip list | grep -E "fastapi|groq|livekit|uvicorn"
```

### Check Node Packages
```bash
npm list react livekit-client react-scripts
```

### Check System Tools
```bash
python3 --version
node --version
npm --version
livekit-server --version
```

## Updating Versions (When Needed)

### Update Single Python Package
```bash
source venv/bin/activate
pip install --upgrade package-name==new-version
pip freeze > requirements-frozen.txt  # Update frozen file
```

### Update All Python Packages
```bash
source venv/bin/activate
pip list --outdated
pip install -U -r requirements-frozen.txt
pip freeze > requirements-frozen.txt
```

### Update Frontend Packages
```bash
cd frontend
npm update
npm list > package-lock-frozen.txt
```

## Environment-Specific Configurations

### Development Environment (.env)
```env
DEBUG=true
LIVEKIT_URL=ws://localhost:7880
AGENT_CONFIG_PATH=backend/config/agent.json
```

### Production Environment (.env.prod)
```env
DEBUG=false
LIVEKIT_URL=ws://your-production-livekit-url
AGENT_CONFIG_PATH=backend/config/agent.json
```

## Troubleshooting Version Issues

### Python Version Mismatch
```bash
# Check current Python
python3 --version

# Should be 3.10.x
# If not, specify explicitly
python3.10 -m venv venv
```

### Package Conflicts
```bash
# Clear and reinstall
rm -rf venv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-frozen.txt
```

### npm Dependency Issues
```bash
# Clear npm cache
npm cache clean --force

# Reinstall from scratch
rm -rf frontend/node_modules package-lock.json
cd frontend
npm install
```

## CI/CD Integration

### GitHub Actions Example
```yaml
name: Setup Environment

on: [push]

jobs:
  setup:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.10.13'
      
      - name: Set up Node.js
        uses: actions/setup-node@v3
        with:
          node-version: '25.2.1'
      
      - name: Install backend dependencies
        run: |
          python -m venv venv
          source venv/bin/activate
          pip install -r requirements-frozen.txt
      
      - name: Install frontend dependencies
        run: |
          cd frontend
          npm install
```

## Deployment Checklist

- [ ] All frozen versions match target environment
- [ ] .env file configured with production keys
- [ ] Python virtual environment created and activated
- [ ] All Python packages installed with correct versions
- [ ] Node dependencies installed via npm install
- [ ] LiveKit server installed and configured
- [ ] Port 3000 (frontend), 8000 (backend), 7880 (LiveKit) available
- [ ] Tested with: `./start_all.sh`

## Support

For issues with specific versions:
1. Check `SETUP_COMPLETE.md` for detailed troubleshooting
2. Refer to official documentation:
   - Python: https://www.python.org/
   - Node.js: https://nodejs.org/
   - FastAPI: https://fastapi.tiangolo.com/
   - React: https://react.dev/
   - LiveKit: https://docs.livekit.io/

## Version History

| Date | Python | Node.js | npm | LiveKit | Status |
|------|--------|---------|-----|---------|--------|
| 2026-04-08 | 3.10.13 | v25.2.1 | 11.6.2 | 1.10.0 | Current |

## Next Steps

1. Follow `SETUP_COMPLETE.md` for detailed step-by-step instructions
2. Or run `./QUICK_START.sh` for automated setup
3. Update .env with your API keys
4. Start the platform with `./start_all.sh`
