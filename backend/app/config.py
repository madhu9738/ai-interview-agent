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
    max_utterance_ms: int
    min_peak_rms: int
    duplicate_transcript_window_seconds: float
    short_acknowledgement_window_seconds: float
    reply_min_seconds: float
    reply_seconds_per_word: float
    reply_trailing_silence_seconds: float
    startup_greeting: str
    startup_greeting_delay_seconds: float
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
            _get_env("END_OF_TURN_SILENCE_MS", speech.get("end_of_turn_silence_ms", 1200))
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
                timing.get("reply_trailing_silence_seconds", 0.75),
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
        system_prompt=system_prompt,
        prompt_path=prompt_path,
        config_path=config_path,
    )
