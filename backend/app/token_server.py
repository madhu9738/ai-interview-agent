import json
import os
import time
import uuid
from pathlib import Path

import jwt
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from groq import Groq
from pydantic import BaseModel

from .config import ROOT_DIR, load_app_config
from .evaluation_support import generate_evaluation_report, load_session_artifacts


config = load_app_config()
app = FastAPI()
CONVERSATION_DIR = ROOT_DIR / "logs" / "conversations"
TECHNICAL_AGENT_QUEUE_DIR = ROOT_DIR / "runtime" / "technical_agent_commands"
TECHNICAL_INTERVIEW_STATE_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_interview_state.json"
TECHNICAL_INTERVIEW_TEST_MODE_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_interview_test_mode.json"
PROCTORING_EVENTS_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_proctoring_events.json"
PROCTORING_STATE_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_proctoring_state.json"
CODING_EVALUATION_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_coding_evaluation.json"
DYNAMIC_CODING_PROMPT_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_dynamic_coding_prompt.json"
CODING_MUTED_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_coding_muted.json"
TECHNICAL_INTERVIEW_STAGE_ORDER = [
    "opening",
    "background",
    "technical_depth",
    "coding_intro",
    "coding_active",
    "coding_review",
    "post_coding_followup",
    "behavioral",
    "mandatory_handover",
    "closing",
]
groq_client = Groq(api_key=config.llm_provider_api_key) if config.llm_provider_api_key else None
INTERVIEW_TEST_MODE_ALLOWED = os.getenv("INTERVIEW_TEST_MODE_ENABLED", "true").lower() == "true"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class InterviewTestModeRequest(BaseModel):
    enabled: bool = False
    start_stage: str = ""
    end_stage: str = ""


def _default_test_mode() -> dict:
    return {
        "enabled": False,
        "start_stage": "",
        "end_stage": "",
        "label": "",
    }


def _normalize_test_stage(stage: str) -> str:
    value = (stage or "").strip()
    return value if value in TECHNICAL_INTERVIEW_STAGE_ORDER else ""


def _read_test_mode() -> dict:
    if not INTERVIEW_TEST_MODE_ALLOWED:
        return {
            **_default_test_mode(),
            "available": False,
        }
    if not TECHNICAL_INTERVIEW_TEST_MODE_PATH.exists():
        return {
            **_default_test_mode(),
            "available": True,
        }
    try:
        payload = json.loads(TECHNICAL_INTERVIEW_TEST_MODE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {
            **_default_test_mode(),
            "available": True,
        }

    start_stage = _normalize_test_stage(str(payload.get("start_stage", "")))
    end_stage = _normalize_test_stage(str(payload.get("end_stage", "")))
    enabled = bool(payload.get("enabled")) and bool(start_stage) and bool(end_stage)
    if enabled and TECHNICAL_INTERVIEW_STAGE_ORDER.index(end_stage) < TECHNICAL_INTERVIEW_STAGE_ORDER.index(start_stage):
        end_stage = start_stage

    return {
        "available": True,
        "enabled": enabled,
        "start_stage": start_stage,
        "end_stage": end_stage,
        "label": f"{start_stage} -> {end_stage}" if enabled else "",
    }


def _write_test_mode(payload: dict) -> dict:
    start_stage = _normalize_test_stage(str(payload.get("start_stage", "")))
    end_stage = _normalize_test_stage(str(payload.get("end_stage", "")))
    enabled = bool(payload.get("enabled")) and bool(start_stage) and bool(end_stage)
    if enabled and TECHNICAL_INTERVIEW_STAGE_ORDER.index(end_stage) < TECHNICAL_INTERVIEW_STAGE_ORDER.index(start_stage):
        end_stage = start_stage

    next_payload = {
        "enabled": enabled,
        "start_stage": start_stage,
        "end_stage": end_stage,
        "label": f"{start_stage} -> {end_stage}" if enabled else "",
    }
    TECHNICAL_INTERVIEW_TEST_MODE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TECHNICAL_INTERVIEW_TEST_MODE_PATH.write_text(json.dumps(next_payload), encoding="utf-8")
    return {
        "available": INTERVIEW_TEST_MODE_ALLOWED,
        **next_payload,
    }


@app.get("/health")
def health():
    return {"ok": True, "config_path": str(config.config_path)}


@app.get("/conversation/latest")
def latest_conversation():
    latest_file = _latest_conversation_file()
    if latest_file is None:
        return {"log_path": None, "entries": []}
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


@app.get("/interview/status")
def get_interview_status():
    if not TECHNICAL_INTERVIEW_STATE_PATH.exists():
        return {
            "available": False,
            "current_stage": "",
            "upcoming_stage": "",
            "coding_round_started": False,
            "coding_completed": False,
            "coding_review_completed": False,
            "post_coding_followup_completed": False,
            "mandatory_covered": 0,
            "mandatory_total": len(config.mandatory_questions),
            "mandatory_questions": config.mandatory_questions,
            "mandatory_handover_started": False,
            "behavioral_completed": False,
            "candidate_turns": 0,
            "stage_order": TECHNICAL_INTERVIEW_STAGE_ORDER,
            "test_mode": _read_test_mode(),
            "interview_type": config.interview_type,
        }

    try:
        payload = json.loads(TECHNICAL_INTERVIEW_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {
            "available": False,
            "error": "Unable to read technical interview state.",
            "stage_order": TECHNICAL_INTERVIEW_STAGE_ORDER,
            "test_mode": _read_test_mode(),
        }

    payload["available"] = True
    payload["stage_order"] = TECHNICAL_INTERVIEW_STAGE_ORDER
    payload.setdefault("mandatory_total", len(config.mandatory_questions))
    payload.setdefault("mandatory_questions", config.mandatory_questions)
    payload.setdefault("test_mode", _read_test_mode())
    payload["interview_type"] = config.interview_type
    return payload


@app.get("/interview/test-mode")
def get_interview_test_mode():
    return _read_test_mode()


@app.post("/interview/test-mode")
def set_interview_test_mode(payload: InterviewTestModeRequest):
    if not INTERVIEW_TEST_MODE_ALLOWED:
        return {"ok": False, "error": "Interview test mode is disabled."}
    return {"ok": True, "test_mode": _write_test_mode(payload.model_dump())}


@app.delete("/interview/test-mode")
def clear_interview_test_mode():
    if TECHNICAL_INTERVIEW_TEST_MODE_PATH.exists():
        TECHNICAL_INTERVIEW_TEST_MODE_PATH.unlink()
    return {"ok": True, "test_mode": _read_test_mode()}


@app.get("/interview/evaluation-artifacts")
def get_evaluation_artifacts():
    artifacts = load_session_artifacts()
    return {
        "ok": True,
        "artifacts": {
            "transcript_path": artifacts.transcript_path,
            "transcript_entries": artifacts.transcript_entries,
            "interview_status": artifacts.interview_status,
            "proctoring_events": artifacts.proctoring_events,
            "coding_evaluation": artifacts.coding_evaluation,
            "signal_summary": artifacts.signal_summary,
        },
    }


@app.post("/interview/evaluation-report")
def create_evaluation_report():
    try:
        report = generate_evaluation_report()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, **report}


class CodeEvaluationRequest(BaseModel):
    code: str
    language: str = "python"
    notes: str = ""
    test_input: str = ""
    expected_output: str = ""


class TranscriptMessageRequest(BaseModel):
    speaker: str = "Agent"
    message: str


class ProctoringEventRequest(BaseModel):
    event_type: str
    severity: str = "info"
    message: str
    metadata: dict | None = None


def _latest_conversation_file() -> Path | None:
    if not CONVERSATION_DIR.exists():
        return None

    conversation_files = sorted(
        CONVERSATION_DIR.glob("conversation-*.log"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not conversation_files:
        return None
    return conversation_files[0]


def _append_transcript_entry(speaker: str, message: str) -> Path:
    latest_file = _latest_conversation_file()
    if latest_file is None:
        CONVERSATION_DIR.mkdir(parents=True, exist_ok=True)
        latest_file = CONVERSATION_DIR / f"conversation-{time.strftime('%Y%m%d-%H%M%S')}.log"
        latest_file.write_text("", encoding="utf-8")

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with latest_file.open("a", encoding="utf-8") as log_file:
        log_file.write(f"[{timestamp}] {speaker}: {message}\n")
    return latest_file


def _read_proctoring_events() -> list[dict]:
    if not PROCTORING_EVENTS_PATH.exists():
        return []
    try:
        payload = json.loads(PROCTORING_EVENTS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    return payload if isinstance(payload, list) else []


def _write_proctoring_events(events: list[dict]) -> None:
    PROCTORING_EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROCTORING_EVENTS_PATH.write_text(json.dumps(events[-50:]), encoding="utf-8")


def _read_proctoring_state() -> dict:
    if not PROCTORING_STATE_PATH.exists():
        return {}
    try:
        payload = json.loads(PROCTORING_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_proctoring_state(payload: dict) -> None:
    PROCTORING_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROCTORING_STATE_PATH.write_text(json.dumps(payload), encoding="utf-8")


def _enqueue_technical_agent_message(speaker: str, message: str) -> Path:
    TECHNICAL_AGENT_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    command_path = TECHNICAL_AGENT_QUEUE_DIR / f"{int(time.time() * 1000)}-{uuid.uuid4().hex}.json"
    command_path.write_text(
        json.dumps(
            {
                "type": "speak_message",
                "speaker": speaker,
                "message": message,
                "created_at": time.time(),
            }
        ),
        encoding="utf-8",
    )
    return command_path


def _proctoring_prompt_for_event(event_type: str) -> str:
    prompts = {
        "candidate_missing": "Take your time. I can't see you clearly at the moment, so please come back on screen and then we can continue.",
        "multiple_faces": "Just a quick note: I'm seeing more than one person on screen right now. Please make sure only you remain in view, and then we'll continue.",
        "phone_detected": "A quick reminder before we continue: please keep phones away during the interview so we can stay focused on the discussion.",
        "tab_hidden": "I see that you have moved to a different window for the coding interview. We should be on the same page." if config.interview_type == "coding" else "No problem. When you're ready, please come back to the interview window so we can stay in sync.",
        "window_blur": "I see that you have moved to a different window for the coding interview. We should be on the same page." if config.interview_type == "coding" else "Let's stay with the interview for a moment. Once you're back here, we can continue.",
        "looking_away": "Take a second if you need it. When you're ready, let's stay focused on the interview and continue from there.",
    }
    return prompts.get(event_type, "")


@app.get("/proctoring/events")
def get_proctoring_events():
    return {"events": _read_proctoring_events()}


@app.post("/proctoring/events")
def create_proctoring_event(payload: ProctoringEventRequest):
    message = payload.message.strip()
    if not message:
        return {"ok": False, "error": "No proctoring message provided."}

    event = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "event_type": payload.event_type.strip() or "general",
        "severity": payload.severity.strip() or "info",
        "message": message,
        "metadata": payload.metadata or {},
    }
    events = _read_proctoring_events()
    events.append(event)
    _write_proctoring_events(events)

    event_type = event["event_type"]
    severity = event["severity"]
    state = _read_proctoring_state()
    last_prompt_at = float(state.get(f"last_prompt_at:{event_type}", 0.0))
    last_any_prompt_at = float(state.get("last_any_prompt_at", 0.0))
    now = time.time()

    should_prompt = False
    if severity == "warning":
        should_prompt = (now - last_prompt_at) > 18 and (now - last_any_prompt_at) > 12
    elif event_type in {"tab_hidden", "window_blur", "looking_away"}:
        repeat_count = int(state.get(f"repeat_count:{event_type}", 0)) + 1
        state[f"repeat_count:{event_type}"] = repeat_count
        if repeat_count >= 2 and (now - last_prompt_at) > 22 and (now - last_any_prompt_at) > 14:
            should_prompt = True
    else:
        state[f"repeat_count:{event_type}"] = int(state.get(f"repeat_count:{event_type}", 0))

    queued_message = ""
    if should_prompt:
        queued_message = _proctoring_prompt_for_event(event_type)
        if queued_message:
            _enqueue_technical_agent_message("Agent", queued_message)
            state[f"last_prompt_at:{event_type}"] = now
            state["last_any_prompt_at"] = now
            state[f"repeat_count:{event_type}"] = 0

    _write_proctoring_state(state)
    return {"ok": True, "event": event, "queued_message": queued_message}


@app.get("/interview/coding")
def get_coding_prompt():
    prompt_text = config.coding_test_text
    expected_output = "..."
    
    if DYNAMIC_CODING_PROMPT_PATH.exists():
        try:
            cached_data = json.loads(DYNAMIC_CODING_PROMPT_PATH.read_text(encoding="utf-8"))
            prompt_text = cached_data.get("problem_statement", prompt_text)
            expected_output = cached_data.get("expected_solution_code", expected_output)
            return {
                "enabled": bool(config.coding_test_text),
                "prompt": prompt_text,
                "language": "python",
                "default_test_input": "...",
                "default_expected_output": expected_output,
                "config_path": str(config.config_path),
            }
        except Exception:
            pass

    if groq_client and getattr(config, "resume_text", ""):
        try:
            response = groq_client.chat.completions.create(
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a senior technical interviewer. Create a brief coding interview problem loosely inspired by the candidate's core skills explicitly found in the resume. Keep the problem simple, centered on a core programming concept (e.g. arrays, strings, standard logic). Output ONLY valid JSON containing two keys: 'problem_statement' (string) and 'expected_solution_code' (string containing the preferred complete python code approach). Do not wrap the JSON in Markdown formatting."
                    },
                    {"role": "user", "content": f"Candidate Resume:\n{config.resume_text}"}
                ],
                model=config.llm_model,
                response_format={"type": "json_object"}
            )
            raw_content = response.choices[0].message.content.strip()
            if raw_content.startswith("```json"):
                raw_content = raw_content[7:].strip()
            if raw_content.endswith("```"):
                raw_content = raw_content[:-3].strip()
            data = json.loads(raw_content)
            prompt_text = data.get("problem_statement", prompt_text)
            expected_output = data.get("expected_solution_code", expected_output)
            
            # Write out to cache so Agent process uses identical prompt
            DYNAMIC_CODING_PROMPT_PATH.parent.mkdir(parents=True, exist_ok=True)
            DYNAMIC_CODING_PROMPT_PATH.write_text(json.dumps({
                "problem_statement": prompt_text,
                "expected_solution_code": expected_output
            }), encoding="utf-8")
        except Exception as e:
            print(f"Error parsing dynamic coding prompt JSON: {e}")

    return {
        "enabled": bool(config.coding_test_text),
        "prompt": prompt_text,
        "language": "python",
        "default_test_input": "...",
        "default_expected_output": expected_output,
        "config_path": str(config.config_path),
    }


@app.on_event("startup")
def precalculate_coding_prompt():
    # Clear stale mute flag from previous session
    if CODING_MUTED_PATH.exists():
        CODING_MUTED_PATH.unlink(missing_ok=True)
    get_coding_prompt()


@app.post("/interview/coding-start")
def coding_start():
    """Called when candidate clicks Start Coding — mutes the agent."""
    CODING_MUTED_PATH.parent.mkdir(parents=True, exist_ok=True)
    CODING_MUTED_PATH.write_text(json.dumps({"muted_at": time.time()}), encoding="utf-8")
    return {"ok": True, "muted": True}


@app.post("/interview/evaluate-code")
def evaluate_code(payload: CodeEvaluationRequest):
    code = payload.code.strip()
    if not code:
        return {
            "ok": False,
            "error": "No code provided.",
        }
    if not groq_client:
        return {
            "ok": False,
            "error": "LLM provider API key is not configured.",
        }

    coding_prompt = config.coding_test_text or "General coding interview problem."
    if DYNAMIC_CODING_PROMPT_PATH.exists():
        try:
            cached_data = json.loads(DYNAMIC_CODING_PROMPT_PATH.read_text(encoding="utf-8"))
            coding_prompt = cached_data.get("problem_statement", coding_prompt)
        except Exception:
            pass
    messages = [
        {
            "role": "system",
            "content": (
                "You are a senior technical interviewer reviewing a candidate's coding exercise.\n"
                "Evaluate the solution carefully and conservatively. Do not hallucinate runtime behavior.\n"
                "Provide a flowing, story-like narrative explaining the preferred coding approach and evaluating the candidate's code. "
                "Do NOT use an interrogation style or rigid structured sections (like 'Summary:', 'Strengths:', etc.). "
                "Focus on correctness, clarity, edge cases, complexity, and communication naturally within your narrative."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Coding exercise:\n{coding_prompt}\n\n"
                f"Candidate language: {payload.language}\n"
                f"Candidate notes: {payload.notes or 'none'}\n\n"
                f"Sample test input: {payload.test_input or 'not provided'}\n"
                f"Expected output: {payload.expected_output or 'not provided'}\n\n"
                f"Candidate code:\n```{payload.language}\n{code}\n```"
            ),
        },
    ]

    response = groq_client.chat.completions.create(
        messages=messages,
        model=config.llm_model,
    )
    evaluation = (response.choices[0].message.content or "").strip()
    follow_up_response = groq_client.chat.completions.create(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a senior technical interviewer.\n"
                    "Generate exactly three concise follow-up questions based on the candidate's code.\n"
                    "Focus on correctness, trade-offs, edge cases, or validation.\n"
                    "Return one question per line with no numbering."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Coding exercise:\n{coding_prompt}\n\n"
                    f"Candidate language: {payload.language}\n"
                    f"Candidate notes: {payload.notes or 'none'}\n"
                    f"Sample test input: {payload.test_input or 'not provided'}\n"
                    f"Expected output: {payload.expected_output or 'not provided'}\n\n"
                    f"Candidate code:\n```{payload.language}\n{code}\n```\n\n"
                    f"Review:\n{evaluation}"
                ),
            },
        ],
        model=config.llm_model,
    )
    follow_up_questions = [
        line.strip("- ").strip()
        for line in (follow_up_response.choices[0].message.content or "").splitlines()
        if line.strip()
    ][:3]
    discussion_message = (
        "Thanks, let's use your solution as the base. "
        + (
            follow_up_questions[0]
            if follow_up_questions
            else "Walk me through the reasoning behind your approach."
        )
    )
    coding_payload = {
        "generated_at": time.time(),
        "language": payload.language,
        "notes": payload.notes,
        "test_input": payload.test_input,
        "expected_output": payload.expected_output,
        "code": code,
        "evaluation": evaluation,
        "follow_up_questions": follow_up_questions,
        "discussion_message": discussion_message,
    }
    CODING_EVALUATION_PATH.parent.mkdir(parents=True, exist_ok=True)
    CODING_EVALUATION_PATH.write_text(json.dumps(coding_payload, indent=2), encoding="utf-8")
    # Clear mute flag — agent can now speak again for code review
    CODING_MUTED_PATH.unlink(missing_ok=True)
    return {
        "ok": True,
        "evaluation": evaluation,
        "language": payload.language,
        "follow_up_questions": follow_up_questions,
        "discussion_message": discussion_message,
        "stored_at": str(CODING_EVALUATION_PATH),
    }


@app.post("/interview/discuss-code")
def discuss_code(payload: TranscriptMessageRequest):
    message = payload.message.strip()
    if not message:
        return {"ok": False, "error": "No discussion message provided."}

    command_path = _enqueue_technical_agent_message(payload.speaker or "Agent", message)
    return {
        "ok": True,
        "queued": True,
        "queue_path": str(command_path),
        "message": message,
    }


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
