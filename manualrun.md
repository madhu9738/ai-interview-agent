livekit-server --dev
python voice_agent.py dev
uvicorn token_server:app --reload --port 8000
npm start


f anything still fails, the logs are here:

logs/livekit.log
logs/token_server.log
logs/voice_agent.log
logs/frontend.log