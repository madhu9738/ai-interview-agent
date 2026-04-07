# AI Interview Voice Agent

## Structure

- `backend/`: Python backend, config, prompts, and voice agent runtime
- `frontend/`: React frontend

## Backend

Install backend dependencies:

```bash
pip install -r backend/requirements.txt
```

Run the token server:

```bash
uvicorn backend.app.token_server:app --reload --host 0.0.0.0 --port 8000
```

Run the voice agent:

```bash
python -m backend.app.voice_agent
```

## Frontend

```bash
cd frontend
npm install
npm start
```

## Start Everything

```bash
chmod +x start_all.sh stop_all.sh
./start_all.sh
```

This starts:

- `livekit-server --dev`
- `uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000`
- `python -m backend.app.voice_agent`
- `npm start` in `frontend/`

If port `3000` is already in use, `start_all.sh` automatically selects the next free frontend port and prints the URL.

To stop everything from another terminal:

```bash
./stop_all.sh
```

## Start Technical Interview Mode

```bash
chmod +x start_technical_interview.sh
./start_technical_interview.sh
```

This starts:

- `livekit-server --dev`
- `uvicorn backend.app.token_server:app --host 0.0.0.0 --port 8000` with `backend/config/technical_interview.json`
- `python -m backend.app.technical_interview_agent`
- `npm start` in `frontend` with technical interview UI labels enabled

You can still stop everything with:

```bash
./stop_all.sh
```

## Audit Technical Interview Status

To verify that the technical interview status is changing live during a session:

```bash
python3 backend/scripts/audit_interview_status.py --duration 45
```

This checks both:

- `http://localhost:8000/interview/status`
- `runtime/technical_interview_state.json`

Exit codes:

- `0`: status changed during the audit window
- `1`: no changes were observed
- `2`: endpoint/runtime file could not be read correctly

## Configuration

- secrets and environment overrides go in `.env`
- a sample template is in `.env.example`
- agent/runtime settings live in `backend/config/agent.json`
- the editable prompt lives in `backend/prompts/general_conversation.txt`
- technical interview settings live in `backend/config/technical_interview.json`
- the technical interview persona lives in `backend/prompts/technical_interview.txt`

To create a specialized agent later:

1. Copy `backend/config/agent.json` to a new config file
2. Create a new prompt file in `backend/prompts/`
3. Point `prompt_path` to that file
4. Start the backend with `AGENT_CONFIG_PATH=backend/config/your-agent.json`
