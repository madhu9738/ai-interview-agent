import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
DEFAULT_ENV_PATH = ROOT_DIR / ".env"
DEFAULT_CONFIG_PATH = BACKEND_DIR / "config" / "agent.json"

load_dotenv(DEFAULT_ENV_PATH)


@dataclass
class AppConfig:
    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    room_name: str
    candidate_identity: str
    agent_identity: str
    llm_provider_api_key: str
    llm_model: str
    stt_model: str
    stt_language: str
    tts_api_key: str
    tts_model_id: str
    tts_voice_id: str
    tts_language: str
    tts_sample_rate: int
    tts_channels: int
    cartesia_version: str
    vad_rms_threshold: int
    min_speech_ms: int
    end_of_turn_silence_ms: int
    fast_sentence_pause_ms: int
    fast_sentence_min_speech_ms: int
    max_utterance_ms: int
    min_peak_rms: int
    duplicate_transcript_window_seconds: float
    short_acknowledgement_window_seconds: float
    reply_min_seconds: float
    reply_seconds_per_word: float
    reply_trailing_silence_seconds: float
    startup_greeting: str
    startup_greeting_delay_seconds: float
    mandatory_questions_path: Path | None
    mandatory_questions: list[str]
    coding_test_path: Path | None
    coding_test_text: str
    job_description_path: Path | None
    job_description_text: str
    resume_path: Path | None
    resume_text: str
    interview_target_min_minutes: int
    interview_target_max_minutes: int
    interview_type: str
    system_prompt: str
    prompt_path: Path
    config_path: Path


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _resolve_path(base_dir: Path, raw_path: str) -> Path:
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (base_dir / path).resolve()


def _get_env(name: str, default=None):
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _read_optional_text(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def _read_optional_lines(path: Path | None) -> list[str]:
    if not path or not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def load_app_config() -> AppConfig:
    config_path = _resolve_path(
        ROOT_DIR,
        _get_env("AGENT_CONFIG_PATH", str(DEFAULT_CONFIG_PATH)),
    )
    config_data = _read_json(config_path)

    prompt_path = _resolve_path(config_path.parent, config_data["prompt_path"])
    system_prompt = prompt_path.read_text(encoding="utf-8").strip()

    livekit = config_data.get("livekit", {})
    speech = config_data.get("speech", {})
    llm = config_data.get("llm", {})
    tts = config_data.get("tts", {})
    timing = config_data.get("timing", {})
    conversation = config_data.get("conversation", {})
    interview = config_data.get("interview", {})
    
    interview_type = _get_env("INTERVIEW_TYPE", interview.get("type", "full"))
    target_max_default = 15 if interview_type == "coding" else 30

    mandatory_questions_path_raw = _get_env(
        "MANDATORY_QUESTIONS_PATH",
        interview.get("mandatory_questions_path"),
    )
    mandatory_questions_path = (
        _resolve_path(config_path.parent, mandatory_questions_path_raw)
        if mandatory_questions_path_raw
        else None
    )

    job_description_path_raw = _get_env(
        "JOB_DESCRIPTION_PATH",
        interview.get("job_description_path"),
    )
    job_description_path = (
        _resolve_path(config_path.parent, job_description_path_raw)
        if job_description_path_raw
        else None
    )

    resume_path_raw = _get_env(
        "RESUME_PATH",
        interview.get("resume_path"),
    )
    resume_path = (
        _resolve_path(config_path.parent, resume_path_raw)
        if resume_path_raw
        else None
    )

    coding_test_path_raw = _get_env(
        "CODING_TEST_PATH",
        interview.get("coding_test_path"),
    )
    coding_test_path = (
        _resolve_path(config_path.parent, coding_test_path_raw)
        if coding_test_path_raw
        else None
    )

    return AppConfig(
        livekit_url=_get_env("LIVEKIT_URL", livekit.get("url", "ws://localhost:7880")),
        livekit_api_key=_get_env("LIVEKIT_API_KEY", ""),
        livekit_api_secret=_get_env("LIVEKIT_API_SECRET", ""),
        room_name=_get_env("LIVEKIT_ROOM", livekit.get("room_name", "interview-room")),
        candidate_identity=_get_env(
            "LIVEKIT_CANDIDATE_IDENTITY",
            livekit.get("candidate_identity", "candidate1"),
        ),
        agent_identity=_get_env(
            "LIVEKIT_AGENT_IDENTITY",
            livekit.get("agent_identity", "interview-agent"),
        ),
        llm_provider_api_key=_get_env("GROQ_API_KEY", ""),
        llm_model=_get_env("LLM_MODEL", llm.get("model", "openai/gpt-oss-120b")),
        stt_model=_get_env("STT_MODEL", speech.get("stt_model", "whisper-large-v3")),
        stt_language=_get_env("STT_LANGUAGE", speech.get("stt_language", "en")),
        tts_api_key=_get_env("CARTESIA_API_KEY", ""),
        tts_model_id=_get_env("CARTESIA_MODEL_ID", tts.get("model_id", "sonic-3")),
        tts_voice_id=_get_env(
            "CARTESIA_VOICE_ID",
            tts.get("voice_id", "f786b574-daa5-4673-aa0c-cbe3e8534c02"),
        ),
        tts_language=_get_env("TTS_LANGUAGE", tts.get("language", "en")),
        tts_sample_rate=int(_get_env("TTS_SAMPLE_RATE", tts.get("sample_rate", 24000))),
        tts_channels=int(_get_env("TTS_CHANNELS", tts.get("channels", 1))),
        cartesia_version=_get_env(
            "CARTESIA_VERSION",
            tts.get("cartesia_version", "2025-04-16"),
        ),
        vad_rms_threshold=int(_get_env("VAD_RMS_THRESHOLD", speech.get("vad_rms_threshold", 500))),
        min_speech_ms=int(_get_env("MIN_SPEECH_MS", speech.get("min_speech_ms", 600))),
        end_of_turn_silence_ms=int(
            _get_env("END_OF_TURN_SILENCE_MS", speech.get("end_of_turn_silence_ms", 850))
        ),
        fast_sentence_pause_ms=int(
            _get_env(
                "FAST_SENTENCE_PAUSE_MS",
                speech.get("fast_sentence_pause_ms", 450),
            )
        ),
        fast_sentence_min_speech_ms=int(
            _get_env(
                "FAST_SENTENCE_MIN_SPEECH_MS",
                speech.get("fast_sentence_min_speech_ms", 900),
            )
        ),
        max_utterance_ms=int(_get_env("MAX_UTTERANCE_MS", speech.get("max_utterance_ms", 15000))),
        min_peak_rms=int(_get_env("MIN_PEAK_RMS", speech.get("min_peak_rms", 650))),
        duplicate_transcript_window_seconds=float(
            _get_env(
                "DUPLICATE_TRANSCRIPT_WINDOW_SECONDS",
                speech.get("duplicate_transcript_window_seconds", 12),
            )
        ),
        short_acknowledgement_window_seconds=float(
            _get_env(
                "SHORT_ACKNOWLEDGEMENT_WINDOW_SECONDS",
                speech.get("short_acknowledgement_window_seconds", 8),
            )
        ),
        reply_min_seconds=float(_get_env("REPLY_MIN_SECONDS", timing.get("reply_min_seconds", 2.0))),
        reply_seconds_per_word=float(
            _get_env("REPLY_SECONDS_PER_WORD", timing.get("reply_seconds_per_word", 0.42))
        ),
        reply_trailing_silence_seconds=float(
            _get_env(
                "REPLY_TRAILING_SILENCE_SECONDS",
                timing.get("reply_trailing_silence_seconds", 0.18),
            )
        ),
        startup_greeting=_get_env(
            "STARTUP_GREETING",
            conversation.get(
                "startup_greeting",
                "Hi, good day! I am Alex. What can we chat about today?",
            ),
        ),
        startup_greeting_delay_seconds=float(
            _get_env(
                "STARTUP_GREETING_DELAY_SECONDS",
                conversation.get("startup_greeting_delay_seconds", 1.5),
            )
        ),
        mandatory_questions_path=mandatory_questions_path,
        mandatory_questions=_read_optional_lines(mandatory_questions_path),
        coding_test_path=coding_test_path,
        coding_test_text=_read_optional_text(coding_test_path),
        job_description_path=job_description_path,
        job_description_text=_read_optional_text(job_description_path),
        resume_path=resume_path,
        resume_text=_read_optional_text(resume_path),
        interview_target_min_minutes=int(
            _get_env(
                "INTERVIEW_TARGET_MIN_MINUTES",
                interview.get("target_min_minutes", target_max_default // 2),
            )
        ),
        interview_target_max_minutes=int(
            _get_env(
                "INTERVIEW_TARGET_MAX_MINUTES",
                interview.get("target_max_minutes", target_max_default),
            )
        ),
        interview_type=interview_type,
        system_prompt=system_prompt,
        prompt_path=prompt_path,
        config_path=config_path,
    )


LIVEKIT_ROOM_SESSION_PATH = ROOT_DIR / "runtime" / "livekit_room_session.json"


def read_session_livekit_room() -> str | None:
    """Room id written by POST /interview/room-session for the interviewer process to join."""
    path = LIVEKIT_ROOM_SESSION_PATH
    if not path.exists():
        return None
    try:
        data = _read_json(path)
        name = str(data.get("room", "")).strip()
        return name or None
    except Exception:
        return None
