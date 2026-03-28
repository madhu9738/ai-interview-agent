import time
from pathlib import Path

import jwt
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import ROOT_DIR, load_app_config


config = load_app_config()
app = FastAPI()
CONVERSATION_DIR = ROOT_DIR / "logs" / "conversations"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True, "config_path": str(config.config_path)}


@app.get("/conversation/latest")
def latest_conversation():
    if not CONVERSATION_DIR.exists():
        return {"log_path": None, "entries": []}

    conversation_files = sorted(
        CONVERSATION_DIR.glob("conversation-*.log"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not conversation_files:
        return {"log_path": None, "entries": []}

    latest_file = conversation_files[0]
    entries = []
    for raw_line in latest_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            timestamp_end = line.index("]")
            speaker_start = timestamp_end + 2
            speaker_end = line.index(":", speaker_start)
            entries.append(
                {
                    "timestamp": line[1:timestamp_end],
                    "speaker": line[speaker_start:speaker_end],
                    "message": line[speaker_end + 2 :],
                }
            )
        except ValueError:
            entries.append(
                {
                    "timestamp": "",
                    "speaker": "System",
                    "message": line,
                }
            )

    return {"log_path": str(latest_file), "entries": entries}


@app.get("/get-token")
def get_token(identity: str | None = None, room: str | None = None):
    participant_identity = identity or config.candidate_identity
    room_name = room or config.room_name
    now = int(time.time())

    payload = {
        "iss": config.livekit_api_key,
        "sub": participant_identity,
        "iat": now,
        "exp": now + 3600,
        "video": {
            "roomJoin": True,
            "room": room_name,
        },
    }
    token = jwt.encode(payload, config.livekit_api_secret, algorithm="HS256")

    return {
        "token": token,
        "livekit_url": config.livekit_url,
        "room": room_name,
        "identity": participant_identity,
    }
