"""
Dhvani Integration Module
Integrates Dhvani Agent with FastAPI application
"""

import asyncio
from fastapi import FastAPI
from contextlib import asynccontextmanager

from .dhvani_routes import router as dhvani_router


# Startup and shutdown handlers
@asynccontextmanager
async def dhvani_lifespan(app: FastAPI):
    """Manage Dhvani agent lifecycle."""
    print("🚀 Dhvani AI Driver Companion initialized")
    yield
    print("🛑 Dhvani AI Driver Companion shutdown")


def register_dhvani_routes(app: FastAPI):
    """Register Dhvani routes with the FastAPI application."""
    
    # Include the Dhvani router
    app.include_router(dhvani_router)
    
    print("✅ Dhvani routes registered successfully")


def setup_dhvani(app: FastAPI):
    """Complete Dhvani setup - call this from your main FastAPI app."""
    
    # Register routes
    register_dhvani_routes(app)
    
    # Add CORS if needed for frontend
    from fastapi.middleware.cors import CORSMiddleware
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    print("✅ Dhvani integration complete")
