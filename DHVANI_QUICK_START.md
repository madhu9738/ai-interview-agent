# 🚗 Dhvani - Quick Start Guide

## Installation & Setup

### Prerequisites
- Python 3.9+
- Node.js 16+
- FastAPI
- React 18+

### Step 1: Backend Setup

```bash
# Navigate to project root
cd /Users/fci/Desktop/AI_Interview

# Install Python dependencies
pip install -r backend/requirements.txt

# Add new dependencies for Dhvani (optional, included in base)
# Already included: FastAPI, Groq, LiveKit, uvicorn
```

### Step 2: Frontend Setup

```bash
# Navigate to frontend
cd ai-interview-ui

# Install dependencies (if not already done)
npm install

# The DhvaniUI component and CSS are already included
```

### Step 3: Run the Demo

#### Quick Demo (Terminal-based)
```bash
cd /Users/fci/Desktop/AI_Interview
python dhvani_demo.py
```

This will:
- ✓ Start journey with warm welcome
- ✓ Simulate vehicle inspection (find low tyre pressure)
- ✓ Handle toll detection and wallet topup
- ✓ Suggest lunch stop with charging facilities
- ✓ Alert about rain and enable safety features
- ✓ Guide to arrival at destination

**Expected Output:**
```
======================================================================
  🚗 DHVANI - AI DRIVER COMPANION DEMO
======================================================================

📍 Scenario: Family of 4 entering the car for a vacation trip
📍 Origin: Chennai
📍 Destination: Bangalore (350 km)
📍 Vehicle: Electric Vehicle (100% battery)

🤖 DHVANI: Welcome to your journey! I'm Dhvani, your AI driver companion...
[continues with full journey simulation]
```

---

## API Usage

### Start a Journey

```bash
curl -X POST http://localhost:8000/api/dhvani/journey/start \
  -H "Content-Type: application/json" \
  -d '{
    "origin": "Chennai",
    "passengers": 4,
    "vehicle_type": "EV"
  }'
```

**Response:**
```json
{
  "text": "Welcome to your journey! I'm Dhvani...",
  "action": "speak",
  "ui_update": {"phase": "welcome"},
  "requires_user_input": false
}
```

### Set Destination

```bash
# Get journey_id from response above
JOURNEY_ID="journey_1234567890"

curl -X POST http://localhost:8000/api/dhvani/journey/$JOURNEY_ID/destination \
  -H "Content-Type: application/json" \
  -d '{"destination": "Bangalore"}'
```

### Trigger Vehicle Check

```bash
curl -X POST http://localhost:8000/api/dhvani/journey/$JOURNEY_ID/vehicle-check
```

**Response includes vehicle issues found:**
```json
{
  "text": "Vehicle check complete. I found low tyre pressure on the rear right tyre...",
  "action": "vehicle_check",
  "action_params": {
    "issues": ["Low tyre pressure on rear right tyre"]
  },
  "requires_user_input": true
}
```

### Handle Toll Decision

```bash
curl -X POST http://localhost:8000/api/dhvani/journey/$JOURNEY_ID/toll-topup \
  -H "Content-Type: application/json" \
  -d '{
    "should_topup": true,
    "amount": 200
  }'
```

### Get Current Journey State

```bash
curl -X GET http://localhost:8000/api/dhvani/journey/$JOURNEY_ID/state
```

**Response:**
```json
{
  "journey_id": "journey_1234567890",
  "phase": "en_route",
  "destination": "Bangalore",
  "distance_traveled_km": 100,
  "total_distance_km": 350,
  "battery_level": 80,
  "wallet_balance": 700,
  "elapsed_minutes": 60,
  "vehicle_issues": []
}
```

---

## Web Interface Usage

### 1. Start Backend

```bash
cd /Users/fci/Desktop/AI_Interview

# Set up your .env file with required API keys
# GROQ_API_KEY, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, etc.

python -m uvicorn backend.app.main:app --reload --port 8000
```

### 2. Start Frontend

```bash
cd ai-interview-ui
npm start
```

The app will open at `http://localhost:3000`

### 3. Access Dhvani Demo

```
http://localhost:3000/dhvani
```

### 4. Interact with UI

The DhvaniUI component provides:
- **Journey visualization** - Real-time progress tracking
- **Conversation panel** - Voice interaction history
- **Vehicle dashboard** - System status monitoring
- **Action buttons** - Context-sensitive responses (toll, restaurants, etc.)

---

## Integration with Existing Platform

### Add to Your Main FastAPI App

Edit `backend/app/main.py`:

```python
from fastapi import FastAPI
from backend.app.dhvani_integration import setup_dhvani

app = FastAPI()

# Register Dhvani routes
setup_dhvani(app)

# Your existing routes...
@app.get("/")
async def root():
    return {"message": "AI Interview Platform"}
```

### Add to React App Navigation

Edit `ai-interview-ui/src/App.jsx`:

```jsx
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import DhvaniUI from './components/DhvaniUI';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Your existing routes */}
        <Route path="/dhvani" element={<DhvaniUI journeyId={generateJourneyId()} />} />
      </Routes>
    </BrowserRouter>
  );
}
```

---

## Demo Scenario Details

### Phase 1: Welcome (0 min)
```
Family enters vehicle
→ Dhvani: Warm welcome message
→ Dhvani: Asks destination proactively
```

### Phase 2: Navigation Setup (1 min)
```
User: "We're going to Bangalore"
→ GPS Navigation ON
→ AC/Climate Control ON
→ Distance calculated: 350 km
```

### Phase 3: Vehicle Inspection (2 min)
```
→ Comprehensive system check initiated
→ Issue found: Low tyre pressure (rear right)
→ Suggestion: Service station 8 km ahead
```

### Phase 4: En Route Monitoring (2-100 km)
```
→ Continuous journey monitoring
→ Toll gate detection at 100 km
→ Wallet balance check (₹500, low for toll)
```

### Phase 5: Toll Management
```
User: "Add balance"
→ Amount: ₹200 added
→ New balance: ₹700
→ Proceed to toll gate
```

### Phase 6: Lunch Suggestion (175 km / 50% progress)
```
Journey progress: 175 km / 350 km = 50%
Battery: 60% (after toll)
→ "Time for lunch! Here are recommendations..."
→ Restaurants with EV charging facilities
→ User selects: Grand Hotel Restaurant
```

### Phase 7: Weather Alert (260 km / 75%)
```
Weather detected: Rain ahead
→ Enable defog mode
→ Activate headlights
→ Safety warning: Slippery roads
```

### Phase 8: Final Leg & Arrival (315-350 km)
```
Approaching destination
→ 35 km remaining
→ Estimated arrival: 15 minutes
→ Journey summary and feedback
```

---

## Configuration

### Environment Variables (.env)

```env
# LLM Configuration
GROQ_API_KEY=your_groq_api_key
LLM_MODEL=mixtral-8x7b-32768

# LiveKit Configuration
LIVEKIT_URL=ws://your_livekit_server
LIVEKIT_API_KEY=your_livekit_key
LIVEKIT_API_SECRET=your_livekit_secret

# Voice Configuration
STT_PROVIDER=groq
TTS_API_KEY=your_tts_key
TTS_VOICE_ID=your_voice_id

# Optional: Real API Integration
GOOGLE_MAPS_API_KEY=optional
TOLL_SYSTEM_API_KEY=optional
WEATHER_API_KEY=optional
```

### Customize Journey

Edit `dhvani_agent.py` to customize:

```python
# Change welcome message
BASE_SYSTEM_PROMPT = "Your custom prompt here..."

# Change vehicle issues
self.context.journey_state.vehicle_state.issues = ["Your custom issue"]

# Change restaurant suggestions
suggestions = [
    {"name": "Your Restaurant", "distance": 5, ...}
]
```

---

## Troubleshooting

### Demo Script Issues

**Issue: "ModuleNotFoundError: No module named 'backend'"**
```bash
# Run from project root
cd /Users/fci/Desktop/AI_Interview
python dhvani_demo.py
```

**Issue: No output or slow response**
```bash
# Check Python version
python --version  # Should be 3.9+

# Run with verbose output
python -u dhvani_demo.py
```

### API Issues

**Issue: WebSocket connection failed**
```bash
# Make sure backend is running
python -m uvicorn backend.app.main:app --reload

# Check if port 8000 is available
lsof -i :8000
```

**Issue: CORS errors in browser**
```python
# Verify CORS middleware is enabled in main.py
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### Frontend Issues

**Issue: DhvaniUI component not loading**
```bash
# Verify files exist
ls -la ai-interview-ui/src/components/DhvaniUI.*

# Check for import errors
npm run build
```

**Issue: WebSocket not receiving updates**
```javascript
// Check browser console for errors
// Verify journey_id is being passed
<DhvaniUI journeyId={validJourneyId} />

// Check WebSocket status in DevTools > Network
```

---

## Performance Tips

1. **Use Speed Multiplier for Demo**
   ```python
   # Demo runs 10x faster than real time
   results = await controller.run_scenario(speed_multiplier=10.0)
   ```

2. **Batch WebSocket Updates**
   ```javascript
   // Updates sent every 100ms
   // No need to poll, WebSocket is push-based
   ```

3. **Mock External APIs**
   - Already implemented for all services
   - No real API calls required for demo
   - Ready to swap with real APIs

---

## Next Steps

1. **Integrate with Live Voice** - Connect to actual LiveKit room
2. **Add Real APIs** - Google Maps, toll systems, weather services
3. **Customize Prompts** - Domain-specific language and preferences
4. **Add Multi-language** - Support regional languages
5. **Production Deployment** - Docker, cloud infrastructure
6. **Real Vehicle Integration** - Connect to vehicle CAN bus

---

## Support & Documentation

- **Full Documentation**: See `DHVANI_README.md`
- **API Reference**: Check `dhvani_routes.py`
- **Agent Logic**: Review `dhvani_agent.py`
- **Event System**: See `dhvani_event_system.py`
- **UI Components**: Check `DhvaniUI.jsx` and `DhvaniUI.css`

---

**Ready to experience Dhvani? Run `python dhvani_demo.py` now!** 🚀
