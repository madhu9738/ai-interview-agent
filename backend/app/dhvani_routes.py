"""
Dhvani FastAPI Backend Routes
Provides REST API endpoints for the Dhvani AI Driver Companion.
"""

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import BaseModel
from typing import Optional, List
import asyncio
import json
from datetime import datetime

from .dhvani_agent import DhvaniAgent, DhvaniResponse, JourneyPhase
from .dhvani_event_system import DhvaniEventSystem, DhvaniScenarioController


# ============= Pydantic Models =============

class StartJourneyRequest(BaseModel):
    """Request to start a new journey."""
    origin: str = "Chennai"
    passengers: int = 4
    vehicle_type: str = "EV"


class DestinationInput(BaseModel):
    """User input for destination."""
    destination: str


class TollDecision(BaseModel):
    """User decision on toll topup."""
    should_topup: bool
    amount: Optional[float] = None


class WeatherUpdate(BaseModel):
    """Weather update event."""
    condition: str
    severity: Optional[str] = None


class JourneyProgressUpdate(BaseModel):
    """Update journey progress."""
    distance_km: float
    elapsed_minutes: float
    battery_level: Optional[int] = None


class RestaurantSelection(BaseModel):
    """User selects a restaurant."""
    restaurant_name: str


class JourneyStateResponse(BaseModel):
    """Current journey state."""
    journey_id: str
    phase: str
    destination: Optional[str]
    distance_traveled_km: float
    total_distance_km: Optional[float]
    battery_level: int
    wallet_balance: float
    elapsed_minutes: float
    vehicle_issues: List[str]


class ResponseModel(BaseModel):
    """Dhvani response model."""
    text: str
    action: Optional[str] = None
    action_params: dict = {}
    ui_update: dict = {}
    requires_user_input: bool = False


# ============= Global State =============
active_agents: dict = {}  # journey_id -> DhvaniAgent
active_event_systems: dict = {}  # journey_id -> DhvaniEventSystem
active_scenarios: dict = {}  # journey_id -> DhvaniScenarioController


# ============= Router Setup =============
router = APIRouter(prefix="/api/dhvani", tags=["dhvani"])


# ============= Endpoints =============

@router.post("/journey/start")
async def start_journey(request: StartJourneyRequest):
    """
    Start a new journey with the Dhvani agent.
    Returns a warm welcome message along with journey_id.
    """
    try:
        agent = DhvaniAgent()
        event_system = DhvaniEventSystem()
        
        # Update journey state with request data
        agent.context.journey_state.origin = request.origin
        agent.context.journey_state.passengers = request.passengers
        
        # Store agent and event system
        journey_id = agent.context.journey_id
        active_agents[journey_id] = agent
        active_event_systems[journey_id] = event_system
        
        # Get welcome response
        response = await agent.start_journey()
        
        return {
            "journey_id": journey_id,
            "state": {
                "distance_traveled_km": agent.context.journey_state.distance_traveled_km,
                "elapsed_minutes": agent.context.journey_state.elapsed_minutes,
                "battery_level": 100,  # Default battery for EV/SUV
                "toll_wallet_balance": agent.context.journey_state.wallet_balance,
                "vehicle_state": {
                    "temperature": agent.context.journey_state.vehicle_state.temperature,
                    "issues": agent.context.journey_state.vehicle_state.issues
                }
            },
            "message": response.text,
            "action": response.action,
            "action_params": response.action_params,
            "ui_update": response.ui_update,
            "requires_user_input": response.requires_user_input
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/destination", response_model=ResponseModel)
async def set_destination(journey_id: str, request: DestinationInput):
    """
    Handle user providing destination.
    Turns on GPS and AC, calculates route.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        response = await agent.handle_destination_input(request.destination)
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/vehicle-check", response_model=ResponseModel)
async def perform_vehicle_check(journey_id: str):
    """
    Trigger vehicle health inspection.
    Detects issues like low tyre pressure.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        response = await agent.trigger_vehicle_inspection()
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/toll-check", response_model=ResponseModel)
async def check_toll(journey_id: str):
    """
    Trigger toll detection and wallet check.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        response = await agent.handle_toll_detection(distance_to_toll=2.0)
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/toll-topup", response_model=ResponseModel)
async def handle_toll_topup(journey_id: str, request: TollDecision):
    """
    Handle toll wallet topup decision.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        
        if request.should_topup and request.amount:
            response = await agent.handle_toll_topup(request.amount)
        else:
            response = DhvaniResponse(
                text="No problem, we'll pay manually at the toll gate.",
                action="acknowledge",
                ui_update={"phase": "en_route"}
            )
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/lunch-suggestion", response_model=ResponseModel)
async def suggest_lunch(journey_id: str):
    """
    Suggest lunch/charging stops.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        response = await agent.suggest_lunch_stop()
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/lunch-selection", response_model=ResponseModel)
async def handle_lunch_selection(journey_id: str, request: RestaurantSelection):
    """
    Handle restaurant selection and navigate there.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        
        response_text = f"Perfect! I'm navigating to {request.restaurant_name}. We'll be there in about 15 minutes. "
        response_text += "I've also initiated charging. Enjoy your meal and let me know if you need anything else!"
        
        agent.context.add_to_history("assistant", response_text)
        
        return ResponseModel(
            text=response_text,
            action="navigate_to_restaurant",
            action_params={"restaurant": request.restaurant_name},
            ui_update={"phase": "lunch_break", "restaurant": request.restaurant_name}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/weather-alert", response_model=ResponseModel)
async def handle_weather_alert(journey_id: str, request: WeatherUpdate):
    """
    Handle weather alert and enable safety features.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        response = await agent.handle_weather_alert(request.condition)
        
        return ResponseModel(
            text=response.text,
            action=response.action,
            action_params=response.action_params,
            ui_update=response.ui_update,
            requires_user_input=response.requires_user_input
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/progress", response_model=JourneyStateResponse)
async def update_journey_progress(journey_id: str, request: JourneyProgressUpdate):
    """
    Update journey progress and return current state.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        agent.context.journey_state.distance_traveled_km = request.distance_km
        agent.context.journey_state.elapsed_minutes = request.elapsed_minutes
        
        if request.battery_level is not None:
            agent.context.journey_state.vehicle_state.battery_level = request.battery_level
        
        state = agent.get_journey_state()
        
        return JourneyStateResponse(
            journey_id=state["journey_id"],
            phase=state["phase"],
            destination=state["destination"],
            distance_traveled_km=state["distance_traveled_km"],
            total_distance_km=state["total_distance_km"],
            battery_level=state["battery_level"],
            wallet_balance=state["wallet_balance"],
            elapsed_minutes=state["elapsed_minutes"],
            vehicle_issues=state["vehicle_state"]["issues"]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/journey/{journey_id}/state", response_model=JourneyStateResponse)
async def get_journey_state(journey_id: str):
    """
    Get current journey state.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        state = agent.get_journey_state()
        
        return JourneyStateResponse(
            journey_id=state["journey_id"],
            phase=state["phase"],
            destination=state["destination"],
            distance_traveled_km=state["distance_traveled_km"],
            total_distance_km=state["total_distance_km"],
            battery_level=state["battery_level"],
            wallet_balance=state["wallet_balance"],
            elapsed_minutes=state["elapsed_minutes"],
            vehicle_issues=state["vehicle_state"]["issues"]
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/journey/{journey_id}/demo-run")
async def run_demo_scenario(journey_id: str):
    """
    Run the complete demo scenario for the journey.
    This simulates the entire trip with realistic timings.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        event_system = active_event_systems[journey_id]
        
        # Create scenario controller
        controller = DhvaniScenarioController(agent, event_system)
        active_scenarios[journey_id] = controller
        
        # Run scenario with speed multiplier (faster for demo)
        results = await controller.run_scenario(speed_multiplier=10.0)
        
        return {
            "journey_id": journey_id,
            "scenario_complete": True,
            "total_events": len(results),
            "results": results,
            "timeline": controller.get_event_timeline()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/journey/{journey_id}/conversation-history")
async def get_conversation_history(journey_id: str):
    """
    Get conversation history for a journey.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        agent = active_agents[journey_id]
        
        return {
            "journey_id": journey_id,
            "total_messages": len(agent.context.conversation_history),
            "messages": agent.context.conversation_history
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/journey/{journey_id}")
async def end_journey(journey_id: str):
    """
    End a journey and clean up resources.
    """
    try:
        if journey_id not in active_agents:
            raise HTTPException(status_code=404, detail="Journey not found")
        
        # Get final state before cleanup
        agent = active_agents[journey_id]
        final_state = agent.get_journey_state()
        
        # Clean up
        del active_agents[journey_id]
        if journey_id in active_event_systems:
            del active_event_systems[journey_id]
        if journey_id in active_scenarios:
            del active_scenarios[journey_id]
        
        return {
            "status": "journey_ended",
            "journey_id": journey_id,
            "final_state": final_state
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/journeys/active")
async def get_active_journeys():
    """
    Get list of all active journeys.
    """
    try:
        journeys = []
        for journey_id, agent in active_agents.items():
            state = agent.get_journey_state()
            journeys.append({
                "journey_id": journey_id,
                "phase": state["phase"],
                "destination": state["destination"],
                "distance_traveled_km": state["distance_traveled_km"],
                "battery_level": state["battery_level"]
            })
        
        return {
            "total_active": len(journeys),
            "journeys": journeys
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ============= WebSocket for Real-time Updates =============

@router.websocket("/ws/{journey_id}")
async def websocket_endpoint(websocket: WebSocket, journey_id: str):
    """
    WebSocket endpoint for real-time journey updates.
    """
    await websocket.accept()
    
    if journey_id not in active_agents:
        await websocket.send_json({"error": "Journey not found"})
        await websocket.close(code=4004)
        return
    
    agent = active_agents[journey_id]
    
    try:
        while True:
            # Wait for client message
            data = await websocket.receive_json()
            
            # Route based on message type
            msg_type = data.get("type")
            
            if msg_type == "get_state":
                state = agent.get_journey_state()
                await websocket.send_json({
                    "type": "state_update",
                    "data": state
                })
            
            elif msg_type == "ping":
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.now().isoformat()
                })
            
            elif msg_type == "close":
                await websocket.close()
                break
            
    except Exception as e:
        await websocket.send_json({"error": str(e)})
        await websocket.close()


# ============= Health Check =============

@router.get("/health")
async def health_check():
    """
    Health check endpoint.
    """
    return {
        "status": "healthy",
        "active_journeys": len(active_agents),
        "timestamp": datetime.now().isoformat()
    }
