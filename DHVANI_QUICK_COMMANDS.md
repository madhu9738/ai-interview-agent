# 🚗 Dhvani Quick Commands

## Start Everything

### Terminal 1: Backend Server
```bash
cd /Users/fci/Desktop/AI_Interview
python -m uvicorn backend.app.main:app --reload
```
✅ Runs on `http://localhost:8000`

### Terminal 2: Run Demo
```bash
cd /Users/fci/Desktop/AI_Interview
python dhvani_demo.py
```
✅ Full 26-minute journey simulation

### Terminal 3: Frontend Server
```bash
cd /Users/fci/Desktop/AI_Interview/ai-interview-ui
npm start
```
✅ Runs on `http://localhost:3000`

---

## Test Endpoints

### Health Check
```bash
curl http://localhost:8000/api/dhvani/health
```

### Start Journey
```bash
curl -X POST http://localhost:8000/api/dhvani/journey/start \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "Chennai",
    "passengers": 4,
    "vehicle_type": "EV"
  }'
```

### Set Destination (replace JOURNEY_ID)
```bash
curl -X POST http://localhost:8000/api/dhvani/journey/JOURNEY_ID/destination \
  -H "Content-Type: application/json" \
  -d '{"destination": "Bangalore"}'
```

### Vehicle Check
```bash
curl -X POST http://localhost:8000/api/dhvani/journey/JOURNEY_ID/vehicle-check
```

### Get Current State
```bash
curl http://localhost:8000/api/dhvani/journey/JOURNEY_ID/state
```

---

## Access Web UI

After all three services are running:

### Dhvani Demo Page
```
http://localhost:3000/dhvani
```

### API Documentation
```
http://localhost:8000/docs
```

---

## Documentation

| Need | File |
|------|------|
| Get Started Fast | `DHVANI_QUICK_START.md` |
| Full Reference | `DHVANI_README.md` |
| See Journey Flow | `DHVANI_VISUAL_GUIDE.md` |
| Find Files | `DHVANI_FILE_INVENTORY.md` |
| Executive Summary | `PROJECT_COMPLETION_REPORT.md` |

---

## Troubleshooting

### Server won't start
```bash
# Check if port 8000 is in use
lsof -i :8000

# Kill existing process
kill -9 <PID>
```

### Module import error
```bash
# Make sure you're in the right directory
cd /Users/fci/Desktop/AI_Interview

# Test import
python -c "from backend.app.main import app; print('✅ OK')"
```

### Frontend won't connect
```bash
# Make sure backend is running
curl http://localhost:8000/health

# Check npm packages
cd ai-interview-ui
npm install
```

---

## Project Files

### Backend Code
- `backend/app/dhvani_agent.py` - Core agent logic
- `backend/app/dhvani_event_system.py` - Event management
- `backend/app/dhvani_routes.py` - API endpoints
- `backend/app/dhvani_integration.py` - Integration helper
- `backend/app/main.py` - Main app (NEW)

### Frontend Code
- `ai-interview-ui/src/components/DhvaniUI.jsx` - React component
- `ai-interview-ui/src/components/DhvaniUI.css` - Styling

### Demo & Docs
- `dhvani_demo.py` - Complete journey demo
- `DHVANI_*.md` - Comprehensive documentation

---

## Status

✅ **Everything is working!**

Backend: Running ✓
Frontend: Ready to start ✓
Demo: Executable ✓
API: Functional ✓
Documentation: Complete ✓

**Ready to demonstrate to customer!** 🚀
