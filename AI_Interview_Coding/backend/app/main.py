"""
Main FastAPI Application
Combines the interview platform with Dhvani AI Driver Companion
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Import the existing app from token_server
from .token_server import app as token_app

# Import Dhvani integration
from .dhvani_integration import setup_dhvani

# Create or use the existing app
app = token_app

# Setup Dhvani routes and integration
setup_dhvani(app)

# Make sure CORS is configured
if not any(isinstance(m, CORSMiddleware) for m in app.user_middleware):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint showing available services."""
    return {
        "message": "AI Interview Platform with Dhvani AI Driver Companion",
        "services": {
            "interviews": "/api/interviews/",
            "dhvani": "/api/dhvani/",
            "voice": "/api/voice/",
            "health": "/health"
        },
        "documentation": "/docs"
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "services": {
            "interviews": "available",
            "dhvani": "available",
            "voice": "available"
        }
    }

# Export app for Uvicorn
__all__ = ["app"]
