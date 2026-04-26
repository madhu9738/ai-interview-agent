import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import jwt
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from groq import Groq
from pydantic import BaseModel

from .config import LIVEKIT_ROOM_SESSION_PATH, ROOT_DIR, load_app_config, read_session_livekit_room
from .evaluation_support import generate_evaluation_report, load_session_artifacts
from .interview_session_support import (
    RuntimePaths,
    bulk_create_sessions,
    create_session_record,
    is_valid_session_id,
    load_manifest,
    resolve_runtime_paths,
    session_join_allowed,
)


config = load_app_config()
app = FastAPI()
CONVERSATION_DIR = ROOT_DIR / "logs" / "conversations"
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
INTERVIEW_AGENT_AUTOSTART_ENABLED = os.getenv("INTERVIEW_AGENT_AUTOSTART_ENABLED", "false").lower() == "true"
INTERVIEW_AGENT_AUTOSTART_ALLOW_PANEL = os.getenv("INTERVIEW_AGENT_AUTOSTART_ALLOW_PANEL", "false").lower() == "true"


def _agent_proc_record_path(paths: RuntimePaths) -> Path:
    return paths.workspace / "agent_process.json"


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _read_agent_process_record(paths: RuntimePaths) -> dict:
    record_path = _agent_proc_record_path(paths)
    if not record_path.exists():
        return {"available": False}
    try:
        payload = json.loads(record_path.read_text(encoding="utf-8"))
    except Exception:
        return {"available": False}
    pid = int(payload.get("pid", 0) or 0)
    payload["available"] = True
    payload["running"] = _is_pid_running(pid) if pid else False
    return payload


def _write_agent_process_record(paths: RuntimePaths, payload: dict) -> None:
    record_path = _agent_proc_record_path(paths)
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _start_session_agent_process(paths: RuntimePaths) -> dict:
    existing = _read_agent_process_record(paths)
    if existing.get("running"):
        return {"ok": True, "already_running": True, **existing}

    python_exe = sys.executable or "python3"
    env = os.environ.copy()
    env["INTERVIEW_SESSION_ID"] = paths.session_id or ""
    env["AGENT_CONFIG_PATH"] = str(config.config_path)
    env.setdefault("INTERVIEW_TYPE", paths.interview_type)
    env.setdefault("PYTHONUNBUFFERED", "1")

    cmd = [python_exe, "-m", "backend.app.technical_interview_agent"]
    paths.workspace.mkdir(parents=True, exist_ok=True)
    log_path = paths.workspace / "interviewer_agent.log"
    log_file = log_path.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        env=env,
        cwd=str(ROOT_DIR),
        stdout=log_file,
        stderr=log_file,
        start_new_session=True,
    )

    payload = {
        "pid": proc.pid,
        "started_at": time.time(),
        "cmd": cmd,
        "session_id": paths.session_id,
        "interview_type": paths.interview_type,
        "config_path": str(config.config_path),
        "log_path": str(log_path),
    }
    _write_agent_process_record(paths, payload)
    return {"ok": True, "started": True, **payload, "running": True}


def _stop_session_agent_process(paths: RuntimePaths) -> dict:
    record = _read_agent_process_record(paths)
    pid = int(record.get("pid", 0) or 0)
    if not pid:
        return {"ok": True, "stopped": False, "reason": "no_pid_recorded"}
    if not _is_pid_running(pid):
        return {"ok": True, "stopped": False, "reason": "not_running", **record}

    try:
        os.kill(pid, signal.SIGTERM)
    except Exception as exc:
        return {"ok": False, "error": str(exc), **record}
    return {"ok": True, "stopped": True, **record}


def _paths(session: str | None = None) -> RuntimePaths:
    sid = (session or "").strip() or None
    if sid and (not is_valid_session_id(sid) or not load_manifest(sid)):
        sid = None
    return resolve_runtime_paths(sid, config.interview_type)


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


class RoomSessionCreate(BaseModel):
    """Optional custom room slug (letters, digits, underscore, hyphen)."""

    room_id: str | None = None


class InterviewSessionCreateRequest(BaseModel):
    label: str = ""
    job_description_text: str = ""
    resume_text: str = ""
    job_description_path: str | None = None
    resume_path: str | None = None
    interview_type: str | None = None
    ttl_hours: float = 2.0
    scheduled_start_iso: str | None = None
    early_join_minutes: int = 30
    grace_after_minutes: int = 30


class BulkSessionRow(BaseModel):
    label: str = ""
    resume_text: str = ""
    job_description_text: str | None = None


class InterviewSessionsBulkRequest(BaseModel):
    shared_job_description_text: str = ""
    interview_type: str | None = None
    ttl_hours: float = 2.0
    scheduled_start_iso: str | None = None
    early_join_minutes: int = 30
    grace_after_minutes: int = 30
    sessions: list[BulkSessionRow]


def _sanitize_room_slug(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"[^a-zA-Z0-9_-]+", "", raw.strip())[:56]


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


def _read_test_mode(session: str | None = None) -> dict:
    paths = _paths(session)
    if not INTERVIEW_TEST_MODE_ALLOWED:
        return {
            **_default_test_mode(),
            "available": False,
        }
    if not paths.interview_test_mode.exists():
        return {
            **_default_test_mode(),
            "available": True,
        }
    try:
        payload = json.loads(paths.interview_test_mode.read_text(encoding="utf-8"))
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


def _write_test_mode(payload: dict, session: str | None = None) -> dict:
    paths = _paths(session)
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
    paths.interview_test_mode.parent.mkdir(parents=True, exist_ok=True)
    paths.interview_test_mode.write_text(json.dumps(next_payload), encoding="utf-8")
    return {
        "available": INTERVIEW_TEST_MODE_ALLOWED,
        **next_payload,
    }


@app.get("/health")
def health():
    return {"ok": True, "config_path": str(config.config_path)}


@app.get("/conversation/latest")
def latest_conversation(session: str | None = Query(None)):
    latest_file = _latest_conversation_file(_paths(session).conversation_dir)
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
def get_interview_status(session: str | None = Query(None)):
    paths = _paths(session)
    if not paths.interview_state.exists():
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
            "test_mode": _read_test_mode(session),
            "interview_type": paths.interview_type,
        }

    try:
        payload = json.loads(paths.interview_state.read_text(encoding="utf-8"))
    except Exception:
        return {
            "available": False,
            "error": "Unable to read technical interview state.",
            "stage_order": TECHNICAL_INTERVIEW_STAGE_ORDER,
            "test_mode": _read_test_mode(session),
        }

    payload["available"] = True
    payload["stage_order"] = TECHNICAL_INTERVIEW_STAGE_ORDER
    payload.setdefault("mandatory_total", len(config.mandatory_questions))
    payload.setdefault("mandatory_questions", config.mandatory_questions)
    payload.setdefault("test_mode", _read_test_mode(session))
    payload["interview_type"] = paths.interview_type
    return payload


@app.get("/interview/test-mode")
def get_interview_test_mode(session: str | None = Query(None)):
    return _read_test_mode(session)


@app.post("/interview/test-mode")
def set_interview_test_mode(payload: InterviewTestModeRequest, session: str | None = Query(None)):
    if not INTERVIEW_TEST_MODE_ALLOWED:
        return {"ok": False, "error": "Interview test mode is disabled."}
    return {"ok": True, "test_mode": _write_test_mode(payload.model_dump(), session)}


@app.delete("/interview/test-mode")
def clear_interview_test_mode(session: str | None = Query(None)):
    paths = _paths(session)
    if paths.interview_test_mode.exists():
        paths.interview_test_mode.unlink()
    return {"ok": True, "test_mode": _read_test_mode(session)}


@app.get("/interview/evaluation-artifacts")
def get_evaluation_artifacts(session: str | None = Query(None)):
    artifacts = load_session_artifacts(session)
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
def create_evaluation_report(session: str | None = Query(None)):
    try:
        report = generate_evaluation_report(session)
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


@app.get("/interview/agent/status")
def interview_agent_status(session: str | None = Query(None)):
    paths = _paths(session)
    if not paths.session_id:
        return {"ok": False, "error": "session_required"}
    return {"ok": True, "agent": _read_agent_process_record(paths)}


@app.post("/interview/agent/start")
def interview_agent_start(session: str | None = Query(None)):
    paths = _paths(session)
    if not paths.session_id:
        return {"ok": False, "error": "session_required"}
    return _start_session_agent_process(paths)


@app.post("/interview/agent/stop")
def interview_agent_stop(session: str | None = Query(None)):
    paths = _paths(session)
    if not paths.session_id:
        return {"ok": False, "error": "session_required"}
    return _stop_session_agent_process(paths)


def _latest_conversation_file(conversation_dir: Path | None = None) -> Path | None:
    cdir = conversation_dir or CONVERSATION_DIR
    if not cdir.exists():
        return None

    conversation_files = sorted(
        cdir.glob("conversation-*.log"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not conversation_files:
        return None
    return conversation_files[0]


def _append_transcript_entry(speaker: str, message: str) -> Path:
    latest_file = _latest_conversation_file(CONVERSATION_DIR)
    if latest_file is None:
        CONVERSATION_DIR.mkdir(parents=True, exist_ok=True)
        latest_file = CONVERSATION_DIR / f"conversation-{time.strftime('%Y%m%d-%H%M%S')}.log"
        latest_file.write_text("", encoding="utf-8")

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with latest_file.open("a", encoding="utf-8") as log_file:
        log_file.write(f"[{timestamp}] {speaker}: {message}\n")
    return latest_file


def _read_proctoring_events(session: str | None = None) -> list[dict]:
    paths = _paths(session)
    if not paths.proctoring_events.exists():
        return []
    try:
        payload = json.loads(paths.proctoring_events.read_text(encoding="utf-8"))
    except Exception:
        return []
    return payload if isinstance(payload, list) else []


def _write_proctoring_events(events: list[dict], session: str | None = None) -> None:
    paths = _paths(session)
    paths.proctoring_events.parent.mkdir(parents=True, exist_ok=True)
    paths.proctoring_events.write_text(json.dumps(events[-50:]), encoding="utf-8")


def _read_proctoring_state(session: str | None = None) -> dict:
    paths = _paths(session)
    if not paths.proctoring_state.exists():
        return {}
    try:
        payload = json.loads(paths.proctoring_state.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_proctoring_state(payload: dict, session: str | None = None) -> None:
    paths = _paths(session)
    paths.proctoring_state.parent.mkdir(parents=True, exist_ok=True)
    paths.proctoring_state.write_text(json.dumps(payload), encoding="utf-8")


def _enqueue_technical_agent_message(speaker: str, message: str, session: str | None = None) -> Path:
    paths = _paths(session)
    paths.agent_queue_dir.mkdir(parents=True, exist_ok=True)
    command_path = paths.agent_queue_dir / f"{int(time.time() * 1000)}-{uuid.uuid4().hex}.json"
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


def _proctoring_prompt_for_event(event_type: str, session: str | None = None) -> str:
    itype = _paths(session).interview_type
    prompts = {
        "candidate_missing": "Take your time. I can't see you clearly at the moment, so please come back on screen and then we can continue.",
        "multiple_faces": "Just a quick note: I'm seeing more than one person on screen right now. Please make sure only you remain in view, and then we'll continue.",
        "phone_detected": "A quick reminder before we continue: please keep phones away during the interview so we can stay focused on the discussion.",
        "tab_hidden": "I see that you have moved to a different window for the coding interview. We should be on the same page." if itype == "coding" else "No problem. When you're ready, please come back to the interview window so we can stay in sync.",
        "window_blur": "I see that you have moved to a different window for the coding interview. We should be on the same page." if itype == "coding" else "Let's stay with the interview for a moment. Once you're back here, we can continue.",
        "looking_away": "Take a second if you need it. When you're ready, let's stay focused on the interview and continue from there.",
    }
    return prompts.get(event_type, "")


@app.get("/proctoring/events")
def get_proctoring_events(session: str | None = Query(None)):
    return {"events": _read_proctoring_events(session)}


@app.post("/proctoring/events")
def create_proctoring_event(payload: ProctoringEventRequest, session: str | None = Query(None)):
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
    events = _read_proctoring_events(session)
    events.append(event)
    _write_proctoring_events(events, session)

    event_type = event["event_type"]
    severity = event["severity"]
    state = _read_proctoring_state(session)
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
        queued_message = _proctoring_prompt_for_event(event_type, session)
        if queued_message:
            _enqueue_technical_agent_message("Agent", queued_message, session)
            state[f"last_prompt_at:{event_type}"] = now
            state["last_any_prompt_at"] = now
            state[f"repeat_count:{event_type}"] = 0

    _write_proctoring_state(state, session)
    return {"ok": True, "event": event, "queued_message": queued_message}


def _resume_text_for_session(session: str | None) -> str:
    sid = (session or "").strip() or None
    if sid:
        manifest = load_manifest(sid)
        if manifest is not None and "resume_text" in manifest:
            return str(manifest.get("resume_text") or "")
    return getattr(config, "resume_text", "") or ""


@app.get("/interview/coding")
def get_coding_prompt(session: str | None = Query(None)):
    paths = _paths(session)
    prompt_text = config.coding_test_text
    expected_output = "..."
    
    if paths.dynamic_coding_prompt.exists():
        try:
            cached_data = json.loads(paths.dynamic_coding_prompt.read_text(encoding="utf-8"))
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

    resume_for_prompt = _resume_text_for_session(session)
    if groq_client and resume_for_prompt:
        try:
            response = groq_client.chat.completions.create(
                messages=[
                    {
                        "role": "system", 
                        "content": "You are a senior technical interviewer. Create a brief coding interview problem loosely inspired by the candidate's core skills explicitly found in the resume. Keep the problem simple, centered on a core programming concept (e.g. arrays, strings, standard logic). Output ONLY valid JSON containing two keys: 'problem_statement' (string) and 'expected_solution_code' (string containing the preferred complete python code approach). Do not wrap the JSON in Markdown formatting."
                    },
                    {"role": "user", "content": f"Candidate Resume:\n{resume_for_prompt}"}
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
            paths.dynamic_coding_prompt.parent.mkdir(parents=True, exist_ok=True)
            paths.dynamic_coding_prompt.write_text(json.dumps({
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
    paths = _paths(None)
    if paths.coding_muted.exists():
        paths.coding_muted.unlink(missing_ok=True)
    get_coding_prompt(None)


@app.post("/interview/sessions")
def create_interview_session(payload: InterviewSessionCreateRequest):
    return create_session_record(
        label=payload.label,
        job_description_text=payload.job_description_text,
        resume_text=payload.resume_text,
        job_description_path=payload.job_description_path,
        resume_path=payload.resume_path,
        interview_type=payload.interview_type,
        ttl_hours=payload.ttl_hours,
        scheduled_start_iso=payload.scheduled_start_iso,
        early_join_minutes=payload.early_join_minutes,
        grace_after_minutes=payload.grace_after_minutes,
    )


@app.post("/interview/sessions/bulk")
def create_interview_sessions_bulk(payload: InterviewSessionsBulkRequest):
    rows = [row.model_dump() for row in payload.sessions]
    return bulk_create_sessions(
        sessions=rows,
        shared_job_description_text=payload.shared_job_description_text,
        interview_type=payload.interview_type,
        ttl_hours=payload.ttl_hours,
        scheduled_start_iso=payload.scheduled_start_iso,
        early_join_minutes=payload.early_join_minutes,
        grace_after_minutes=payload.grace_after_minutes,
    )


@app.get("/interview/sessions/{session_id}/window")
def interview_session_window(session_id: str):
    if not is_valid_session_id(session_id):
        return {"ok": False, "error": "invalid_session_id"}
    manifest = load_manifest(session_id)
    if not manifest:
        return {"ok": False, "error": "unknown_session"}
    allowed, reason = session_join_allowed(manifest)
    return {
        "ok": True,
        "join_allowed": allowed,
        "reason": reason,
        "label": manifest.get("label", ""),
        "not_before": manifest.get("not_before"),
        "expires_at": manifest.get("expires_at"),
        "scheduled_start": manifest.get("scheduled_start"),
        "ttl_hours": manifest.get("ttl_hours"),
    }


@app.post("/interview/coding-start")
def coding_start(session: str | None = Query(None)):
    """Called when candidate clicks Start Coding — mutes the agent."""
    paths = _paths(session)
    paths.coding_muted.parent.mkdir(parents=True, exist_ok=True)
    paths.coding_muted.write_text(json.dumps({"muted_at": time.time()}), encoding="utf-8")
    return {"ok": True, "muted": True}


@app.post("/interview/evaluate-code")
def evaluate_code(payload: CodeEvaluationRequest, session: str | None = Query(None)):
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

    paths = _paths(session)
    coding_prompt = config.coding_test_text or "General coding interview problem."
    if paths.dynamic_coding_prompt.exists():
        try:
            cached_data = json.loads(paths.dynamic_coding_prompt.read_text(encoding="utf-8"))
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
    paths.coding_evaluation.parent.mkdir(parents=True, exist_ok=True)
    paths.coding_evaluation.write_text(json.dumps(coding_payload, indent=2), encoding="utf-8")
    # Clear mute flag — agent can now speak again for code review
    paths.coding_muted.unlink(missing_ok=True)
    return {
        "ok": True,
        "evaluation": evaluation,
        "language": payload.language,
        "follow_up_questions": follow_up_questions,
        "discussion_message": discussion_message,
        "stored_at": str(paths.coding_evaluation),
    }


@app.post("/interview/discuss-code")
def discuss_code(payload: TranscriptMessageRequest, session: str | None = Query(None)):
    message = payload.message.strip()
    if not message:
        return {"ok": False, "error": "No discussion message provided."}

    command_path = _enqueue_technical_agent_message(payload.speaker or "Agent", message, session)
    return {
        "ok": True,
        "queued": True,
        "queue_path": str(command_path),
        "message": message,
    }


@app.post("/interview/room-session")
def create_room_session(payload: RoomSessionCreate | None = None):
    """
    Register the active LiveKit room for this deployment. Candidates use join links with ?room=...
    The interviewer agent joins the same room if LIVEKIT_ROOM matches, or if it reads
    runtime/livekit_room_session.json at startup (see read_session_livekit_room).
    """
    body = payload or RoomSessionCreate()
    custom = _sanitize_room_slug(body.room_id or "")
    room_id = custom or f"interview-{uuid.uuid4().hex[:12]}"
    LIVEKIT_ROOM_SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "room": room_id,
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    LIVEKIT_ROOM_SESSION_PATH.write_text(json.dumps(record, indent=2), encoding="utf-8")
    join_path = f"/interview?room={room_id}"
    return {
        "ok": True,
        "join_path": join_path,
        "agent_note": "Set LIVEKIT_ROOM to this value or restart the interviewer after creating the session so it picks up runtime/livekit_room_session.json.",
        **record,
    }


@app.get("/interview/room-session")
def get_room_session():
    if not LIVEKIT_ROOM_SESSION_PATH.exists():
        return {"ok": True, "room": None, "created_at": None}
    try:
        data = json.loads(LIVEKIT_ROOM_SESSION_PATH.read_text(encoding="utf-8"))
        return {"ok": True, **data}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "room": None}


@app.delete("/interview/room-session")
def delete_room_session():
    if LIVEKIT_ROOM_SESSION_PATH.exists():
        LIVEKIT_ROOM_SESSION_PATH.unlink()
    return {"ok": True}


_ALLOWED_JOIN_ROLES = frozenset({"candidate", "hr", "evaluator", "panel"})


def _normalize_email(raw: str | None) -> str:
    return (raw or "").strip().lower()[:120]


def _email_identity_fragment(email_norm: str) -> str:
    if not email_norm or "@" not in email_norm:
        return ""
    return hashlib.sha256(email_norm.encode("utf-8")).hexdigest()[:22]


@app.get("/get-token")
def get_token(
    identity: str | None = None,
    room: str | None = None,
    session: str | None = None,
    role: str = Query("candidate"),
    display_name: str | None = Query(None),
    email: str | None = Query(None),
    participant_kind: str | None = Query(None),
):
    sid = (session or "").strip() or None
    manifest = load_manifest(sid) if sid and is_valid_session_id(sid) else None

    if manifest:
        allowed, reason = session_join_allowed(manifest)
        if not allowed:
            if reason == "too_early":
                raise HTTPException(
                    status_code=403,
                    detail="This interview link is not active yet. It opens at the scheduled early-join time (30 minutes before start by default).",
                )
            raise HTTPException(status_code=403, detail="This interview link has expired.")

    if manifest:
        room_name = str(manifest.get("room") or "").strip() or config.room_name
    else:
        room_explicit = (room or "").strip()
        session_room = read_session_livekit_room()
        room_name = room_explicit or session_room or config.room_name

    email_norm = _normalize_email(email)
    if manifest and (not email_norm or "@" not in email_norm):
        raise HTTPException(
            status_code=422,
            detail="A valid email address is required for this interview session.",
        )

    pk = (participant_kind or "").strip().lower()[:20]
    if pk in ("observer", "panel", "hr", "evaluator"):
        join_role = "panel"
        kind_out = "observer"
    elif pk in ("interviewee", "candidate"):
        join_role = "candidate"
        kind_out = "interviewee"
    elif pk:
        join_role = "panel"
        kind_out = "observer"
    else:
        join_role = (role or "candidate").strip().lower()[:24]
        if join_role not in _ALLOWED_JOIN_ROLES:
            join_role = "panel"
        kind_out = "interviewee" if join_role == "candidate" else "observer"

    ident_in = (identity or "").strip()
    email_frag = _email_identity_fragment(email_norm)
    if ident_in:
        participant_identity = ident_in[:80]
    elif email_frag and (manifest or (room or "").strip() or read_session_livekit_room() or room_name != config.room_name):
        participant_identity = f"u{email_frag}"[:80]
    elif manifest or (room or "").strip() or read_session_livekit_room() or room_name != config.room_name:
        participant_identity = f"{join_role}-{uuid.uuid4().hex[:12]}"
    else:
        participant_identity = config.candidate_identity

    label = (display_name or "").strip()[:80] or (
        {"candidate": "Candidate", "hr": "HR", "evaluator": "Technical evaluator", "panel": "Panel"}.get(join_role)
        or ("Interviewee" if kind_out == "interviewee" else "Guest")
    )
    meta_obj = {
        "label": label,
        "email": email_norm,
        "participant_kind": kind_out,
        "role": join_role,
    }
    now = int(time.time())

    payload = {
        "iss": config.livekit_api_key,
        "sub": participant_identity,
        "name": label,
        "metadata": json.dumps(meta_obj, ensure_ascii=False),
        "iat": now,
        "exp": now + 3600,
        "video": {
            "roomJoin": True,
            "room": room_name,
            "canPublish": True,
            "canSubscribe": True,
        },
    }
    token = jwt.encode(payload, config.livekit_api_secret, algorithm="HS256")

    # Local-dev convenience: auto-start the interviewer process for session links so users
    # don't need to manually export INTERVIEW_SESSION_ID for every new link.
    if (
        INTERVIEW_AGENT_AUTOSTART_ENABLED
        and manifest
        and sid
        and kind_out == "interviewee"
        and (join_role == "candidate" or INTERVIEW_AGENT_AUTOSTART_ALLOW_PANEL)
    ):
        try:
            _start_session_agent_process(_paths(sid))
        except Exception:
            # Never fail token issuance due to auto-start.
            pass

    return {
        "token": token,
        "livekit_url": config.livekit_url,
        "room": room_name,
        "identity": participant_identity,
        "session": sid,
        "role": join_role,
        "participant_kind": kind_out,
        "display_name": label,
        "email": email_norm,
    }
