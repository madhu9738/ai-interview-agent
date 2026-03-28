import asyncio
import audioop
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import wave
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import jwt
from groq import Groq
from livekit import rtc

from .config import ROOT_DIR, load_app_config


config = load_app_config()
groq_client = Groq(api_key=config.llm_provider_api_key)
CONVERSATION_LOG_DIR = ROOT_DIR / "logs" / "conversations"
SHORT_ACKNOWLEDGEMENTS = {
    "thank you",
    "thank you.",
}


def create_agent_token() -> str:
    if not config.livekit_api_key or not config.livekit_api_secret:
        raise RuntimeError("LIVEKIT_API_KEY or LIVEKIT_API_SECRET is missing")

    now = int(time.time())
    payload = {
        "iss": config.livekit_api_key,
        "sub": config.agent_identity,
        "iat": now,
        "exp": now + 3600,
        "video": {
            "roomJoin": True,
            "room": config.room_name,
            "canPublish": True,
            "canSubscribe": True,
        },
    }
    return jwt.encode(payload, config.livekit_api_secret, algorithm="HS256")


def _frame_bytes(frame: rtc.AudioFrame) -> bytes:
    data = frame.data
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    with suppress(TypeError):
        return memoryview(data).cast("B").tobytes()
    return bytes(data)


def _write_wav(audio_bytes: bytes, sample_rate: int, num_channels: int) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
        temp_path = temp_file.name
    with wave.open(temp_path, "wb") as wav_file:
        wav_file.setnchannels(num_channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio_bytes)
    return temp_path


def _speech_to_text_sync(audio_bytes: bytes, sample_rate: int, num_channels: int) -> str:
    temp_path = _write_wav(audio_bytes, sample_rate, num_channels)
    try:
        with open(temp_path, "rb") as audio_file:
            transcription = groq_client.audio.transcriptions.create(
                file=audio_file,
                model=config.stt_model,
                language=config.stt_language,
                prompt="Transcribe this as spoken English only. Do not translate.",
            )
        return (transcription.text or "").strip()
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temp_path)


async def speech_to_text(audio_bytes: bytes, sample_rate: int, num_channels: int) -> str:
    return await asyncio.to_thread(_speech_to_text_sync, audio_bytes, sample_rate, num_channels)


def ask_llm_with_history(history: list[dict]) -> str:
    response = groq_client.chat.completions.create(
        messages=history,
        model=config.llm_model,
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


def _cartesia_request_payload(text: str) -> dict:
    return {
        "model_id": config.tts_model_id,
        "transcript": text,
        "voice": {"mode": "id", "id": config.tts_voice_id},
        "output_format": {
            "container": "raw",
            "encoding": "pcm_s16le",
            "sample_rate": config.tts_sample_rate,
        },
        "language": config.tts_language,
    }


def _synthesize_speech_sync(text: str) -> bytes:
    if not config.tts_api_key:
        raise RuntimeError("CARTESIA_API_KEY is missing")

    request = urllib.request.Request(
        url="https://api.cartesia.ai/tts/bytes",
        data=json.dumps(_cartesia_request_payload(text)).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.tts_api_key}",
            "Cartesia-Version": config.cartesia_version,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Cartesia TTS failed with HTTP {exc.code}: {details}") from exc


async def synthesize_speech(text: str) -> bytes:
    return await asyncio.to_thread(_synthesize_speech_sync, text)


async def publish_pcm(audio_source: rtc.AudioSource, pcm_bytes: bytes) -> None:
    bytes_per_sample = 2
    chunk_samples = int(config.tts_sample_rate * 0.02)
    chunk_size = chunk_samples * bytes_per_sample * config.tts_channels

    for start in range(0, len(pcm_bytes), chunk_size):
        chunk = pcm_bytes[start : start + chunk_size]
        if len(chunk) < bytes_per_sample * config.tts_channels:
            continue
        samples_per_channel = len(chunk) // (bytes_per_sample * config.tts_channels)
        frame = rtc.AudioFrame(
            data=chunk,
            sample_rate=config.tts_sample_rate,
            num_channels=config.tts_channels,
            samples_per_channel=samples_per_channel,
        )
        await audio_source.capture_frame(frame)
        await asyncio.sleep(samples_per_channel / config.tts_sample_rate)


async def speak_text(audio_source: rtc.AudioSource, text: str) -> None:
    if not text:
        return
    print(f"🗣️ Agent reply: {text}")
    try:
        audio_bytes = await synthesize_speech(text)
        print(f"🔉 Synthesized {len(audio_bytes)} bytes of audio")
        await publish_pcm(audio_source, audio_bytes)
    except Exception as exc:
        print(f"❌ TTS error: {exc}")


async def deliver_agent_message(
    audio_source: rtc.AudioSource,
    conversation_state: "ConversationState",
    text: str,
    *,
    log_to_transcript: bool = True,
    add_to_history: bool = True,
) -> None:
    if not text:
        return

    if add_to_history:
        conversation_state.history.append({"role": "assistant", "content": text})
    if log_to_transcript and conversation_state.transcript_logger:
        conversation_state.transcript_logger.write("Agent", text)

    estimated_duration = max(
        config.reply_min_seconds,
        len(text.split()) * config.reply_seconds_per_word,
    )
    conversation_state.last_agent_reply_at = time.time()
    conversation_state.agent_speaking_until = (
        conversation_state.last_agent_reply_at
        + estimated_duration
        + config.reply_trailing_silence_seconds
    )
    await speak_text(audio_source, text)


@dataclass
class ConversationLogger:
    log_path: Path

    @classmethod
    def create(cls) -> "ConversationLogger":
        CONVERSATION_LOG_DIR.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_path = CONVERSATION_LOG_DIR / f"conversation-{timestamp}.log"
        log_path.write_text("", encoding="utf-8")
        return cls(log_path=log_path)

    def write(self, speaker: str, message: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(f"[{timestamp}] {speaker}: {message}\n")


@dataclass
class ConversationState:
    response_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    history: list[dict] = field(
        default_factory=lambda: [{"role": "system", "content": config.system_prompt}]
    )
    agent_speaking_until: float = 0.0
    last_agent_reply_at: float = 0.0
    last_user_transcript: str = ""
    last_user_transcript_at: float = 0.0
    recent_user_transcripts: list[tuple[str, float]] = field(default_factory=list)
    transcript_logger: ConversationLogger | None = None
    greeted_participants: set[str] = field(default_factory=set)


async def process_utterance(
    utterance: bytes,
    sample_rate: int,
    num_channels: int,
    participant_identity: str,
    audio_source: rtc.AudioSource,
    conversation_state: ConversationState,
    speech_duration_ms: float,
    peak_energy: int,
) -> None:
    try:
        transcript = await speech_to_text(utterance, sample_rate, num_channels)
        if not transcript:
            print(f"🫥 No transcript produced for {participant_identity}")
            return
        if not is_mostly_ascii(transcript):
            print("ℹ️ Ignoring non-English transcript")
            return

        normalized = transcript.strip().lower()
        now = time.time()
        if not normalized:
            print("ℹ️ Ignoring empty normalized transcript")
            return

        if peak_energy < config.min_peak_rms:
            print(f"ℹ️ Ignoring low-energy transcript: {transcript}")
            return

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

        print(f"📝 {participant_identity}: {transcript}")
        if conversation_state.transcript_logger:
            conversation_state.transcript_logger.write("Candidate", transcript)

        conversation_state.last_user_transcript = normalized
        conversation_state.last_user_transcript_at = now
        conversation_state.recent_user_transcripts.append((normalized, now))

        async with conversation_state.response_lock:
            print("🤖 Generating reply...")
            conversation_state.history.append({"role": "user", "content": transcript})
            reply = await asyncio.to_thread(ask_llm_with_history, conversation_state.history)
            await deliver_agent_message(audio_source, conversation_state, reply)
    except Exception as exc:
        print(f"❌ Utterance processing error: {exc}")


async def handle_audio_track(
    track: rtc.Track,
    participant_identity: str,
    audio_source: rtc.AudioSource,
    conversation_state: ConversationState,
) -> None:
    print(f"🎧 Listening to {participant_identity}")
    audio_stream = rtc.AudioStream(track)
    speech_chunks = []
    sample_rate = None
    num_channels = None
    speech_ms = 0.0
    silence_ms = 0.0
    peak_energy = 0
    speaking = False
    pending_tasks = set()

    async for event in audio_stream:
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
            continue

        if sample_rate is None:
            sample_rate = frame.sample_rate
            num_channels = frame.num_channels

        if energy >= config.vad_rms_threshold:
            if not speaking:
                print(f"🎤 Detected speech from {participant_identity}")
            speaking = True
            silence_ms = 0.0
            speech_ms += frame_ms
            peak_energy = max(peak_energy, energy)
            speech_chunks.append(pcm_bytes)
            continue

        if speaking:
            speech_chunks.append(pcm_bytes)
            silence_ms += frame_ms
            speech_ms += frame_ms
            peak_energy = max(peak_energy, energy)

        turn_finished = speaking and (
            silence_ms >= config.end_of_turn_silence_ms
            or speech_ms >= config.max_utterance_ms
        )
        if not turn_finished:
            continue

        speaking = False
        utterance = b"".join(speech_chunks)
        speech_chunks.clear()
        silence_ms = 0.0
        current_speech_ms = speech_ms
        speech_ms = 0.0

        if not utterance or sample_rate is None or num_channels is None:
            continue

        min_bytes = int(sample_rate * num_channels * 2 * (config.min_speech_ms / 1000))
        if len(utterance) < min_bytes:
            print("ℹ️ Ignoring very short audio segment")
            continue

        task = asyncio.create_task(
            process_utterance(
                utterance,
                sample_rate,
                num_channels,
                participant_identity,
                audio_source,
                conversation_state,
                current_speech_ms,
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
    print(
        f"🔌 Connecting agent pid={os.getpid()} to {config.livekit_url} "
        f"room={config.room_name} identity={config.agent_identity}"
    )
    print(f"🧠 Using prompt file {config.prompt_path}")
    print(f"🤖 Using LLM model {config.llm_model}")
    print(f"📝 Conversation transcript log: {transcript_logger.log_path}")

    room = rtc.Room()
    active_tasks = {}
    audio_source = None
    conversation_state = ConversationState(transcript_logger=transcript_logger)

    async def greet_participant_if_needed(participant_identity: str) -> None:
        if participant_identity == config.agent_identity:
            return
        if participant_identity in conversation_state.greeted_participants:
            return
        if audio_source is None:
            return
        if participant_identity not in room.remote_participants:
            return

        conversation_state.greeted_participants.add(participant_identity)
        await asyncio.sleep(config.startup_greeting_delay_seconds)

        if participant_identity not in room.remote_participants:
            return

        async with conversation_state.response_lock:
            print(f"👋 Greeting {participant_identity}")
            await deliver_agent_message(
                audio_source,
                conversation_state,
                config.startup_greeting,
            )

    @room.on("participant_connected")
    def on_participant_connected(participant):
        print(f"👤 Participant connected: {participant.identity}")
        if participant.identity != config.agent_identity:
            asyncio.create_task(greet_participant_if_needed(participant.identity))

    @room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        if participant.identity == config.agent_identity:
            return
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return
        task_key = participant.identity
        if task_key in active_tasks:
            print(f"ℹ️ Already listening to {participant.identity}, skipping duplicate subscription")
            return
        active_tasks[task_key] = asyncio.create_task(
            handle_audio_track(track, participant.identity, audio_source, conversation_state)
        )

    @room.on("track_unsubscribed")
    def on_track_unsubscribed(track, publication, participant):
        task = active_tasks.pop(participant.identity, None)
        if task:
            task.cancel()
        print(f"👋 Stopped listening to {participant.identity}")

    token = create_agent_token()
    await room.connect(config.livekit_url, token)
    print("✅ Agent joined room")

    audio_source = rtc.AudioSource(config.tts_sample_rate, config.tts_channels)
    local_track = rtc.LocalAudioTrack.create_audio_track("agent-voice", audio_source)
    publish_options = rtc.TrackPublishOptions()
    publish_options.source = rtc.TrackSource.SOURCE_MICROPHONE
    await room.local_participant.publish_track(local_track, publish_options)
    print("🔊 Agent audio track published")

    for participant in room.remote_participants.values():
        print(f"👤 Existing participant: {participant.identity}")
        if participant.identity != config.agent_identity:
            asyncio.create_task(greet_participant_if_needed(participant.identity))

    print("✅ Agent ready for conversation")

    try:
        while True:
            await asyncio.sleep(1)
    finally:
        for task in active_tasks.values():
            task.cancel()
        await room.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
