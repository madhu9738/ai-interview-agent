"""
Dhvani Event System
Manages proactive events and triggers throughout the journey.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Optional, Any
from enum import Enum


class EventTriggerType(Enum):
    """Types of event triggers."""
    TIME_BASED = "time_based"  # Trigger at specific elapsed time
    DISTANCE_BASED = "distance_based"  # Trigger at specific distance
    CONDITION_BASED = "condition_based"  # Trigger based on conditions
    MANUAL = "manual"  # Manually triggered


@dataclass
class ProactiveEvent:
    """Represents a proactive event in the journey."""
    event_id: str
    event_type: str  # "vehicle_check", "toll_alert", "lunch_suggestion", etc.
    trigger_type: EventTriggerType
    trigger_value: float  # minutes or km
    priority: int  # 1-10, higher = more important
    description: str
    event_data: dict = field(default_factory=dict)
    triggered: bool = False
    trigger_time: Optional[datetime] = None
    callback: Optional[Callable] = None


class DhvaniEventSystem:
    """Manages all events in the journey."""
    
    def __init__(self):
        self.events: list[ProactiveEvent] = []
        self.triggered_events: list[ProactiveEvent] = []
        self.event_queue: asyncio.Queue = asyncio.Queue()
        self._running = False
        
    def register_event(self, event: ProactiveEvent):
        """Register a proactive event."""
        self.events.append(event)
        self.events.sort(key=lambda e: e.trigger_value)
        
    def register_events_for_journey(self, journey_data: dict):
        """Register all events for a journey based on duration and distance."""
        total_distance = journey_data.get("total_distance_km", 350)
        
        # Vehicle inspection - 2 minutes after starting
        self.register_event(ProactiveEvent(
            event_id="vehicle_check_1",
            event_type="vehicle_check",
            trigger_type=EventTriggerType.TIME_BASED,
            trigger_value=2,  # minutes
            priority=9,
            description="Comprehensive vehicle health check",
            event_data={"thoroughness": "full"}
        ))
        
        # Toll detection - at 100km mark
        self.register_event(ProactiveEvent(
            event_id="toll_1",
            event_type="toll_alert",
            trigger_type=EventTriggerType.DISTANCE_BASED,
            trigger_value=100,  # km
            priority=7,
            description="Toll gate detected ahead",
            event_data={"toll_km": 100}
        ))
        
        # Lunch suggestion - at 50% of journey
        midpoint_km = total_distance * 0.5
        self.register_event(ProactiveEvent(
            event_id="lunch_1",
            event_type="lunch_suggestion",
            trigger_type=EventTriggerType.DISTANCE_BASED,
            trigger_value=midpoint_km,
            priority=6,
            description="Suggest lunch/charging stop at midpoint",
            event_data={"percentage": 50}
        ))
        
        # Weather alert - 70% into journey (simulated)
        self.register_event(ProactiveEvent(
            event_id="weather_1",
            event_type="weather_alert",
            trigger_type=EventTriggerType.DISTANCE_BASED,
            trigger_value=total_distance * 0.7,
            priority=8,
            description="Weather deterioration alert",
            event_data={"weather": "rain"}
        ))
        
        # Battery charging suggestion - at 75% mark
        self.register_event(ProactiveEvent(
            event_id="battery_charge_1",
            event_type="charging_suggestion",
            trigger_type=EventTriggerType.DISTANCE_BASED,
            trigger_value=total_distance * 0.75,
            priority=7,
            description="Suggest charging stop for final leg",
            event_data={"battery_threshold": 40}
        ))
        
        # Final leg warning - 90% into journey
        self.register_event(ProactiveEvent(
            event_id="final_leg_1",
            event_type="final_leg_alert",
            trigger_type=EventTriggerType.DISTANCE_BASED,
            trigger_value=total_distance * 0.9,
            priority=5,
            description="Alert about final leg of journey",
            event_data={"percentage": 90}
        ))
    
    def get_next_event(self, current_metric: float, metric_type: str = "time") -> Optional[ProactiveEvent]:
        """Get the next event based on current metric (time or distance)."""
        for event in self.events:
            if not event.triggered and event.trigger_type == EventTriggerType.TIME_BASED if metric_type == "time" else EventTriggerType.DISTANCE_BASED:
                if event.trigger_value <= current_metric:
                    return event
        return None
    
    def mark_event_triggered(self, event_id: str):
        """Mark an event as triggered."""
        for event in self.events:
            if event.event_id == event_id:
                event.triggered = True
                event.trigger_time = datetime.now()
                self.triggered_events.append(event)
                break
    
    def get_pending_events(self, current_metric: float, metric_type: str = "time", window: float = 5) -> list[ProactiveEvent]:
        """Get all pending events within a window of the current metric."""
        pending = []
        for event in self.events:
            if not event.triggered:
                if event.trigger_type == EventTriggerType.TIME_BASED and metric_type == "time":
                    if current_metric <= event.trigger_value <= current_metric + window:
                        pending.append(event)
                elif event.trigger_type == EventTriggerType.DISTANCE_BASED and metric_type == "distance":
                    if current_metric <= event.trigger_value <= current_metric + window:
                        pending.append(event)
        
        # Sort by priority (higher first) and then by trigger value
        pending.sort(key=lambda e: (-e.priority, e.trigger_value))
        return pending
    
    def get_triggered_events(self) -> list[ProactiveEvent]:
        """Get all triggered events."""
        return self.triggered_events
    
    def reset(self):
        """Reset all events."""
        self.events.clear()
        self.triggered_events.clear()


class DhvaniScenarioController:
    """Controls the demo scenario with realistic event timing."""
    
    def __init__(self, dhvani_agent, event_system: DhvaniEventSystem):
        self.agent = dhvani_agent
        self.event_system = event_system
        self.simulation_speed = 1.0  # 1x real time
        self.scenario_events: list[dict] = []
        self._build_demo_scenario()
        
    def _build_demo_scenario(self):
        """Build the complete demo scenario."""
        self.scenario_events = [
            {
                "time_minutes": 0,
                "action": "welcome",
                "description": "Family enters car, warm welcome"
            },
            {
                "time_minutes": 0.5,
                "action": "destination_inquiry",
                "description": "Ask where they're heading"
            },
            {
                "time_minutes": 1,
                "action": "wait_user_input",
                "description": "Wait for destination input (mock: Bangalore)"
            },
            {
                "time_minutes": 1.5,
                "action": "destination_confirmed",
                "description": "Confirm destination, turn on GPS and AC"
            },
            {
                "time_minutes": 2,
                "action": "vehicle_inspection",
                "description": "Perform quick vehicle inspection - find low tyre pressure"
            },
            {
                "time_minutes": 4,
                "action": "journey_progress",
                "description": "Simulate 40km traveled, update journey state"
            },
            {
                "time_minutes": 8,
                "action": "toll_detection",
                "description": "Detect toll at 100km, wallet balance check"
            },
            {
                "time_minutes": 10,
                "action": "wait_toll_decision",
                "description": "Wait for toll topup decision (mock: add topup)"
            },
            {
                "time_minutes": 12,
                "action": "journey_progress_2",
                "description": "Simulate reaching 175km, 50% of journey (half time)"
            },
            {
                "time_minutes": 14,
                "action": "lunch_suggestion",
                "description": "Suggest lunch stop with charging facilities"
            },
            {
                "time_minutes": 18,
                "action": "journey_progress_3",
                "description": "Simulate 260km traveled, 75% journey"
            },
            {
                "time_minutes": 20,
                "action": "weather_alert",
                "description": "Rain detected, enable defog mode"
            },
            {
                "time_minutes": 24,
                "action": "journey_progress_final",
                "description": "Approaching Bangalore - 90% journey complete"
            },
            {
                "time_minutes": 26,
                "action": "arrival_imminent",
                "description": "Prepare for arrival at destination"
            }
        ]
    
    async def run_scenario(self, speed_multiplier: float = 1.0) -> list[dict]:
        """Run the complete demo scenario."""
        self.simulation_speed = speed_multiplier
        results: list[dict] = []
        
        for scenario_event in self.scenario_events:
            await asyncio.sleep(scenario_event["time_minutes"] * 60 / self.simulation_speed)
            
            action = scenario_event["action"]
            
            try:
                if action == "welcome":
                    response = await self.agent.start_journey()
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "status": "success"
                    })
                
                elif action == "destination_inquiry":
                    # This is handled by the welcome response
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "status": "included_in_welcome"
                    })
                
                elif action == "wait_user_input":
                    # Mock: User says "Bangalore"
                    response = await self.agent.handle_destination_input("Bangalore")
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "destination": "Bangalore",
                        "status": "success"
                    })
                
                elif action == "destination_confirmed":
                    # Already handled in previous step
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "status": "already_handled"
                    })
                
                elif action == "vehicle_inspection":
                    response = await self.agent.trigger_vehicle_inspection()
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "issues": response.action_params.get("issues", []),
                        "status": "success"
                    })
                
                elif action == "journey_progress":
                    self.agent.context.journey_state.distance_traveled_km = 40
                    self.agent.context.journey_state.elapsed_minutes = 40
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "distance_traveled": 40,
                        "status": "success"
                    })
                
                elif action == "toll_detection":
                    response = await self.agent.handle_toll_detection(distance_to_toll=2)
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "toll_distance": 2,
                        "status": "success"
                    })
                
                elif action == "wait_toll_decision":
                    # Mock: User says yes to topup
                    response = await self.agent.handle_toll_topup(amount=200)
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "topup_amount": 200,
                        "status": "success"
                    })
                
                elif action == "journey_progress_2":
                    self.agent.context.journey_state.distance_traveled_km = 175
                    self.agent.context.journey_state.elapsed_minutes = 120
                    self.agent.context.journey_state.vehicle_state.battery_level = 60
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "distance_traveled": 175,
                        "battery_level": 60,
                        "status": "success"
                    })
                
                elif action == "lunch_suggestion":
                    response = await self.agent.suggest_lunch_stop()
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "status": "success"
                    })
                
                elif action == "journey_progress_3":
                    self.agent.context.journey_state.distance_traveled_km = 260
                    self.agent.context.journey_state.elapsed_minutes = 180
                    self.agent.context.journey_state.vehicle_state.battery_level = 45
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "distance_traveled": 260,
                        "battery_level": 45,
                        "status": "success"
                    })
                
                elif action == "weather_alert":
                    response = await self.agent.handle_weather_alert(weather_condition="rain")
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": response.text,
                        "weather": "rain",
                        "status": "success"
                    })
                
                elif action == "journey_progress_final":
                    self.agent.context.journey_state.distance_traveled_km = 315
                    self.agent.context.journey_state.elapsed_minutes = 220
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "distance_traveled": 315,
                        "status": "success"
                    })
                
                elif action == "arrival_imminent":
                    final_response = "We're just 35 kilometers away from Bangalore. Get ready for arrival. It has been wonderful traveling with your family. Safe arrival!"
                    self.agent.context.add_to_history("assistant", final_response)
                    results.append({
                        "time": scenario_event["time_minutes"],
                        "action": action,
                        "response": final_response,
                        "status": "success"
                    })
                
            except Exception as e:
                results.append({
                    "time": scenario_event["time_minutes"],
                    "action": action,
                    "error": str(e),
                    "status": "error"
                })
        
        return results
    
    def get_scenario_events(self) -> list[dict]:
        """Get all scenario events."""
        return self.scenario_events
    
    def get_event_timeline(self) -> dict:
        """Get a formatted timeline of events."""
        timeline = {
            "total_duration_minutes": max(e["time_minutes"] for e in self.scenario_events),
            "events": self.scenario_events,
            "summary": {
                "total_events": len(self.scenario_events),
                "vehicle_checks": len([e for e in self.scenario_events if "vehicle" in e["action"]]),
                "alerts": len([e for e in self.scenario_events if "alert" in e["action"]]),
                "suggestions": len([e for e in self.scenario_events if "suggestion" in e["action"]])
            }
        }
        return timeline
