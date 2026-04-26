from __future__ import annotations

import asyncio
import audioop
import json
import os
import time
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import jwt
from groq import Groq
from livekit import rtc

from .config import ROOT_DIR, load_app_config, read_session_livekit_room
from .conversation_support import (
    ConversationStyle,
    enforce_interviewer_question_quality,
    infer_conversation_style,
    infer_interview_conversation_style,
    normalize_spoken_reply,
    shape_reply_for_speech,
)
from .interview_support import (
    InterviewState,
    InterviewPlan,
    STAGE_BACKGROUND,
    STAGE_BEHAVIORAL,
    STAGE_CLOSING,
    STAGE_CODING_ACTIVE,
    STAGE_CODING_INTRO,
    STAGE_CODING_REVIEW,
    STAGE_MANDATORY,
    STAGE_OPENING,
    STAGE_POST_CODING,
    STAGE_TECHNICAL,
    build_interview_orchestration_message,
    candidate_has_continuation_intent,
    candidate_is_asking_for_clarification,
    candidate_wants_to_stop,
    choose_next_coding_plan,
    choose_next_interview_plan,
    looks_like_question,
    redirect_question_for_current_thread,
    extract_overlap_topics,
    extract_resume_only_topics,
    mark_question_asked,
    summarize_coding_prompt_for_voice,
    stage_is_ready_to_progress,
    transition_to_stage,
    update_interview_state,
)
from .speech_support import speech_to_text, stream_speech


def _choose_plan(config, interview_state: InterviewState, transcript: str) -> InterviewPlan:
    """Route to the correct planner based on interview type."""
    if getattr(config, "interview_type", "technical") == "coding":
        return choose_next_coding_plan(config, interview_state, transcript)
    return choose_next_interview_plan(config, interview_state, transcript)




DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "technical_interview.json"
os.environ.setdefault("AGENT_CONFIG_PATH", str(DEFAULT_CONFIG))

config = load_app_config()
groq_client = Groq(api_key=config.llm_provider_api_key)
CONVERSATION_LOG_DIR = ROOT_DIR / "logs" / "conversations"
TECHNICAL_AGENT_QUEUE_DIR = ROOT_DIR / "runtime" / "technical_agent_commands"
TECHNICAL_INTERVIEW_STATE_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_interview_state.json"
TECHNICAL_INTERVIEW_TEST_MODE_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_interview_test_mode.json"
DYNAMIC_CODING_PROMPT_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_dynamic_coding_prompt.json"
CODING_MUTED_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_coding_muted.json"
CODING_EVALUATION_PATH = ROOT_DIR / "runtime" / f"{config.interview_type}_coding_evaluation.json"
INTERVIEW_SESSION_ID = os.getenv("INTERVIEW_SESSION_ID", "").strip()
MANIFEST_ROOM: str | None = None
ACTIVE_CONVERSATION_DIR = CONVERSATION_LOG_DIR


def _bootstrap_interview_session_workspace() -> None:
    """Point runtime paths and JD/resume at a per-candidate session when INTERVIEW_SESSION_ID is set."""
    global TECHNICAL_AGENT_QUEUE_DIR, TECHNICAL_INTERVIEW_STATE_PATH, TECHNICAL_INTERVIEW_TEST_MODE_PATH
    global DYNAMIC_CODING_PROMPT_PATH, CODING_MUTED_PATH, CODING_EVALUATION_PATH
    global ACTIVE_CONVERSATION_DIR, MANIFEST_ROOM, config

    if not INTERVIEW_SESSION_ID:
        return
    from .interview_session_support import is_valid_session_id, load_manifest, resolve_runtime_paths

    if not is_valid_session_id(INTERVIEW_SESSION_ID):
        print(f"⚠️ INTERVIEW_SESSION_ID is not a valid session id: {INTERVIEW_SESSION_ID!r}")
        return
    manifest = load_manifest(INTERVIEW_SESSION_ID)
    if not manifest:
        print(f"⚠️ No interview session manifest for INTERVIEW_SESSION_ID={INTERVIEW_SESSION_ID!r}")
        return

    rp = resolve_runtime_paths(INTERVIEW_SESSION_ID, config.interview_type)
    TECHNICAL_AGENT_QUEUE_DIR = rp.agent_queue_dir
    TECHNICAL_INTERVIEW_STATE_PATH = rp.interview_state
    TECHNICAL_INTERVIEW_TEST_MODE_PATH = rp.interview_test_mode
    DYNAMIC_CODING_PROMPT_PATH = rp.dynamic_coding_prompt
    CODING_MUTED_PATH = rp.coding_muted
    CODING_EVALUATION_PATH = rp.coding_evaluation
    ACTIVE_CONVERSATION_DIR = rp.conversation_dir
    MANIFEST_ROOM = str(manifest.get("room") or "").strip() or None

    jd = str(manifest.get("job_description_text") or "").strip()
    if jd:
        config.job_description_text = jd
    if "resume_text" in manifest:
        config.resume_text = str(manifest.get("resume_text") or "")
    it = str(manifest.get("interview_type") or "").strip()
    if it:
        config.interview_type = it

    print(
        f"📎 Interview session workspace: session={INTERVIEW_SESSION_ID} room={MANIFEST_ROOM or config.room_name}"
    )


_bootstrap_interview_session_workspace()
SHORT_ACKNOWLEDGEMENTS = {"thank you", "thank you."}
STT_HALLUCINATION_PHRASES = {
    "do not translate",
    "do not translate.",
    "translation is not available",
    "translation is not available.",
    "transcribe this as spoken english only. do not translate.",
    "transcribe this as spoken english only",
}
CONTINUATION_HOLD_SECONDS = 2.4
LONG_ANSWER_SPEECH_MS = 3600
LONG_ANSWER_SILENCE_MS = 2400
SILENCE_FIRST_CHECK_SECONDS = 30.0
SILENCE_FINAL_WARNING_SECONDS = 45.0
SILENCE_DISCONNECT_SECONDS = 60.0
UNCLEAR_AUDIO_RECOVERY_THRESHOLD = 2
UNCLEAR_AUDIO_RECOVERY_COOLDOWN_SECONDS = 20.0


def _opening_setup_is_pending(conversation_state: "TechnicalInterviewConversationState") -> bool:
    # We record the greeting as "opening:greeting" when Alex speaks first.
    # Until "opening:setup" is asked, we treat the opening setup as mandatory.
    return (
        conversation_state.interview_state.stage == STAGE_OPENING
        and "opening:greeting" in conversation_state.interview_state.asked_questions
        and "opening:setup" not in conversation_state.interview_state.asked_questions
    )


def enforce_opening_setup_requirements(reply: str, target_question: str, is_coding: bool = False) -> str:
    """
    Ensure Alex always covers the opening "confidence builder" checklist before the interview starts.

    We keep the body LLM-driven, but we deterministically add any missing points so we never skip:
    - proctoring heads-up (camera + avoid switching apps)
    - expected duration (~30 minutes)
    - structure (technical discussion then coding, OR just coding)
    - quiet environment request (skipped for coding)
    And we ensure we end with the exact target question.
    """

    text = (reply or "").strip()

    # Remove any occurrences of the target question so we can re-append it as the final line.
    if target_question:
        text = "\n".join(
            line
            for line in text.splitlines()
            if line.strip() and line.strip() != target_question.strip()
        ).strip()

    normalized = text.lower()

    def has_duration() -> bool:
        return ("30" in normalized and "minute" in normalized) or ("thirty" in normalized and "minute" in normalized)

    def has_structure() -> bool:
        # We want the candidate to hear "technical discussion" and "coding" explicitly.
        return ("technical" in normalized) and ("coding" in normalized)

    def has_proctoring() -> bool:
        return ("proctor" in normalized) or ("camera" in normalized) or ("switch" in normalized) or ("tab" in normalized)

    def has_quiet_env() -> bool:
        return ("quiet" in normalized) or ("noise" in normalized) or ("environment" in normalized)

    additions: list[str] = []
    if not has_duration():
        additions.append("This should take about 30 minutes.")
        
    if is_coding:
        if "coding" not in normalized:
            additions.append("We'll keep it simple and jump straight into a coding exercise.")
    else:
        if not has_structure():
            additions.append("We’ll keep it simple: a technical discussion first, and then a short coding exercise.")
            
    if not has_proctoring():
        additions.append(
            "Just a quick heads-up—this is a proctored interview, so please keep your camera on and avoid switching between applications."
        )
        
    if not is_coding and not has_quiet_env():
        additions.append("And if you can, stay in a quiet place so we can keep the conversation smooth.")

    parts: list[str] = []
    if text:
        parts.append(text)
    parts.extend(additions)
    if target_question:
        parts.append(target_question.strip())

    return "\n".join(parts).strip()


def build_opening_setup_script(candidate_transcript: str, is_coding: bool = False) -> str:
    """
    Deterministic opening setup (confidence builder) that we always deliver before asking
    'Do you have any questions for me?'. This avoids relying on the LLM for mandatory
    onboarding points and avoids sentence-trimming that can drop them.
    """

    normalized = (candidate_transcript or "").strip().lower()
    ack = "Thanks."
    if any(token in normalized for token in ("how are you", "and you")):
        ack = "I'm doing well, thanks for asking."
    elif normalized in {"hi", "hello", "hey"}:
        ack = "Hi—good to meet you."
    elif any(token in normalized for token in ("good", "fine", "great", "doing well", "all good", "ok", "okay")):
        ack = "Good to hear."
    elif normalized:
        ack = "Got it."

    if is_coding:
        return (
            f"{ack} Before we start, here’s what to expect. "
            "We'll spend about 30 minutes on a short coding exercise. "
            "Because this is a proctored session, please keep your camera on and avoid switching apps."
        ).strip()

    # Keep this to 2-3 sentences (no question marks) so TTS shaping won't drop points.
    return (
        f"{ack} Before we start, here’s what to expect. "
        "This will take about 30 minutes: we’ll do a technical discussion first, and then a short coding exercise. "
        "It’s a proctored session, so please keep your camera on, avoid switching between applications, and if you can, stay somewhere quiet so we can keep the conversation smooth."
    ).strip()
RECONNECT_RESUME_DELAY_SECONDS = 1.0
MAX_RECENT_HISTORY_MESSAGES = 6
INTERVIEW_TEST_STAGE_ORDER = [
    STAGE_OPENING,
    STAGE_BACKGROUND,
    STAGE_TECHNICAL,
    STAGE_CODING_INTRO,
    STAGE_CODING_ACTIVE,
    STAGE_CODING_REVIEW,
    STAGE_POST_CODING,
    STAGE_BEHAVIORAL,
    STAGE_MANDATORY,
    STAGE_CLOSING,
]
INTERVIEW_TEST_MODE_ALLOWED = os.getenv("INTERVIEW_TEST_MODE_ENABLED", "true").lower() == "true"


def create_agent_token(room_name: str | None = None) -> str:
    if not config.livekit_api_key or not config.livekit_api_secret:
        raise RuntimeError("LIVEKIT_API_KEY or LIVEKIT_API_SECRET is missing")

    resolved_room = room_name or MANIFEST_ROOM or read_session_livekit_room() or config.room_name
    now = int(time.time())
    agent_label = (os.getenv("INTERVIEW_AGENT_DISPLAY_NAME", "") or "Alex").strip() or "Alex"
    meta_obj = {
        "participant_kind": "agent",
        "role": "interviewer",
        "label": agent_label,
    }
    payload = {
        "iss": config.livekit_api_key,
        "sub": config.agent_identity,
        "name": agent_label,
        "metadata": json.dumps(meta_obj, ensure_ascii=False),
        "iat": now,
        "exp": now + 3600,
        "video": {
            "roomJoin": True,
            "room": resolved_room,
            "canPublish": True,
            "canSubscribe": True,
        },
    }
    return jwt.encode(payload, config.livekit_api_secret, algorithm="HS256")


def _participant_kind_from_rtc(metadata: str) -> str:
    try:
        return str(json.loads(metadata or "{}").get("participant_kind") or "").lower()
    except Exception:
        return ""


def _participant_meta_from_rtc(metadata: str) -> dict:
    try:
        payload = json.loads(metadata or "{}")
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _speaker_profile(
    conversation_state: "TechnicalInterviewConversationState",
    participant_identity: str,
) -> tuple[str, str, str]:
    participant_info = conversation_state.participants.get(participant_identity, {})
    participant_kind = str(participant_info.get("participant_kind") or "").strip().lower()
    role = str(participant_info.get("role") or "").strip().lower()
    label = str(participant_info.get("label") or "").strip()

    if participant_kind == "interviewee":
        return "Candidate", "interviewee", label or "Candidate"
    if role == "hr":
        return "HR", "observer", label or "HR"
    if role == "evaluator":
        return "Technical evaluator", "observer", label or "Technical evaluator"
    if participant_kind == "observer":
        return label or "Panel", "observer", label or "Panel"
    return label or participant_identity, participant_kind or "guest", label or participant_identity


def _participant_panel_lines(conversation_state: "TechnicalInterviewConversationState") -> list[str]:
    lines = []
    for participant_info in conversation_state.participants.values():
        participant_kind = str(participant_info.get("participant_kind") or "").strip().lower()
        if participant_kind == "agent":
            continue
        role = str(participant_info.get("role") or participant_kind or "guest").strip()
        label = str(participant_info.get("label") or "Unknown").strip() or "Unknown"
        lines.append(f"{label} ({role})")
    return lines


def _participant_is_interviewee(info: dict | None) -> bool:
    if not info:
        return False
    return str(info.get("participant_kind") or "").strip().lower() == "interviewee"


def _participant_drives_interview(
    conversation_state: "TechnicalInterviewConversationState",
    participant_identity: str,
) -> bool:
    return _participant_is_interviewee(conversation_state.participants.get(participant_identity))


def _remote_interviewee_identities(
    room: rtc.Room,
    conversation_state: "TechnicalInterviewConversationState",
) -> list[str]:
    identities: list[str] = []
    for participant in room.remote_participants.values():
        if participant.identity == config.agent_identity:
            continue
        info = conversation_state.participants.get(participant.identity)
        if info is None:
            info = _participant_meta_from_rtc(getattr(participant, "metadata", "") or "")
            if info:
                conversation_state.participants[participant.identity] = info
        if _participant_is_interviewee(info):
            identities.append(participant.identity)
    return identities


def _observer_or_panel_guidance(
    conversation_state: "TechnicalInterviewConversationState",
    speaker_label: str,
    display_name: str,
) -> str:
    current_thread = redirect_question_for_current_thread(conversation_state.interview_state)
    return "\n".join(
        [
            "Panel-interruption runtime brief:",
            f"- Speaker: {speaker_label}.",
            "- This speaker is not the interviewee.",
            f"- Acknowledge {display_name} briefly and professionally.",
            "- If they asked a question or made a comment, respond in one or two short sentences at most.",
            "- Then steer the interview back to the candidate without losing the current thread.",
            f"- Redirect back with something close to: {current_thread}",
            "- Do not count this as a candidate answer.",
            "- Keep control of the interview flow.",
        ]
    )


def _room_has_interviewee_remote(room: rtc.Room) -> bool:
    for p in room.remote_participants.values():
        if p.identity == config.agent_identity:
            continue
        if _participant_kind_from_rtc(getattr(p, "metadata", "") or "") == "interviewee":
            return True
    return False


def _frame_bytes(frame: rtc.AudioFrame) -> bytes:
    data = frame.data
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    with suppress(TypeError):
        return memoryview(data).cast("B").tobytes()
    return bytes(data)


@dataclass
class AudioChunk:
    pcm_bytes: bytes
    energy: int
    duration_ms: float


def ask_llm_with_history(history: list[dict]) -> str:
    response = groq_client.chat.completions.create(
        messages=history,
        model=config.llm_model,
        temperature=0.2,
        max_tokens=120,
    )
    return (response.choices[0].message.content or "").strip()


def is_mostly_ascii(text: str) -> bool:
    visible_chars = [char for char in text if not char.isspace()]
    if not visible_chars:
        return False
    ascii_chars = [char for char in visible_chars if ord(char) < 128]
    return (len(ascii_chars) / len(visible_chars)) >= 0.85


def is_short_acknowledgement(text: str) -> bool:
    normalized = text.strip().lower()
    if normalized in SHORT_ACKNOWLEDGEMENTS:
        return True
    return normalized in {"thank you!", "thank you?"}


def merge_candidate_transcript(previous: str, current: str) -> str:
    previous = previous.strip()
    current = current.strip()
    if not previous:
        return current
    if not current:
        return previous
    if previous.endswith((".", "!", "?")):
        return f"{previous} {current}"
    return f"{previous} {current}"


def build_initial_history() -> list[dict]:
    if DYNAMIC_CODING_PROMPT_PATH.exists():
        try:
            cached_data = json.loads(DYNAMIC_CODING_PROMPT_PATH.read_text(encoding="utf-8"))
            if "problem_statement" in cached_data:
                config.coding_test_text = cached_data["problem_statement"]
        except Exception:
            pass

    history = [{"role": "system", "content": config.system_prompt}]

    context_parts = []
    is_coding = getattr(config, "interview_type", "technical") == "coding"

    if config.mandatory_questions and not is_coding:
        context_parts.append(
            "Mandatory interview questions:\n- " + "\n- ".join(config.mandatory_questions)
        )
    if config.job_description_text:
        context_parts.append("Job description:\n" + config.job_description_text)
    if config.resume_text:
        context_parts.append("Candidate resume:\n" + config.resume_text)
    if config.coding_test_text and not is_coding:
        context_parts.append("Coding exercise:\n" + config.coding_test_text)

    if context_parts:
        if is_coding:
            history.append(
                {
                    "role": "system",
                    "content": (
                        "Use the following interview materials as factual context. "
                        "Because this is purely a coding assessment, the resume and job description "
                        "are provided ONLY for context. DO NOT ask the candidate about their past experience, "
                        "their work history, or the job description. Base your instructions, help, and "
                        "follow-ups entirely on the coding exercise.\n\n" + "\n\n".join(context_parts)
                    ),
                }
            )
        else:
            history.append(
                {
                    "role": "system",
                    "content": (
                        "Use the following interview materials as factual context. "
                        "Base questions and follow-ups on them.\n\n" + "\n\n".join(context_parts)
                    ),
                }
            )
    return history



def compact_history_for_turn(history: list[dict]) -> list[dict]:
    if len(history) <= 2:
        return list(history)

    system_messages = [message for message in history if message.get("role") == "system"][:2]
    conversational_messages = [message for message in history if message.get("role") != "system"]
    return [*system_messages, *conversational_messages[-MAX_RECENT_HISTORY_MESSAGES:]]


async def deliver_agent_message(
    audio_source: rtc.AudioSource,
    conversation_state: "TechnicalInterviewConversationState",
    text: str,
    style: ConversationStyle | None = None,
    *,
    log_to_transcript: bool = True,
    add_to_history: bool = True,
) -> None:
    if not text:
        return

    spoken_text = shape_reply_for_speech(text, style) if style else normalize_spoken_reply(text)
    if add_to_history:
        conversation_state.history.append({"role": "assistant", "content": spoken_text})

    print(f"🗣️ Interviewer reply: {spoken_text}")
    if style:
        print(f"🎚️ TTS style emotion={style.tts_emotion} speed={style.tts_speed}")

    conversation_state.last_agent_reply_at = time.time()
    conversation_state.agent_speaking_until = float("inf")
    if log_to_transcript and conversation_state.transcript_logger:
        conversation_state.transcript_logger.write("Agent", spoken_text)
    try:
        await stream_speech(audio_source, spoken_text, config, style)
    finally:
        conversation_state.agent_speaking_until = time.time() + config.reply_trailing_silence_seconds


@dataclass
class ConversationLogger:
    log_path: Path

    @classmethod
    def create(cls) -> "ConversationLogger":
        ACTIVE_CONVERSATION_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_path = ACTIVE_CONVERSATION_DIR / f"conversation-{timestamp}.log"
        log_path.write_text("", encoding="utf-8")
        return cls(log_path=log_path)

    def write(self, speaker: str, message: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(f"[{timestamp}] {speaker}: {message}\n")


@dataclass
class TechnicalInterviewConversationState:
    response_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    history: list[dict] = field(default_factory=build_initial_history)
    agent_speaking_until: float = 0.0
    last_agent_reply_at: float = 0.0
    last_user_transcript: str = ""
    last_user_transcript_at: float = 0.0
    last_user_state: str = "neutral"
    recent_user_transcripts: list[tuple[str, float]] = field(default_factory=list)
    pending_candidate_transcript: str = ""
    pending_candidate_transcript_at: float = 0.0
    transcript_logger: ConversationLogger | None = None
    greeted_participants: set[str] = field(default_factory=set)
    participants: dict[str, dict] = field(default_factory=dict)
    interview_state: InterviewState = field(default_factory=InterviewState)
    service_started_at: float = field(default_factory=time.time)
    last_candidate_activity_at: float = 0.0
    silence_first_check_at: float = 0.0
    silence_final_warning_at: float = 0.0
    consecutive_unclear_audio_events: int = 0
    last_unclear_audio_notice_at: float = 0.0
    unclear_audio_notices_sent: int = 0
    candidate_connection_interrupted: bool = False
    last_candidate_disconnect_at: float = 0.0
    test_mode: dict = field(default_factory=dict)
    test_mode_key: str = ""
    test_mode_completed: bool = False
    latest_planner_objective: str = ""
    latest_planner_reason: str = ""


def _empty_test_mode() -> dict:
    return {
        "enabled": False,
        "start_stage": "",
        "end_stage": "",
        "label": "",
        "available": INTERVIEW_TEST_MODE_ALLOWED,
    }


def load_interview_test_mode() -> dict:
    if not INTERVIEW_TEST_MODE_ALLOWED or not TECHNICAL_INTERVIEW_TEST_MODE_PATH.exists():
        return _empty_test_mode()
    try:
        payload = json.loads(TECHNICAL_INTERVIEW_TEST_MODE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return _empty_test_mode()

    start_stage = str(payload.get("start_stage", "")).strip()
    end_stage = str(payload.get("end_stage", "")).strip()
    if start_stage not in INTERVIEW_TEST_STAGE_ORDER:
        start_stage = ""
    if end_stage not in INTERVIEW_TEST_STAGE_ORDER:
        end_stage = ""
    enabled = bool(payload.get("enabled")) and bool(start_stage) and bool(end_stage)
    if enabled and INTERVIEW_TEST_STAGE_ORDER.index(end_stage) < INTERVIEW_TEST_STAGE_ORDER.index(start_stage):
        end_stage = start_stage
    return {
        "available": INTERVIEW_TEST_MODE_ALLOWED,
        "enabled": enabled,
        "start_stage": start_stage,
        "end_stage": end_stage,
        "label": f"{start_stage} -> {end_stage}" if enabled else "",
    }


def _test_mode_key(payload: dict) -> str:
    if not payload.get("enabled"):
        return ""
    return f"{payload.get('start_stage', '')}->{payload.get('end_stage', '')}"


def _seed_interview_state_for_stage(stage: str) -> InterviewState:
    seeded = InterviewState()
    seeded.stage = stage
    seeded.started_at = time.time()
    seeded.completed_stages = INTERVIEW_TEST_STAGE_ORDER[: INTERVIEW_TEST_STAGE_ORDER.index(stage)]
    seeded.stage_turns = 0
    seeded.candidate_turns = 0
    seeded.last_focus_area = "coding_test" if stage in {
        STAGE_CODING_INTRO,
        STAGE_CODING_ACTIVE,
        STAGE_CODING_REVIEW,
        STAGE_POST_CODING,
    } else ""
    if stage in {STAGE_CODING_INTRO, STAGE_CODING_ACTIVE, STAGE_CODING_REVIEW, STAGE_POST_CODING, STAGE_BEHAVIORAL, STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.coding_test_started = True
        seeded.coding_prompt_delivered = True
    if stage in {STAGE_CODING_REVIEW, STAGE_POST_CODING, STAGE_BEHAVIORAL, STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.coding_test_completed = True
    if stage in {STAGE_POST_CODING, STAGE_BEHAVIORAL, STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.coding_review_completed = True
    if stage in {STAGE_BEHAVIORAL, STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.post_coding_followup_completed = True
    if stage in {STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.behavioral_question_asked = True
    if stage in {STAGE_MANDATORY, STAGE_CLOSING}:
        seeded.mandatory_handover_started = True
    return seeded


def apply_interview_test_mode_if_needed(conversation_state: TechnicalInterviewConversationState) -> None:
    payload = load_interview_test_mode()
    conversation_state.test_mode = payload
    next_key = _test_mode_key(payload)
    if not payload.get("enabled"):
        conversation_state.test_mode_key = ""
        conversation_state.test_mode_completed = False
        return
    if conversation_state.test_mode_key == next_key:
        return

    seeded_state = _seed_interview_state_for_stage(payload["start_stage"])
    seeded_state.overlap_topics = list(conversation_state.interview_state.overlap_topics)
    seeded_state.resume_only_topics = list(conversation_state.interview_state.resume_only_topics)
    seeded_state.planned_topics = list(conversation_state.interview_state.planned_topics)
    conversation_state.interview_state = seeded_state
    conversation_state.test_mode_key = next_key
    conversation_state.test_mode_completed = False


def next_stage_for_runtime(current_stage: str, test_mode: dict | None = None) -> str:
    stage_flow = {
        STAGE_OPENING: STAGE_BACKGROUND,
        STAGE_BACKGROUND: STAGE_TECHNICAL,
        STAGE_TECHNICAL: STAGE_CODING_INTRO,
        STAGE_CODING_INTRO: STAGE_CODING_ACTIVE,
        STAGE_CODING_ACTIVE: STAGE_CODING_REVIEW,
        STAGE_CODING_REVIEW: STAGE_POST_CODING,
        STAGE_POST_CODING: STAGE_BEHAVIORAL,
        STAGE_BEHAVIORAL: STAGE_MANDATORY,
        STAGE_MANDATORY: STAGE_CLOSING,
        STAGE_CLOSING: "",
    }
    next_stage = stage_flow.get(current_stage, "")
    if not next_stage or not test_mode or not test_mode.get("enabled"):
        return next_stage
    end_stage = test_mode.get("end_stage", "")
    if end_stage and INTERVIEW_TEST_STAGE_ORDER.index(next_stage) > INTERVIEW_TEST_STAGE_ORDER.index(end_stage):
        return ""
    return next_stage


def test_mode_exit_message(test_mode: dict) -> str:
    label = (test_mode.get("end_stage", "") or "selected stage").replace("_", " ")
    return (
        f"That completes the developer test flow for {label}. "
        "You can stop the interview here or switch test mode to another section for the next check."
    )


def build_test_mode_bootstrap_plan(
    conversation_state: TechnicalInterviewConversationState,
) -> InterviewPlan | None:
    test_mode = conversation_state.test_mode
    if not test_mode.get("enabled"):
        return None

    stage = test_mode.get("start_stage", "")
    if stage == STAGE_OPENING:
        return None

    if stage == STAGE_CODING_INTRO:
        return InterviewPlan(
            stage=STAGE_CODING_INTRO,
            question_kind="coding",
            objective="start the developer coding-stage test",
            target_question=(
                "Let's use this run to test the coding segment only. "
                "Please switch to the Coding Lab. "
                f"There, {summarize_coding_prompt_for_voice(config.coding_test_text or '')} "
                "Take a moment to read it, and then explain your approach as you work through it."
            ),
            question_id="coding_test",
            target_topic="coding_test",
            coding_should_start=True,
        )

    plan = _choose_plan(config, conversation_state.interview_state, "")
    if stage in {STAGE_CODING_ACTIVE, STAGE_CODING_REVIEW, STAGE_POST_CODING, STAGE_BEHAVIORAL, STAGE_MANDATORY, STAGE_CLOSING}:
        plan.stage = stage
    return plan


def mark_candidate_activity(conversation_state: TechnicalInterviewConversationState) -> None:
    conversation_state.last_candidate_activity_at = time.time()
    conversation_state.silence_first_check_at = 0.0
    conversation_state.silence_final_warning_at = 0.0


def mark_interviewee_activity_if_needed(
    conversation_state: TechnicalInterviewConversationState,
    participant_identity: str,
) -> None:
    if _participant_drives_interview(conversation_state, participant_identity):
        mark_candidate_activity(conversation_state)


async def register_unclear_audio_event(
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
) -> None:
    now = time.time()
    conversation_state.consecutive_unclear_audio_events += 1
    if conversation_state.consecutive_unclear_audio_events < UNCLEAR_AUDIO_RECOVERY_THRESHOLD:
        return
    if (now - conversation_state.last_unclear_audio_notice_at) < UNCLEAR_AUDIO_RECOVERY_COOLDOWN_SECONDS:
        return
    if now < conversation_state.agent_speaking_until or conversation_state.pending_candidate_transcript:
        return

    if _opening_setup_is_pending(conversation_state):
        # Early in the interview we avoid blaming "audio issues" too quickly.
        notice = (
            "No rush—take a second to get settled. When you're ready, just say hello and we’ll get started."
            if conversation_state.unclear_audio_notices_sent == 0
            else "Take your time—when you're ready, say anything and we’ll continue."
        )
    else:
        notice = (
            "I may not be catching you clearly on my side. Please take your time and speak a little more clearly when you're ready."
            if conversation_state.unclear_audio_notices_sent == 0
            else "The audio seems a little unclear on my side. Let's continue once it's stable."
        )

    async with conversation_state.response_lock:
        if time.time() < conversation_state.agent_speaking_until or conversation_state.pending_candidate_transcript:
            return
        await deliver_agent_message(
            audio_source,
            conversation_state,
            notice,
            log_to_transcript=True,
            add_to_history=True,
        )
        conversation_state.last_unclear_audio_notice_at = time.time()
        conversation_state.unclear_audio_notices_sent += 1
        conversation_state.consecutive_unclear_audio_events = 0


async def process_interview_resilience(
    room: rtc.Room,
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
) -> None:
    while True:
        await asyncio.sleep(1.0)

        interviewee_identities = _remote_interviewee_identities(room, conversation_state)
        if not interviewee_identities:
            continue

        now = time.time()
        if not conversation_state.last_candidate_activity_at:
            conversation_state.last_candidate_activity_at = now

        if (
            silence_elapsed := (now - conversation_state.last_candidate_activity_at)
        ) >= SILENCE_DISCONNECT_SECONDS and now >= conversation_state.agent_speaking_until and not conversation_state.pending_candidate_transcript:
            async with conversation_state.response_lock:
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    "I still haven't heard a response, so I'll close the interview for now. Please rejoin once you're available, and we can continue then.",
                    log_to_transcript=True,
                    add_to_history=True,
                )
            await asyncio.sleep(0.6)
            await room.disconnect()
            return

        if (
            silence_elapsed >= SILENCE_FIRST_CHECK_SECONDS
            and not conversation_state.silence_first_check_at
            and now >= conversation_state.agent_speaking_until
            and not conversation_state.pending_candidate_transcript
        ):
            async with conversation_state.response_lock:
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    (
                        "No rush—when you're ready, just say hello so I know you can hear me."
                        if _opening_setup_is_pending(conversation_state)
                        else "I haven't heard a response for a little while. If you're still there, please say anything when you're ready."
                    ),
                    log_to_transcript=True,
                    add_to_history=True,
                )
            conversation_state.silence_first_check_at = time.time()

        if (
            silence_elapsed >= SILENCE_FINAL_WARNING_SECONDS
            and not conversation_state.silence_final_warning_at
            and now >= conversation_state.agent_speaking_until
            and not conversation_state.pending_candidate_transcript
        ):
            async with conversation_state.response_lock:
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    "If you're not responding, I'll be disconnecting the session in the next 10 seconds. Please say anything if you'd like to continue.",
                    log_to_transcript=True,
                    add_to_history=True,
                )
            conversation_state.silence_final_warning_at = time.time()


async def resume_after_reconnect_if_needed(
    room: rtc.Room,
    audio_source: rtc.AudioSource | None,
    conversation_state: TechnicalInterviewConversationState,
    participant_identity: str,
) -> None:
    if participant_identity == config.agent_identity:
        return
    if not _participant_drives_interview(conversation_state, participant_identity):
        return
    if not conversation_state.candidate_connection_interrupted:
        return
    if audio_source is None:
        return

    await asyncio.sleep(RECONNECT_RESUME_DELAY_SECONDS)
    if participant_identity not in room.remote_participants:
        return

    resume_prompt = (
        "Looks like we had a brief interruption. Let's continue from where we left off. "
        f"{redirect_question_for_current_thread(conversation_state.interview_state)}"
    )
    async with conversation_state.response_lock:
        await deliver_agent_message(
            audio_source,
            conversation_state,
            resume_prompt,
            log_to_transcript=True,
            add_to_history=True,
        )
    conversation_state.candidate_connection_interrupted = False
    mark_candidate_activity(conversation_state)


def build_interview_reply_messages(
    history: list[dict],
    transcript: str,
    style: ConversationStyle,
    orchestration_message: str,
    *,
    speaker_label: str = "Candidate",
    speaker_role: str = "interviewee",
    panel_lines: list[str] | None = None,
) -> list[dict]:
    recent_history = compact_history_for_turn(history)
    turn_style_message = (
        "Turn wording guidance:\n"
        f"- User state: {style.user_state}.\n"
        f"- Tone: {style.tone}.\n"
        f"- Empathy: {style.empathy_level}.\n"
        "- Voice: calm, warm, and mature. Sound like a senior interviewer.\n"
        "- Be human, not casual: avoid hype/cheerleading ('awesome', 'amazing', 'no worries'), but don't sound robotic.\n"
        "- Use short, grounded acknowledgements only when earned, e.g. 'Okay', 'That helps', 'Understood', 'Makes sense'.\n"
        "- Keep the reply short, natural, and human.\n"
        "- Use at most one brief acknowledgement if it genuinely fits.\n"
        "- Ask one complete question, not a fragment.\n"
        "- Never output broken prompts like 'Great?' or 'data model?'.\n"
        "- Preserve the interviewer's ownership-oriented ask clearly.\n"
    )
    panel_info = ""
    if panel_lines:
        panel_info = "Active participants in the room:\n- " + "\n- ".join(panel_lines)
    return [
        *recent_history,
        {
            "role": "system",
            "content": "\n\n".join(part for part in (orchestration_message, turn_style_message, panel_info) if part),
        },
        {"role": "user", "content": f"[{speaker_label} ({speaker_role})]: {transcript}"},
    ]


def write_interview_runtime_state(
    conversation_state: TechnicalInterviewConversationState,
    *,
    next_stage: str = "",
    coding_round_started: bool | None = None,
) -> None:
    TECHNICAL_INTERVIEW_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    interview_state = conversation_state.interview_state
    _, readiness_score, readiness_threshold = stage_is_ready_to_progress(
        config,
        interview_state,
        interview_state.stage,
    )
    payload = {
        "updated_at": time.time(),
        "started_at": interview_state.started_at,
        "elapsed_minutes": interview_state.elapsed_minutes(),
        "current_stage": interview_state.stage,
        "upcoming_stage": next_stage or "",
        "coding_round_started": (
            interview_state.coding_test_started if coding_round_started is None else coding_round_started
        ),
        "coding_completed": interview_state.coding_test_completed,
        "coding_review_completed": interview_state.coding_review_completed,
        "post_coding_followup_completed": interview_state.post_coding_followup_completed,
        "mandatory_covered": len(interview_state.mandatory_questions_asked),
        "mandatory_total": len(config.mandatory_questions),
        "mandatory_handover_started": interview_state.mandatory_handover_started,
        "behavioral_completed": interview_state.behavioral_question_asked,
        "candidate_turns": interview_state.candidate_turns,
        "readiness_score": readiness_score,
        "readiness_threshold": readiness_threshold,
        "planner_objective": conversation_state.latest_planner_objective,
        "planner_reason": conversation_state.latest_planner_reason,
        "test_mode": conversation_state.test_mode or _empty_test_mode(),
    }
    TECHNICAL_INTERVIEW_STATE_PATH.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )


def default_upcoming_stage(current_stage: str, test_mode: dict | None = None) -> str:
    return next_stage_for_runtime(current_stage, test_mode)


def should_finish_test_mode(test_mode: dict, current_stage: str, next_stage: str) -> bool:
    if not test_mode.get("enabled"):
        return False
    end_stage = test_mode.get("end_stage", "")
    if not end_stage:
        return False
    if current_stage != end_stage:
        return False
    if not next_stage:
        return False
    return INTERVIEW_TEST_STAGE_ORDER.index(next_stage) > INTERVIEW_TEST_STAGE_ORDER.index(end_stage)


async def maybe_complete_test_mode(
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
    style: ConversationStyle,
    *,
    current_stage: str,
    next_stage: str,
) -> bool:
    if not should_finish_test_mode(conversation_state.test_mode, current_stage, next_stage):
        return False
    if conversation_state.test_mode_completed:
        return True

    conversation_state.test_mode_completed = True
    write_interview_runtime_state(
        conversation_state,
        next_stage="",
    )
    await deliver_agent_message(
        audio_source,
        conversation_state,
        test_mode_exit_message(conversation_state.test_mode),
        style=style,
        log_to_transcript=True,
        add_to_history=True,
    )
    return True


async def process_utterance(
    utterance: bytes,
    sample_rate: int,
    num_channels: int,
    participant_identity: str,
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
    speech_duration_ms: float,
    peak_energy: int,
) -> None:
    try:
        speaker_label, speaker_role, speaker_display_name = _speaker_profile(
            conversation_state,
            participant_identity,
        )
        is_interviewee = speaker_role == "interviewee"
        panel_lines = _participant_panel_lines(conversation_state)
        now = time.time()
        stt_started_at = time.perf_counter()
        transcript = await speech_to_text(
            utterance,
            sample_rate,
            num_channels,
            groq_client,
            config,
        )
        stt_elapsed_ms = (time.perf_counter() - stt_started_at) * 1000
        print(f"⏱️ STT completed in {stt_elapsed_ms:.0f}ms")
        if not transcript:
            print(f"🫥 No transcript produced for {participant_identity}")
            await register_unclear_audio_event(audio_source, conversation_state)
            return
        if not is_mostly_ascii(transcript):
            print("ℹ️ Ignoring non-English transcript")
            return

        normalized = transcript.strip().lower()
        if not normalized:
            return
        if normalized in STT_HALLUCINATION_PHRASES:
            print(f"ℹ️ Ignoring likely STT instruction hallucination: {transcript}")
            await register_unclear_audio_event(audio_source, conversation_state)
            return
        if peak_energy < config.min_peak_rms:
            print(f"ℹ️ Ignoring low-energy transcript: {transcript}")
            await register_unclear_audio_event(audio_source, conversation_state)
            return

        if (
            conversation_state.pending_candidate_transcript
            and (now - conversation_state.pending_candidate_transcript_at) <= CONTINUATION_HOLD_SECONDS
        ):
            transcript = merge_candidate_transcript(
                conversation_state.pending_candidate_transcript,
                transcript,
            )
            normalized = transcript.strip().lower()
            conversation_state.pending_candidate_transcript = ""
            conversation_state.pending_candidate_transcript_at = 0.0
        elif conversation_state.pending_candidate_transcript:
            conversation_state.pending_candidate_transcript = ""
            conversation_state.pending_candidate_transcript_at = 0.0

        conversation_state.recent_user_transcripts = [
            (text, timestamp)
            for text, timestamp in conversation_state.recent_user_transcripts
            if (now - timestamp) < config.duplicate_transcript_window_seconds
        ]
        if any(text == normalized for text, _ in conversation_state.recent_user_transcripts):
            print(f"ℹ️ Ignoring duplicate transcript: {transcript}")
            return

        if (
            is_short_acknowledgement(normalized)
            and (
                speech_duration_ms < 2600
                or (now - conversation_state.last_agent_reply_at)
                < config.short_acknowledgement_window_seconds
            )
        ):
            print(f"ℹ️ Ignoring likely acknowledgement hallucination: {transcript}")
            return

        if candidate_has_continuation_intent(transcript):
            conversation_state.pending_candidate_transcript = transcript
            conversation_state.pending_candidate_transcript_at = now
            print(f"⏳ Holding likely continuation from {participant_identity}: {transcript}")
            return

        print(f"📝 {speaker_display_name} ({speaker_role}): {transcript}")
        if conversation_state.transcript_logger:
            conversation_state.transcript_logger.write(speaker_label, transcript)

        if is_interviewee:
            mark_interviewee_activity_if_needed(conversation_state, participant_identity)
        conversation_state.last_user_transcript = normalized
        conversation_state.last_user_transcript_at = now
        conversation_state.recent_user_transcripts.append((normalized, now))
        conversation_state.consecutive_unclear_audio_events = 0

        async with conversation_state.response_lock:
            style = infer_interview_conversation_style(transcript, conversation_state.last_user_state)
            conversation_state.last_user_state = style.user_state
            apply_interview_test_mode_if_needed(conversation_state)
            if is_interviewee:
                update_interview_state(
                    config,
                    conversation_state.interview_state,
                    transcript,
                    config.mandatory_questions,
                    coding_evaluation_path=CODING_EVALUATION_PATH,
                )
                plan = _choose_plan(
                    config,
                    conversation_state.interview_state,
                    transcript,
                )
                conversation_state.latest_planner_objective = plan.objective
                conversation_state.latest_planner_reason = plan.notes[0] if plan.notes else ""
                previous_stage = conversation_state.interview_state.stage
                if await maybe_complete_test_mode(
                    audio_source,
                    conversation_state,
                    style,
                    current_stage=previous_stage,
                    next_stage=plan.stage,
                ):
                    conversation_state.history.append(
                        {"role": "user", "content": f"[{speaker_label}]: {transcript}"}
                    )
                    return
                transition_to_stage(conversation_state.interview_state, plan.stage)
                write_interview_runtime_state(
                    conversation_state,
                    next_stage=(
                        plan.stage
                        if previous_stage != plan.stage
                        else default_upcoming_stage(plan.stage, conversation_state.test_mode)
                    ),
                )
                if (
                    previous_stage != conversation_state.interview_state.stage
                    and conversation_state.transcript_logger
                ):
                    conversation_state.transcript_logger.write(
                        "System",
                        f"Interview stage changed: {previous_stage} -> {conversation_state.interview_state.stage}",
                    )
                if plan.target_topic:
                    conversation_state.interview_state.last_focus_area = plan.target_topic

                orchestration_message = build_interview_orchestration_message(
                    config,
                    conversation_state.interview_state,
                    transcript,
                    plan,
                )
            else:
                plan = None
                orchestration_message = _observer_or_panel_guidance(
                    conversation_state,
                    speaker_label,
                    speaker_display_name,
                )
                conversation_state.latest_planner_objective = (
                    f"Acknowledge {speaker_display_name} briefly and return to the candidate."
                )
                conversation_state.latest_planner_reason = "Non-interviewee speaker preserved separately from candidate state."

            reply_messages = build_interview_reply_messages(
                conversation_state.history,
                transcript,
                style,
                orchestration_message,
                speaker_label=speaker_label,
                speaker_role=speaker_role,
                panel_lines=panel_lines,
            )
            print(
                "🧭 Interview stage "
                f"{conversation_state.interview_state.stage} "
                f"kind={(plan.question_kind if plan else 'panel_follow_up')} "
                f"mandatory={len(conversation_state.interview_state.mandatory_questions_asked)}/"
                f"{len(config.mandatory_questions)}"
            )

            if (
                plan
                and is_interviewee
                and plan.question_id == "opening:setup"
                and plan.should_ask_question
                and plan.target_question
            ):
                # Deterministic onboarding: always deliver expectations + proctoring + structure
                # before we ask the opening question. This avoids LLM drift and avoids
                # speech shaping truncating key points in favor of keeping the question.
                conversation_state.history.append({"role": "user", "content": f"[{speaker_label}]: {transcript}"})
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    build_opening_setup_script(transcript, is_coding=getattr(config, "interview_type", "technical") == "coding"),
                    style=style,
                    log_to_transcript=True,
                    add_to_history=True,
                )
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    plan.target_question,
                    style=style,
                    log_to_transcript=True,
                    add_to_history=True,
                )
                mark_question_asked(
                    conversation_state.interview_state,
                    plan.target_question,
                    config.mandatory_questions,
                    tracking_id=plan.question_id,
                )
                conversation_state.last_agent_reply_at = time.time()
                return

            llm_started_at = time.perf_counter()
            reply = await asyncio.to_thread(ask_llm_with_history, reply_messages)
            llm_elapsed_ms = (time.perf_counter() - llm_started_at) * 1000
            print(f"⏱️ LLM completed in {llm_elapsed_ms:.0f}ms using {len(reply_messages)} messages")
            conversation_state.history.append({"role": "user", "content": f"[{speaker_label}]: {transcript}"})

            if plan and plan.should_ask_question and plan.target_question and not getattr(plan, "target_question_is_instruction", False):
                reply = enforce_interviewer_question_quality(reply, plan.target_question)
                if plan.question_id == "opening:setup":
                    reply = enforce_opening_setup_requirements(reply, plan.target_question, is_coding=getattr(config, "interview_type", "technical") == "coding")

            if is_interviewee and candidate_wants_to_stop(transcript):
                conversation_state.interview_state.candidate_wants_to_end = True

            if (
                plan
                and
                plan.should_ask_question
                and plan.target_question
                and plan.question_kind in {"mandatory", "probe", "follow_up", "coding", "closing"}
            ):
                mark_question_asked(
                    conversation_state.interview_state,
                    plan.target_question,
                    config.mandatory_questions,
                    tracking_id=plan.question_id,
                )

            if plan and plan.coding_should_start:
                conversation_state.interview_state.coding_test_started = True
                conversation_state.interview_state.coding_prompt_delivered = True
                write_interview_runtime_state(
                    conversation_state,
                    next_stage=default_upcoming_stage(
                        conversation_state.interview_state.stage,
                        conversation_state.test_mode,
                    ),
                    coding_round_started=True,
                )

            tts_started_at = time.perf_counter()
            await deliver_agent_message(audio_source, conversation_state, reply, style=style)
            tts_elapsed_ms = (time.perf_counter() - tts_started_at) * 1000
            print(f"⏱️ TTS/playback started-completed in {tts_elapsed_ms:.0f}ms")
    except Exception as exc:
        print(f"❌ Interview utterance processing error: {exc}")


async def flush_pending_candidate_transcript(
    participant_identity: str,
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
) -> None:
    if not conversation_state.pending_candidate_transcript:
        return
    if (time.time() - conversation_state.pending_candidate_transcript_at) < CONTINUATION_HOLD_SECONDS:
        return

    transcript = conversation_state.pending_candidate_transcript
    conversation_state.pending_candidate_transcript = ""
    conversation_state.pending_candidate_transcript_at = 0.0
    print(f"⏱️ Flushing held continuation from {participant_identity}: {transcript}")

    now = time.time()
    conversation_state.recent_user_transcripts = [
        (text, timestamp)
        for text, timestamp in conversation_state.recent_user_transcripts
        if (now - timestamp) < config.duplicate_transcript_window_seconds
    ]
    normalized = transcript.strip().lower()
    if any(text == normalized for text, _ in conversation_state.recent_user_transcripts):
        return

    speaker_label, speaker_role, speaker_display_name = _speaker_profile(
        conversation_state,
        participant_identity,
    )
    is_interviewee = speaker_role == "interviewee"
    panel_lines = _participant_panel_lines(conversation_state)

    print(f"📝 {speaker_display_name} ({speaker_role}): {transcript}")
    if conversation_state.transcript_logger:
        conversation_state.transcript_logger.write(speaker_label, transcript)

    if is_interviewee:
        mark_interviewee_activity_if_needed(conversation_state, participant_identity)
    conversation_state.last_user_transcript = normalized
    conversation_state.last_user_transcript_at = now
    conversation_state.recent_user_transcripts.append((normalized, now))
    conversation_state.consecutive_unclear_audio_events = 0

    async with conversation_state.response_lock:
        style = infer_interview_conversation_style(transcript, conversation_state.last_user_state)
        conversation_state.last_user_state = style.user_state
        apply_interview_test_mode_if_needed(conversation_state)
        if is_interviewee:
            update_interview_state(
                config,
                conversation_state.interview_state,
                transcript,
                config.mandatory_questions,
                coding_evaluation_path=CODING_EVALUATION_PATH,
            )
            plan = _choose_plan(
                config,
                conversation_state.interview_state,
                transcript,
            )
            conversation_state.latest_planner_objective = plan.objective
            conversation_state.latest_planner_reason = plan.notes[0] if plan.notes else ""
            previous_stage = conversation_state.interview_state.stage
            if await maybe_complete_test_mode(
                audio_source,
                conversation_state,
                style,
                current_stage=previous_stage,
                next_stage=plan.stage,
            ):
                conversation_state.history.append({"role": "user", "content": f"[{speaker_label}]: {transcript}"})
                return
            transition_to_stage(conversation_state.interview_state, plan.stage)
            write_interview_runtime_state(
                conversation_state,
                next_stage=(
                    plan.stage
                    if previous_stage != plan.stage
                    else default_upcoming_stage(plan.stage, conversation_state.test_mode)
                ),
            )
            if (
                previous_stage != conversation_state.interview_state.stage
                and conversation_state.transcript_logger
            ):
                conversation_state.transcript_logger.write(
                    "System",
                    f"Interview stage changed: {previous_stage} -> {conversation_state.interview_state.stage}",
                )
            if plan.target_topic:
                conversation_state.interview_state.last_focus_area = plan.target_topic

            orchestration_message = build_interview_orchestration_message(
                config,
                conversation_state.interview_state,
                transcript,
                plan,
            )
        else:
            plan = None
            orchestration_message = _observer_or_panel_guidance(
                conversation_state,
                speaker_label,
                speaker_display_name,
            )
            conversation_state.latest_planner_objective = (
                f"Acknowledge {speaker_display_name} briefly and return to the candidate."
            )
            conversation_state.latest_planner_reason = "Non-interviewee speaker preserved separately from candidate state."
        reply_messages = build_interview_reply_messages(
            conversation_state.history,
            transcript,
            style,
            orchestration_message,
            speaker_label=speaker_label,
            speaker_role=speaker_role,
            panel_lines=panel_lines,
        )
        print(
            "🧭 Interview stage "
            f"{conversation_state.interview_state.stage} "
            f"kind={(plan.question_kind if plan else 'panel_follow_up')} "
            f"mandatory={len(conversation_state.interview_state.mandatory_questions_asked)}/"
            f"{len(config.mandatory_questions)}"
        )

        # ── File-based mute guard: candidate clicked "Start Coding" — agent stays silent
        #    unless the candidate is asking a clarifying question.
        #    Mute is lifted automatically when Submit is clicked (mute file is deleted).
        if (
            CODING_MUTED_PATH.exists()
            and is_interviewee
            and not candidate_is_asking_for_clarification(transcript)
            and not looks_like_question(transcript)
        ):
            conversation_state.history.append({"role": "user", "content": f"[{speaker_label}]: {transcript}"})
            return

        llm_started_at = time.perf_counter()
        reply = await asyncio.to_thread(ask_llm_with_history, reply_messages)
        llm_elapsed_ms = (time.perf_counter() - llm_started_at) * 1000
        print(f"⏱️ LLM completed in {llm_elapsed_ms:.0f}ms using {len(reply_messages)} messages")
        conversation_state.history.append({"role": "user", "content": f"[{speaker_label}]: {transcript}"})

        if plan and plan.should_ask_question and plan.target_question and not getattr(plan, "target_question_is_instruction", False):
            reply = enforce_interviewer_question_quality(reply, plan.target_question)

        if is_interviewee and candidate_wants_to_stop(transcript):
            conversation_state.interview_state.candidate_wants_to_end = True

        if (
            plan
            and
            plan.should_ask_question
            and plan.target_question
            and plan.question_kind in {"mandatory", "probe", "follow_up", "coding", "closing"}
        ):
            mark_question_asked(
                conversation_state.interview_state,
                plan.target_question,
                config.mandatory_questions,
                tracking_id=plan.question_id,
            )

        if plan and plan.coding_should_start:
            conversation_state.interview_state.coding_test_started = True
            conversation_state.interview_state.coding_prompt_delivered = True
            write_interview_runtime_state(
                conversation_state,
                next_stage=default_upcoming_stage(
                    conversation_state.interview_state.stage,
                    conversation_state.test_mode,
                ),
                coding_round_started=True,
            )

        tts_started_at = time.perf_counter()
        await deliver_agent_message(audio_source, conversation_state, reply, style=style)
        tts_elapsed_ms = (time.perf_counter() - tts_started_at) * 1000
        print(f"⏱️ TTS/playback started-completed in {tts_elapsed_ms:.0f}ms")


async def process_external_agent_commands(
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
) -> None:
    TECHNICAL_AGENT_QUEUE_DIR.mkdir(parents=True, exist_ok=True)

    while True:
        command_files = sorted(TECHNICAL_AGENT_QUEUE_DIR.glob("*.json"))
        for command_path in command_files:
            try:
                payload = json.loads(command_path.read_text(encoding="utf-8"))
            except Exception as exc:
                print(f"❌ Failed to read technical agent command {command_path.name}: {exc}")
                with suppress(FileNotFoundError):
                    command_path.unlink()
                continue

            created_at = float(payload.get("created_at", 0.0))
            if created_at and created_at < conversation_state.service_started_at - 1:
                with suppress(FileNotFoundError):
                    command_path.unlink()
                continue

            if payload.get("type") != "speak_message":
                with suppress(FileNotFoundError):
                    command_path.unlink()
                continue

            message = str(payload.get("message", "")).strip()
            if not message:
                with suppress(FileNotFoundError):
                    command_path.unlink()
                continue

            if (
                conversation_state.pending_candidate_transcript
                or (time.time() - conversation_state.last_user_transcript_at) < 4.0
                or time.time() < conversation_state.agent_speaking_until
            ):
                continue

            print(f"📨 Processing queued technical discussion: {message}")
            async with conversation_state.response_lock:
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    message,
                    add_to_history=True,
                    log_to_transcript=True,
                )
                write_interview_runtime_state(
                    conversation_state,
                    next_stage=default_upcoming_stage(
                        conversation_state.interview_state.stage,
                        conversation_state.test_mode,
                    ),
                )

            with suppress(FileNotFoundError):
                command_path.unlink()

        await asyncio.sleep(0.6)


async def handle_audio_track(
    track: rtc.Track,
    participant_identity: str,
    audio_source: rtc.AudioSource,
    conversation_state: TechnicalInterviewConversationState,
) -> None:
    print(f"🎧 Listening to {participant_identity}")
    audio_stream = rtc.AudioStream(track)
    speech_chunks: list[AudioChunk] = []
    sample_rate = None
    num_channels = None
    speech_ms = 0.0
    silence_ms = 0.0
    peak_energy = 0
    speaking = False
    pending_tasks = set()
    short_turn_speech_ms = max(config.fast_sentence_min_speech_ms, 2600)
    short_turn_extra_silence_ms = max(config.end_of_turn_silence_ms + 700, 1800)

    async for event in audio_stream:
        await flush_pending_candidate_transcript(
            participant_identity,
            audio_source,
            conversation_state,
        )
        frame = event.frame
        pcm_bytes = _frame_bytes(frame)
        frame_ms = (frame.samples_per_channel / frame.sample_rate) * 1000
        energy = audioop.rms(pcm_bytes, 2)

        if time.time() < conversation_state.agent_speaking_until:
            if speaking:
                speaking = False
                speech_chunks.clear()
                silence_ms = 0.0
                speech_ms = 0.0
                peak_energy = 0
            continue

        if sample_rate is None:
            sample_rate = frame.sample_rate
            num_channels = frame.num_channels

        if energy >= config.vad_rms_threshold:
            mark_interviewee_activity_if_needed(conversation_state, participant_identity)
            if not speaking:
                print(f"🎤 Detected speech from {participant_identity}")
            speaking = True
            silence_ms = 0.0
            speech_ms += frame_ms
            peak_energy = max(peak_energy, energy)
            speech_chunks.append(AudioChunk(pcm_bytes=pcm_bytes, energy=energy, duration_ms=frame_ms))
            continue

        if speaking:
            speech_chunks.append(AudioChunk(pcm_bytes=pcm_bytes, energy=energy, duration_ms=frame_ms))
            silence_ms += frame_ms
            speech_ms += frame_ms
            peak_energy = max(peak_energy, energy)

        effective_end_of_turn_silence_ms = (
            LONG_ANSWER_SILENCE_MS
            if speech_ms >= LONG_ANSWER_SPEECH_MS
            else config.end_of_turn_silence_ms
        )

        fast_sentence_ready = (
            silence_ms >= config.fast_sentence_pause_ms
            and speech_ms >= short_turn_speech_ms
            and speech_ms < LONG_ANSWER_SPEECH_MS
        )
        short_turn_ready = speech_ms < short_turn_speech_ms and silence_ms >= short_turn_extra_silence_ms
        natural_turn_ready = speech_ms >= short_turn_speech_ms and silence_ms >= effective_end_of_turn_silence_ms

        turn_finished = speaking and (
            fast_sentence_ready
            or short_turn_ready
            or natural_turn_ready
            or speech_ms >= config.max_utterance_ms
        )
        if not turn_finished:
            continue

        speaking = False
        trimmed_chunks = list(speech_chunks)
        trailing_silence_ms = 0.0
        while trimmed_chunks and trimmed_chunks[-1].energy < config.vad_rms_threshold:
            trailing_silence_ms += trimmed_chunks[-1].duration_ms
            trimmed_chunks.pop()

        utterance = b"".join(chunk.pcm_bytes for chunk in trimmed_chunks)
        speech_chunks.clear()
        silence_ms = 0.0
        current_speech_ms = speech_ms
        effective_speech_ms = max(current_speech_ms - trailing_silence_ms, 0.0)
        speech_ms = 0.0

        if not utterance or sample_rate is None or num_channels is None:
            peak_energy = 0
            continue

        min_bytes = int(sample_rate * num_channels * 2 * (config.min_speech_ms / 1000))
        if len(utterance) < min_bytes:
            print("ℹ️ Ignoring very short audio segment")
            await register_unclear_audio_event(audio_source, conversation_state)
            peak_energy = 0
            continue

        task = asyncio.create_task(
            process_utterance(
                utterance,
                sample_rate,
                num_channels,
                participant_identity,
                audio_source,
                conversation_state,
                effective_speech_ms,
                peak_energy,
            )
        )
        pending_tasks.add(task)
        peak_energy = 0

        def _cleanup(done_task):
            pending_tasks.discard(done_task)
            with suppress(asyncio.CancelledError):
                error = done_task.exception()
                if error:
                    print(f"❌ Background task error: {error}")

        task.add_done_callback(_cleanup)


async def main() -> None:
    transcript_logger = ConversationLogger.create()
    effective_room = MANIFEST_ROOM or read_session_livekit_room() or config.room_name
    print(
        f"🔌 Connecting technical interviewer pid={os.getpid()} to {config.livekit_url} "
        f"room={effective_room} identity={config.agent_identity}"
    )
    print(f"🧠 Using prompt file {config.prompt_path}")
    print(f"🤖 Using LLM model {config.llm_model}")
    print(f"📝 Conversation transcript log: {transcript_logger.log_path}")

    room = rtc.Room()
    active_tasks = {}
    command_task = None
    resilience_task = None
    audio_source = None
    conversation_state = TechnicalInterviewConversationState(transcript_logger=transcript_logger)
    conversation_state.interview_state.overlap_topics = extract_overlap_topics(
        config.job_description_text,
        config.resume_text,
    )
    conversation_state.interview_state.resume_only_topics = extract_resume_only_topics(
        config.job_description_text,
        config.resume_text,
    )
    conversation_state.interview_state.planned_topics = [
        *conversation_state.interview_state.overlap_topics,
        *conversation_state.interview_state.resume_only_topics,
    ]
    apply_interview_test_mode_if_needed(conversation_state)
    write_interview_runtime_state(
        conversation_state,
        next_stage=default_upcoming_stage(
            conversation_state.interview_state.stage,
            conversation_state.test_mode,
        ),
    )

    async def greet_participant_if_needed(participant_identity: str) -> None:
        if participant_identity == config.agent_identity:
            return
        if participant_identity in conversation_state.greeted_participants:
            return
        if not _participant_drives_interview(conversation_state, participant_identity):
            return
        if audio_source is None or participant_identity not in room.remote_participants:
            return

        conversation_state.greeted_participants.add(participant_identity)
        await asyncio.sleep(config.startup_greeting_delay_seconds)
        if participant_identity not in room.remote_participants:
            return

        async with conversation_state.response_lock:
            apply_interview_test_mode_if_needed(conversation_state)
            bootstrap_plan = build_test_mode_bootstrap_plan(conversation_state)
            if bootstrap_plan and bootstrap_plan.target_question:
                if bootstrap_plan.target_topic:
                    conversation_state.interview_state.last_focus_area = bootstrap_plan.target_topic
                mark_question_asked(
                    conversation_state.interview_state,
                    bootstrap_plan.target_question,
                    config.mandatory_questions,
                    tracking_id=bootstrap_plan.question_id,
                )
                if bootstrap_plan.coding_should_start:
                    conversation_state.interview_state.coding_test_started = True
                    conversation_state.interview_state.coding_prompt_delivered = True
                write_interview_runtime_state(
                    conversation_state,
                    next_stage=default_upcoming_stage(
                        conversation_state.interview_state.stage,
                        conversation_state.test_mode,
                    ),
                    coding_round_started=conversation_state.interview_state.coding_test_started,
                )
                await deliver_agent_message(
                    audio_source,
                    conversation_state,
                    bootstrap_plan.target_question,
                )
            else:
                candidate_name = ""
                for p in room.remote_participants.values():
                    if p.identity == config.candidate_identity:
                        candidate_name = p.name or p.identity.split("_")[0]
                        candidate_name = candidate_name.strip()
                        break
                        
                if candidate_name:
                    greeting = config.startup_greeting.replace("{candidate_name}", candidate_name)
                    greeting = greeting.replace("{Candidate_name}", candidate_name)
                else:
                    greeting = config.startup_greeting.replace("{candidate_name}", "there")
                    greeting = greeting.replace("{Candidate_name}", "There")
                    
                mark_question_asked(
                    conversation_state.interview_state,
                    greeting,
                    config.mandatory_questions,
                    tracking_id="opening:greeting",
                )
                await deliver_agent_message(audio_source, conversation_state, greeting)
        mark_candidate_activity(conversation_state)

    @room.on("participant_connected")
    def on_participant_connected(participant):
        print(f"👤 Participant connected: {participant.identity}")
        if participant.metadata:
            conversation_state.participants[participant.identity] = _participant_meta_from_rtc(participant.metadata)
        if participant.identity != config.agent_identity:
            if _participant_drives_interview(conversation_state, participant.identity):
                mark_candidate_activity(conversation_state)
            if conversation_state.candidate_connection_interrupted and _participant_drives_interview(
                conversation_state,
                participant.identity,
            ):
                asyncio.create_task(
                    resume_after_reconnect_if_needed(
                        room,
                        audio_source,
                        conversation_state,
                        participant.identity,
                    )
                )
            asyncio.create_task(greet_participant_if_needed(participant.identity))

    @room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        if participant.identity == config.agent_identity:
            return
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return
        if (
            _participant_kind_from_rtc(getattr(participant, "metadata", "") or "") == "observer"
            and _room_has_interviewee_remote(room)
        ):
            print(
                f"ℹ️ Skipping observer microphone for interview STT while interviewee is present: "
                f"{participant.identity}"
            )
            return
        task_key = participant.identity
        if task_key in active_tasks:
            return
        active_tasks[task_key] = asyncio.create_task(
            handle_audio_track(track, participant.identity, audio_source, conversation_state)
        )

    @room.on("track_unsubscribed")
    def on_track_unsubscribed(track, publication, participant):
        task = active_tasks.pop(participant.identity, None)
        if task:
            task.cancel()

    @room.on("participant_metadata_changed")
    def on_participant_metadata_changed(participant, _):
        if participant.metadata:
            conversation_state.participants[participant.identity] = _participant_meta_from_rtc(participant.metadata)

    @room.on("participant_disconnected")
    def on_participant_disconnected(participant):
        if participant.identity == config.agent_identity:
            return
        print(f"👋 Participant disconnected: {participant.identity}")
        was_interviewee = _participant_drives_interview(conversation_state, participant.identity)
        conversation_state.participants.pop(participant.identity, None)
        if was_interviewee:
            conversation_state.candidate_connection_interrupted = True
            conversation_state.last_candidate_disconnect_at = time.time()
        if participant.identity in conversation_state.greeted_participants:
            conversation_state.greeted_participants.remove(participant.identity)

    token = create_agent_token(effective_room)
    await room.connect(config.livekit_url, token)
    print("✅ Technical interviewer joined room")

    audio_source = rtc.AudioSource(config.tts_sample_rate, config.tts_channels)
    local_track = rtc.LocalAudioTrack.create_audio_track("agent-voice", audio_source)
    publish_options = rtc.TrackPublishOptions()
    publish_options.source = rtc.TrackSource.SOURCE_MICROPHONE
    await room.local_participant.publish_track(local_track, publish_options)
    print("🔊 Interviewer audio track published")
    command_task = asyncio.create_task(
        process_external_agent_commands(audio_source, conversation_state)
    )
    resilience_task = asyncio.create_task(
        process_interview_resilience(room, audio_source, conversation_state)
    )
    write_interview_runtime_state(
        conversation_state,
        next_stage=default_upcoming_stage(
            conversation_state.interview_state.stage,
            conversation_state.test_mode,
        ),
    )

    conversation_state.participants[config.agent_identity] = {
        "participant_kind": "agent",
        "role": "interviewer",
        "label": os.getenv("INTERVIEW_AGENT_DISPLAY_NAME", "").strip() or "Alex",
    }
    for participant in room.remote_participants.values():
        if participant.metadata:
            conversation_state.participants[participant.identity] = _participant_meta_from_rtc(participant.metadata)
        if participant.identity != config.agent_identity:
            asyncio.create_task(greet_participant_if_needed(participant.identity))

    print("✅ Technical interviewer ready")

    try:
        while True:
            await asyncio.sleep(1)
    finally:
        if resilience_task:
            resilience_task.cancel()
        if command_task:
            command_task.cancel()
        for task in active_tasks.values():
            task.cancel()
        await room.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
