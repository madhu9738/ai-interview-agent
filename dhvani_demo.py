"""
Dhvani Demo Script
Demonstrates the complete AI Driver Companion experience
"""

import asyncio
import json
from datetime import datetime
from backend.app.dhvani_agent import DhvaniAgent, JourneyPhase
from backend.app.dhvani_event_system import DhvaniEventSystem, DhvaniScenarioController


class DhvaniDemo:
    """Orchestrates a complete Dhvani demo experience."""
    
    def __init__(self):
        self.agent = DhvaniAgent()
        self.event_system = DhvaniEventSystem()
        self.controller = DhvaniScenarioController(self.agent, self.event_system)
        self.demo_results = []
        
    def print_header(self, text: str):
        """Print formatted header."""
        print("\n" + "="*70)
        print(f"  {text}")
        print("="*70 + "\n")
    
    def print_response(self, role: str, text: str):
        """Print formatted response."""
        icon = {
            "dhvani": "🤖",
            "system": "⚙️",
            "event": "📢",
            "user": "👤"
        }.get(role, "➜")
        
        print(f"{icon} {role.upper()}: {text}\n")
    
    async def demo_phase_1_welcome(self):
        """Phase 1: Welcome and destination inquiry."""
        self.print_header("PHASE 1: WELCOME & DESTINATION INQUIRY")
        print("📍 Scenario: Family of 4 entering the car for a vacation trip")
        print("📍 Origin: Chennai")
        print("📍 Destination: Bangalore (350 km)")
        print("📍 Vehicle: Electric Vehicle (100% battery)")
        
        await asyncio.sleep(2)
        
        # Start journey
        response = await self.agent.start_journey()
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "welcome",
            "action": "warm_welcome",
            "response": response.text
        })
        
        await asyncio.sleep(3)
        
        # Simulate destination input
        print("👤 USER: We're heading to Bangalore for our family vacation!")
        await asyncio.sleep(1)
        
        response = await self.agent.handle_destination_input("Bangalore")
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "destination_confirmed",
            "action": "gps_navigation",
            "response": response.text,
            "ui_update": response.ui_update
        })
    
    async def demo_phase_2_vehicle_check(self):
        """Phase 2: Vehicle inspection."""
        self.print_header("PHASE 2: VEHICLE INSPECTION")
        print("📍 Action: Performing comprehensive vehicle health check")
        print("⏱️ Time: 2 minutes into journey")
        
        await asyncio.sleep(3)
        
        response = await self.agent.trigger_vehicle_inspection()
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "vehicle_check",
            "action": "inspection_complete",
            "issues": response.action_params.get("issues", []),
            "response": response.text
        })
        
        print("⚠️ ISSUE DETECTED: Low tyre pressure on rear right tyre")
        print("💡 SUGGESTION: Service station 8 km ahead on route")
    
    async def demo_phase_3_toll_handling(self):
        """Phase 3: Toll detection and handling."""
        self.print_header("PHASE 3: TOLL DETECTION & WALLET MANAGEMENT")
        print("📍 Progress: 100 km traveled (28% of journey)")
        print("⏱️ Time: 60 minutes elapsed")
        print("📍 Event: Toll gate detected 2 km ahead")
        
        await asyncio.sleep(3)
        
        response = await self.agent.handle_toll_detection(distance_to_toll=2.0)
        self.print_response("dhvani", response.text)
        
        print("💳 CURRENT WALLET BALANCE: ₹500")
        print("⚠️ TOLL CHARGE: ~₹100")
        
        await asyncio.sleep(2)
        print("\n👤 USER: Sure, let's add some more balance to the wallet")
        
        await asyncio.sleep(1)
        response = await self.agent.handle_toll_topup(amount=200)
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "toll_handling",
            "action": "topup_completed",
            "amount": 200,
            "response": response.text
        })
    
    async def demo_phase_4_lunch_suggestion(self):
        """Phase 4: Lunch and charging suggestions."""
        self.print_header("PHASE 4: LUNCH & CHARGING SUGGESTIONS")
        print("📍 Progress: 175 km traveled (50% of journey)")
        print("⏱️ Time: 120 minutes elapsed")
        print("🔋 Battery Level: 60%")
        print("😊 Observation: Family has been traveling for 2 hours")
        
        await asyncio.sleep(3)
        
        response = await self.agent.suggest_lunch_stop()
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "lunch_suggestion",
            "action": "recommendations",
            "response": response.text
        })
        
        await asyncio.sleep(2)
        print("👤 USER: The Grand Hotel Restaurant sounds good!")
        
        await asyncio.sleep(1)
        response_text = "Perfect! Navigating to Grand Hotel Restaurant. We'll be there in 15 minutes. I've initiated charging as well. Enjoy your meal!"
        self.print_response("dhvani", response_text)
        self.demo_results.append({
            "phase": "restaurant_selected",
            "restaurant": "Grand Hotel Restaurant",
            "response": response_text
        })
    
    async def demo_phase_5_weather_alert(self):
        """Phase 5: Weather monitoring and safety measures."""
        self.print_header("PHASE 5: WEATHER ALERT & SAFETY MEASURES")
        print("📍 Progress: 260 km traveled (74% of journey)")
        print("⏱️ Time: 180 minutes elapsed")
        print("🔋 Battery Level: 45% (charged at restaurant)")
        print("🌧️ Alert: Rain detected ahead")
        
        await asyncio.sleep(3)
        
        response = await self.agent.handle_weather_alert("rain")
        self.print_response("dhvani", response.text)
        self.demo_results.append({
            "phase": "weather_alert",
            "weather": "rain",
            "action": "enable_defog_safety",
            "response": response.text
        })
        
        print("\n⚙️ SYSTEM: Defog mode ENABLED")
        print("⚙️ SYSTEM: Headlights ACTIVATED")
        print("⚙️ SYSTEM: Hazard warning ACTIVE")
    
    async def demo_phase_6_arrival(self):
        """Phase 6: Arrival at destination."""
        self.print_header("PHASE 6: ARRIVAL AT DESTINATION")
        print("📍 Progress: 315 km traveled (90% of journey)")
        print("⏱️ Time: 220 minutes elapsed (3.7 hours)")
        print("🔋 Battery Level: 38%")
        print("📍 Approaching Bangalore...")
        
        await asyncio.sleep(3)
        
        final_response = "We're approaching Bangalore! Just 35 kilometers to go. It has been wonderful traveling with your family. I hope you had a safe and comfortable journey. Safe arrival!"
        self.print_response("dhvani", final_response)
        
        self.demo_results.append({
            "phase": "arrival",
            "action": "journey_complete",
            "response": final_response
        })
    
    async def run_full_demo(self):
        """Run the complete demo scenario."""
        self.print_header("🚗 DHVANI - AI DRIVER COMPANION DEMO")
        print("Demonstrating: AI-powered voice companion for EV road trips")
        print("Family: 4 members traveling from Chennai to Bangalore")
        print("Distance: 350 km | Duration: ~4 hours | Vehicle: EV")
        
        await asyncio.sleep(3)
        
        try:
            # Execute all phases
            await self.demo_phase_1_welcome()
            await asyncio.sleep(2)
            
            await self.demo_phase_2_vehicle_check()
            await asyncio.sleep(2)
            
            # Simulate journey progress
            self.print_header("⏳ SIMULATING JOURNEY PROGRESS")
            self.agent.context.journey_state.distance_traveled_km = 100
            self.agent.context.journey_state.elapsed_minutes = 60
            print("✓ Traveled 100 km | 60 minutes elapsed | Battery: 80%")
            
            await asyncio.sleep(2)
            
            await self.demo_phase_3_toll_handling()
            await asyncio.sleep(2)
            
            # Simulate more journey progress
            self.print_header("⏳ SIMULATING JOURNEY PROGRESS")
            self.agent.context.journey_state.distance_traveled_km = 175
            self.agent.context.journey_state.elapsed_minutes = 120
            self.agent.context.journey_state.vehicle_state.battery_level = 60
            print("✓ Traveled 175 km | 120 minutes elapsed | Battery: 60%")
            
            await asyncio.sleep(2)
            
            await self.demo_phase_4_lunch_suggestion()
            await asyncio.sleep(2)
            
            # Simulate journey after lunch
            self.print_header("⏳ SIMULATING POST-LUNCH JOURNEY")
            self.agent.context.journey_state.distance_traveled_km = 260
            self.agent.context.journey_state.elapsed_minutes = 180
            self.agent.context.journey_state.vehicle_state.battery_level = 45
            print("✓ Traveled 260 km | 180 minutes elapsed | Battery: 45%")
            
            await asyncio.sleep(2)
            
            await self.demo_phase_5_weather_alert()
            await asyncio.sleep(2)
            
            # Simulate final journey
            self.print_header("⏳ SIMULATING FINAL JOURNEY LEG")
            self.agent.context.journey_state.distance_traveled_km = 315
            self.agent.context.journey_state.elapsed_minutes = 220
            self.agent.context.journey_state.vehicle_state.battery_level = 38
            print("✓ Traveled 315 km | 220 minutes elapsed | Battery: 38%")
            
            await asyncio.sleep(2)
            
            await self.demo_phase_6_arrival()
            
        except Exception as e:
            print(f"❌ Error during demo: {e}")
            import traceback
            traceback.print_exc()
    
    def print_summary(self):
        """Print demo summary."""
        self.print_header("📊 DEMO SUMMARY")
        
        print(f"Journey ID: {self.agent.context.journey_id}")
        print(f"Total Interactions: {len(self.agent.context.conversation_history)}")
        print(f"Journey Phases: {len(self.demo_results)}")
        
        print("\n📋 Events Triggered:")
        for i, result in enumerate(self.demo_results, 1):
            icon = "✓"
            phase = result.get("phase", "unknown").replace("_", " ").upper()
            action = result.get("action", "unknown").replace("_", " ").upper()
            print(f"  {i}. {icon} {phase} - {action}")
        
        print("\n📊 Final Journey State:")
        state = self.agent.get_journey_state()
        print(f"  Destination: {state['destination']}")
        print(f"  Distance Traveled: {state['distance_traveled_km']:.1f} km")
        print(f"  Total Distance: {state['total_distance_km']:.1f} km")
        print(f"  Progress: {(state['distance_traveled_km']/state['total_distance_km']*100):.1f}%")
        print(f"  Battery Level: {state['battery_level']}%")
        print(f"  Wallet Balance: ₹{state['wallet_balance']:.2f}")
        print(f"  Elapsed Time: {state['elapsed_minutes']:.0f} minutes")
        
        print("\n✅ Demo completed successfully!")


async def main():
    """Run the demo."""
    demo = DhvaniDemo()
    await demo.run_full_demo()
    demo.print_summary()


if __name__ == "__main__":
    asyncio.run(main())
