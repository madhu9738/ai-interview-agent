"""
Dhvani - AI Driver Companion Agent
A comprehensive voice-based vehicle companion that proactively monitors the journey
and provides real-time suggestions and alerts.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Callable, Any
import random


class JourneyPhase(Enum):
    """Represents different phases of the journey."""
    WELCOME = "welcome"
    DESTINATION_INQUIRY = "destination_inquiry"
    DESTINATION_CONFIRMED = "destination_confirmed"
    VEHICLE_CHECK = "vehicle_check"
    VEHICLE_INSPECTION = "vehicle_inspection"
    EN_ROUTE = "en_route"
    TOLL_CHECK = "toll_check"
    LUNCH_SUGGESTION = "lunch_suggestion"
    WEATHER_ALERT = "weather_alert"
    CHARGING_SUGGESTION = "charging_suggestion"
    COMPLETED = "completed"


class VehicleStatus(Enum):
    """Vehicle health status indicators."""
    GOOD = "good"
    WARNING = "warning"
    ALERT = "alert"


@dataclass
class VehicleState:
    """Current vehicle state."""
    battery_level: int = 100
    tyre_pressure: dict = field(default_factory=lambda: {
        "front_left": 32, "front_right": 32,
        "rear_left": 32, "rear_right": 28  # Low pressure on rear right
    })
    temperature: int = 20  # Celsius
    door_status: dict = field(default_factory=lambda: {
        "driver": "closed", "passenger": "closed",
        "rear_left": "closed", "rear_right": "closed", "trunk": "closed"
    })
    ac_status: str = "off"
    defog_status: str = "off"
    issues: list[str] = field(default_factory=list)
    last_inspection_time: Optional[datetime] = None


@dataclass
class JourneyState:
    """Complete journey state."""
    journey_id: str
    phase: JourneyPhase = JourneyPhase.WELCOME
    start_time: datetime = field(default_factory=datetime.now)
    destination: Optional[str] = None
    origin: str = "Chennai"
    passengers: int = 4
    distance_traveled_km: float = 0.0
    total_distance_km: Optional[float] = None
    current_location: tuple[float, float] = (13.0827, 80.2707)  # Chennai coords
    destination_coords: Optional[tuple[float, float]] = None
    vehicle_state: VehicleState = field(default_factory=VehicleState)
    events_log: list[dict] = field(default_factory=list)
    toll_detected: bool = False
    toll_distance_km: float = 0.0
    toll_balance_checked: bool = False
    wallet_balance: float = 500.0  # ₹500 initial balance
    last_event_triggered: Optional[str] = None
    last_event_time: Optional[datetime] = None
    weather_condition: str = "clear"
    next_toll_km: float = 0.0
    elapsed_minutes: float = 0.0


@dataclass
class DhvaniResponse:
    """Response from Dhvani agent."""
    text: str
    action: Optional[str] = None
    action_params: dict = field(default_factory=dict)
    ui_update: dict = field(default_factory=dict)
    requires_user_input: bool = False


class DhvaniAgentContext:
    """Manages context and state for Dhvani agent."""
    
    def __init__(self, journey_id: str = None):
        self.journey_id = journey_id or f"journey_{datetime.now().timestamp()}"
        self.journey_state = JourneyState(journey_id=self.journey_id)
        self.conversation_history: list[dict] = []
        self.event_handlers: dict[str, list[Callable]] = {}
        self.scheduled_events: list[ScheduledEvent] = []
        self._event_loop_running = False
        
    async def emit_event(self, event_name: str, data: dict = None):
        """Emit an event and call all registered handlers."""
        data = data or {}
        if event_name in self.event_handlers:
            for handler in self.event_handlers[event_name]:
                await handler(data) if asyncio.iscoroutinefunction(handler) else handler(data)
                
    def on_event(self, event_name: str, handler: Callable):
        """Register a handler for an event."""
        if event_name not in self.event_handlers:
            self.event_handlers[event_name] = []
        self.event_handlers[event_name].append(handler)
        
    def add_to_history(self, role: str, content: str):
        """Add message to conversation history."""
        self.conversation_history.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        
    def schedule_event(self, event: ScheduledEvent):
        """Schedule an event to trigger at a specific time."""
        self.scheduled_events.append(event)
        

@dataclass
class ScheduledEvent:
    """An event scheduled to trigger at a specific time."""
    event_name: str
    trigger_time: datetime
    trigger_type: str  # "time" or "distance"
    trigger_value: float  # minutes or km
    event_data: dict = field(default_factory=dict)
    triggered: bool = False


class DhvaniPromptBuilder:
    """Builds system prompts and context for Dhvani agent."""
    
    BASE_SYSTEM_PROMPT = """You are Dhvani, an AI Driver Companion with deep integration to a vehicle's systems.
You are warm, proactive, and genuinely helpful. Your personality is:
- Professional but friendly and conversational
- Anticipatory - you think ahead about passenger needs
- Clear and concise - you avoid unnecessary jargon
- Safety-conscious - you prioritize driver and passenger safety
- Knowledgeable about vehicle operations and route planning

Your role is to:
1. Monitor vehicle health and alert about issues proactively
2. Suggest optimal stops based on battery, hunger, and journey context
3. Provide real-time navigation and traffic-aware suggestions
4. Handle emergencies and time-sensitive situations
5. Engage naturally without being intrusive

Always consider the context of who is traveling (family of 4 on vacation) and adjust your tone accordingly.
Be warm and welcoming. Make passengers feel safe and cared for."""
    
    @staticmethod
    def get_welcome_prompt(journey_state: JourneyState) -> str:
        """Generate welcome phase prompt."""
        return f"""The driver and family are just entering the vehicle. This is your first interaction.
Journey details:
- Passengers: {journey_state.passengers} (family vacation)
- Current location: {journey_state.origin}
- Vehicle condition: All systems nominal
- Battery level: {journey_state.vehicle_state.battery_level}%
- Time: {datetime.now().strftime('%I:%M %p')}

Generate a warm, welcoming greeting that makes the family feel the AI is their companion for this journey.
Ask them to settle in and prepare for a wonderful journey ahead."""
    
    @staticmethod
    def get_destination_prompt(journey_state: JourneyState) -> str:
        """Generate destination inquiry prompt."""
        return """Now that the family is settled, proactively ask where they're heading.
Frame this as if you're ready to help optimize their journey:
- Where they're going
- Estimated travel time you've calculated

Be warm and eager to help. Make it feel natural, not robotic."""
    
    @staticmethod
    def get_vehicle_check_prompt(journey_state: JourneyState) -> str:
        """Generate vehicle check prompt."""
        issues = ", ".join(journey_state.vehicle_state.issues) if journey_state.vehicle_state.issues else "none"
        return f"""A vehicle health check has just completed. Report findings professionally but conversationally.
Issues found: {issues}
Vehicle state: Battery {journey_state.vehicle_state.battery_level}%, AC ready to turn on
Temperature: {journey_state.vehicle_state.temperature}°C

If issues found, be calm and reassuring. Suggest next steps naturally."""
    
    @staticmethod
    def get_route_context(journey_state: JourneyState) -> str:
        """Build context about the route."""
        context = f"""Current Journey Context:
- Origin: {journey_state.origin}
- Destination: {journey_state.destination}
- Passengers: {journey_state.passengers} (family of 4)
- Total distance: {journey_state.total_distance_km} km
- Distance traveled: {journey_state.distance_traveled_km} km
- Battery level: {journey_state.vehicle_state.battery_level}%
- Elapsed time: {journey_state.elapsed_minutes:.1f} minutes
- Vehicle health: {'Critical' if journey_state.vehicle_state.issues else 'Good'}
- Wallet balance: ₹{journey_state.wallet_balance:.2f}"""
        return context
    
    @staticmethod
    def build_full_prompt(journey_state: JourneyState, system_additions: str = "") -> str:
        """Build complete system prompt with context."""
        full_prompt = DhvaniPromptBuilder.BASE_SYSTEM_PROMPT + "\n\n"
        full_prompt += DhvaniPromptBuilder.get_route_context(journey_state) + "\n"
        if system_additions:
            full_prompt += "\n" + system_additions
        return full_prompt


class DhvaniAgent:
    """Main Dhvani AI Driver Companion Agent."""
    
    def __init__(self, llm_client=None, tts_client=None):
        self.context = DhvaniAgentContext()
        self.llm_client = llm_client
        self.tts_client = tts_client
        self.prompt_builder = DhvaniPromptBuilder()
        self._initialize_event_handlers()
        
    def _initialize_event_handlers(self):
        """Initialize event handlers for different journey phases."""
        self.context.on_event("vehicle_check_complete", self._handle_vehicle_check_complete)
        self.context.on_event("destination_confirmed", self._handle_destination_confirmed)
        self.context.on_event("toll_detected", self._handle_toll_detected)
        self.context.on_event("lunch_time", self._handle_lunch_suggestion)
        self.context.on_event("weather_alert", self._handle_weather_alert)
        self.context.on_event("battery_low", self._handle_battery_low)
        
    async def start_journey(self) -> DhvaniResponse:
        """Start the journey with a warm welcome."""
        self.context.journey_state.phase = JourneyPhase.WELCOME
        self.context.journey_state.start_time = datetime.now()
        
        prompt = self.prompt_builder.get_welcome_prompt(self.context.journey_state)
        system_prompt = self.prompt_builder.build_full_prompt(
            self.context.journey_state,
            prompt
        )
        
        response_text = self._generate_response(
            "Family entering the vehicle to start journey",
            system_prompt
        )
        
        self.context.add_to_history("assistant", response_text)
        self.context.journey_state.phase = JourneyPhase.DESTINATION_INQUIRY
        
        return DhvaniResponse(
            text=response_text,
            action="speak",
            ui_update={"phase": "welcome", "message": "Welcome message sent"}
        )
    
    async def handle_destination_input(self, destination: str) -> DhvaniResponse:
        """Handle user providing destination."""
        self.context.journey_state.destination = destination
        self.context.journey_state.total_distance_km = self._calculate_distance(destination)
        self.context.journey_state.destination_coords = self._get_coordinates(destination)
        
        # Simulate GPS turning on
        response_text = f"Perfect! I'm setting up navigation to {destination}. Distance is approximately {self.context.journey_state.total_distance_km} km. "
        response_text += "Turning on GPS navigation now and adjusting AC for comfort.\n\n"
        
        self.context.add_to_history("user", destination)
        self.context.add_to_history("assistant", response_text)
        self.context.journey_state.phase = JourneyPhase.DESTINATION_CONFIRMED
        self.context.journey_state.vehicle_state.ac_status = "on"
        
        return DhvaniResponse(
            text=response_text,
            action="gps_navigation",
            action_params={"destination": destination, "distance_km": self.context.journey_state.total_distance_km},
            ui_update={"phase": "navigation", "destination": destination, "ac_status": "on"}
        )
    
    async def trigger_vehicle_inspection(self) -> DhvaniResponse:
        """Trigger comprehensive vehicle inspection."""
        self.context.journey_state.phase = JourneyPhase.VEHICLE_INSPECTION
        
        # Simulate vehicle check
        response_text = "Since we're starting a long journey, let me do a quick vehicle health check. This will take just a moment...\n\n"
        
        # Simulate issues found
        self.context.journey_state.vehicle_state.issues = ["Low tyre pressure on rear right tyre"]
        self.context.journey_state.vehicle_state.last_inspection_time = datetime.now()
        
        response_text += "Vehicle check complete. I found low tyre pressure on the rear right tyre. "
        response_text += "Good news - there's a tyre service station about 8 km ahead on our route. "
        response_text += "Shall we make a quick stop to get that fixed? It's better to address it now for a safer journey."
        
        self.context.add_to_history("assistant", response_text)
        
        await self.context.emit_event("vehicle_check_complete", {
            "issues": self.context.journey_state.vehicle_state.issues
        })
        
        self.context.journey_state.phase = JourneyPhase.EN_ROUTE
        
        return DhvaniResponse(
            text=response_text,
            action="vehicle_check",
            action_params={"issues": self.context.journey_state.vehicle_state.issues},
            ui_update={
                "phase": "vehicle_check",
                "vehicle_issues": self.context.journey_state.vehicle_state.issues,
                "tyre_pressure": self.context.journey_state.vehicle_state.tyre_pressure
            },
            requires_user_input=True
        )
    
    async def handle_toll_detection(self, distance_to_toll: float = 2.0) -> DhvaniResponse:
        """Handle toll detection on the route."""
        self.context.journey_state.phase = JourneyPhase.TOLL_CHECK
        self.context.journey_state.toll_detected = True
        self.context.journey_state.toll_distance_km = distance_to_toll
        
        response_text = f"Alert: There's a toll gate ahead, approximately {distance_to_toll} km from here. "
        
        # Check wallet balance
        if self.context.journey_state.wallet_balance < 100:
            response_text += f"I notice your toll wallet balance is low (₹{self.context.journey_state.wallet_balance:.2f}). "
            response_text += "Would you like me to add a topup? I can transfer funds from your linked account."
            self.context.journey_state.phase = JourneyPhase.TOLL_CHECK
        else:
            response_text += f"Your toll wallet has sufficient balance (₹{self.context.journey_state.wallet_balance:.2f})."
        
        self.context.add_to_history("assistant", response_text)
        
        return DhvaniResponse(
            text=response_text,
            action="toll_check",
            action_params={
                "distance_km": distance_to_toll,
                "wallet_balance": self.context.journey_state.wallet_balance
            },
            ui_update={
                "phase": "toll_alert",
                "toll_distance": distance_to_toll,
                "wallet_balance": self.context.journey_state.wallet_balance
            },
            requires_user_input=True
        )
    
    async def handle_toll_topup(self, amount: float) -> DhvaniResponse:
        """Handle toll wallet topup."""
        self.context.journey_state.wallet_balance += amount
        
        response_text = f"Perfect! I've added ₹{amount:.2f} to your toll wallet. "
        response_text += f"Your new balance is ₹{self.context.journey_state.wallet_balance:.2f}. "
        response_text += "We're all set for the toll gate. Safe travels!"
        
        self.context.add_to_history("assistant", response_text)
        
        return DhvaniResponse(
            text=response_text,
            action="toll_topup",
            action_params={"amount": amount},
            ui_update={
                "phase": "en_route",
                "wallet_balance": self.context.journey_state.wallet_balance,
                "message": "Toll wallet updated"
            }
        )
    
    async def suggest_lunch_stop(self) -> DhvaniResponse:
        """Proactively suggest lunch stop."""
        self.context.journey_state.phase = JourneyPhase.LUNCH_SUGGESTION
        
        progress_percent = (self.context.journey_state.distance_traveled_km / 
                          self.context.journey_state.total_distance_km * 100) if self.context.journey_state.total_distance_km else 0
        
        response_text = f"We've been traveling for {self.context.journey_state.elapsed_minutes:.0f} minutes and covered about {progress_percent:.0f}% of the journey. "
        response_text += f"Battery level is at {self.context.journey_state.vehicle_state.battery_level}%. "
        response_text += "\n\nI have some great restaurant recommendations ahead with EV charging facilities:\n"
        response_text += "1. **Grand Hotel Restaurant** - 5km ahead, 5-star rating, charging available\n"
        response_text += "2. **Highway Delight** - 8km ahead, great for families, fast charging\n"
        response_text += "3. **Green Valley Resort** - 12km ahead, premium dining, super-charging\n\n"
        response_text += "These stops also give us a chance to charge the battery to about 80% for the remaining journey. Which one interests you?"
        
        self.context.add_to_history("assistant", response_text)
        
        return DhvaniResponse(
            text=response_text,
            action="lunch_suggestion",
            ui_update={
                "phase": "lunch_break",
                "restaurants": [
                    {"name": "Grand Hotel Restaurant", "distance": 5, "charging": "available"},
                    {"name": "Highway Delight", "distance": 8, "charging": "fast"},
                    {"name": "Green Valley Resort", "distance": 12, "charging": "super"}
                ],
                "battery_level": self.context.journey_state.vehicle_state.battery_level
            },
            requires_user_input=True
        )
    
    async def handle_weather_alert(self, weather_condition: str) -> DhvaniResponse:
        """Handle weather alerts and safety measures."""
        self.context.journey_state.weather_condition = weather_condition
        self.context.journey_state.phase = JourneyPhase.WEATHER_ALERT
        
        if weather_condition == "rain":
            response_text = "I'm detecting rainfall ahead. Activating vehicle defog mode to maintain visibility. "
            response_text += "Please note the road might be slippery - I recommend reducing speed and maintaining extra distance from other vehicles. "
            response_text += "I'll monitor conditions and alert you to any hazards."
            
            self.context.journey_state.vehicle_state.defog_status = "on"
            action = "enable_defog"
        elif weather_condition == "fog":
            response_text = "Heavy fog detected. Activating headlights and defog mode. Visibility is reduced. "
            response_text += "Please proceed with caution and maintain safe distance from vehicles ahead."
            self.context.journey_state.vehicle_state.defog_status = "on"
            action = "enable_defog"
        elif weather_condition == "storm":
            response_text = "Severe weather alert! Storm approaching. I recommend finding shelter or slowing down significantly. "
            response_text += "I'm enabling all safety systems. Please be extra cautious."
            action = "severe_weather"
        else:
            response_text = f"Weather condition: {weather_condition}. Drive safely!"
            action = "weather_update"
        
        self.context.add_to_history("assistant", response_text)
        
        return DhvaniResponse(
            text=response_text,
            action=action,
            ui_update={
                "phase": "weather_alert",
                "weather_condition": weather_condition,
                "defog_status": self.context.journey_state.vehicle_state.defog_status
            }
        )
    
    def _generate_response(self, user_input: str, system_prompt: str) -> str:
        """Generate response using LLM (mock if no client provided)."""
        if not self.llm_client:
            # Mock response generation for testing
            return self._mock_generate_response(user_input, system_prompt)
        
        # Use actual LLM client
        try:
            response = self.llm_client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_input}
                ],
                temperature=0.7,
                max_tokens=500
            )
            return response.choices[0].message.content
        except Exception as e:
            return self._mock_generate_response(user_input, system_prompt)
    
    def _mock_generate_response(self, user_input: str, system_prompt: str) -> str:
        """Generate mock response for testing."""
        if "welcome" in user_input.lower():
            return "Welcome to your journey! I'm Dhvani, your AI driver companion. We have a wonderful trip ahead with your family. Let me help make sure everything is perfect for your vacation. Shall we get started?"
        elif "destination" in user_input.lower():
            return "Perfect! I'm ready to help you reach Bangalore safely and comfortably. I'll optimize the route for traffic, find the best rest stops, and keep you informed throughout the journey."
        return "I'm ready to assist you on this journey. Just let me know what you need."
    
    def _calculate_distance(self, destination: str) -> float:
        """Calculate distance to destination (mock)."""
        # Mock: Chennai to Bangalore is approximately 350km
        distances = {
            "bangalore": 350,
            "mysore": 420,
            "tirupati": 140,
            "hyderabad": 580,
        }
        return distances.get(destination.lower(), 300)
    
    def _get_coordinates(self, destination: str) -> tuple[float, float]:
        """Get coordinates for destination (mock)."""
        coords = {
            "bangalore": (12.9716, 77.5946),
            "mysore": (12.2958, 76.6394),
            "tirupati": (13.1886, 79.8260),
            "hyderabad": (17.3850, 78.4867),
        }
        return coords.get(destination.lower(), (12.9716, 77.5946))
    
    async def _handle_vehicle_check_complete(self, data: dict):
        """Handle vehicle check completion."""
        pass
    
    async def _handle_destination_confirmed(self, data: dict):
        """Handle destination confirmation."""
        pass
    
    async def _handle_toll_detected(self, data: dict):
        """Handle toll detection."""
        pass
    
    async def _handle_lunch_suggestion(self, data: dict):
        """Handle lunch suggestion."""
        pass
    
    async def _handle_weather_alert(self, data: dict):
        """Handle weather alert."""
        pass
    
    async def _handle_battery_low(self, data: dict):
        """Handle low battery alert."""
        pass
    
    def get_journey_state(self) -> dict:
        """Get current journey state as dictionary."""
        return {
            "journey_id": self.context.journey_state.journey_id,
            "phase": self.context.journey_state.phase.value,
            "destination": self.context.journey_state.destination,
            "distance_traveled_km": self.context.journey_state.distance_traveled_km,
            "total_distance_km": self.context.journey_state.total_distance_km,
            "vehicle_state": asdict(self.context.journey_state.vehicle_state),
            "wallet_balance": self.context.journey_state.wallet_balance,
            "battery_level": self.context.journey_state.vehicle_state.battery_level,
            "elapsed_minutes": self.context.journey_state.elapsed_minutes,
            "weather_condition": self.context.journey_state.weather_condition,
        }
