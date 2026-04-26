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

from .conversation_support import (
    ConversationStyle,
    build_reply_messages,
    infer_conversation_style,
    normalize_spoken_reply,
    shape_reply_for_speech,
)
from .config import ROOT_DIR, load_app_config, read_session_livekit_room
from .speech_support import stream_speech, speech_to_text


config = load_app_config()
groq_client = Groq(api_key=config.llm_provider_api_key)
CONVERSATION_LOG_DIR = ROOT_DIR / "logs" / "conversations"
SHORT_ACKNOWLEDGEMENTS = {
    "thank you",
    "thank you.",
}


def create_agent_token(room_name: str | None = None) -> str:
    if not config.livekit_api_key or not config.livekit_api_secret:
        raise RuntimeError("LIVEKIT_API_KEY or LIVEKIT_API_SECRET is missing")

    resolved_room = room_name or read_session_livekit_room() or config.room_name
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
    )
    return (response.choices[0].message.content or "").strip()


def build_initial_history() -> list[dict]:
    history = [{"role": "system", "content": config.system_prompt}]

    interview_context_parts = []
    if config.mandatory_questions:
        interview_context_parts.append(
            "Mandatory questions to cover during the session:\n- "
            + "\n- ".join(config.mandatory_questions)
        )
    if config.job_description_text:
        interview_context_parts.append(
            "Job description context:\n" + config.job_description_text
        )
    if config.resume_text:
        interview_context_parts.append(
            "Candidate resume context:\n" + config.resume_text
        )

    if interview_context_parts:
        history.append(
            {
                "role": "system",
                "content": (
                    "Use the following interview context to guide questioning, "
                    "follow-ups, and evaluation.\n\n"
                    + "\n\n".join(interview_context_parts)
                ),
            }
        )

    return history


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


async def deliver_agent_message(
    audio_source: rtc.AudioSource,
    conversation_state: "ConversationState",
    text: str,
    style: ConversationStyle | None = None,
    *,
    log_to_transcript: bool = True,
    add_to_history: bool = True,
) -> None:
    if not text:
        return

    spoken_text = (
        shape_reply_for_speech(text, style)
        if style
        else normalize_spoken_reply(text)
    )

    if add_to_history:
        conversation_state.history.append({"role": "assistant", "content": spoken_text})

    print(f"🗣️ Agent reply: {spoken_text}")
    try:
        if style:
            print(
                "🎚️ TTS style "
                f"emotion={style.tts_emotion} speed={style.tts_speed}"
            )
    except Exception as exc:
        print(f"❌ TTS error: {exc}")
        return

    conversation_state.last_agent_reply_at = time.time()
    conversation_state.agent_speaking_until = float("inf")
    if log_to_transcript and conversation_state.transcript_logger:
        conversation_state.transcript_logger.write("Agent", spoken_text)
    try:
        await stream_speech(audio_source, spoken_text, config, style)
    finally:
        conversation_state.agent_speaking_until = (
            time.time() + config.reply_trailing_silence_seconds
        )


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
    history: list[dict] = field(default_factory=build_initial_history)
    agent_speaking_until: float = 0.0
    last_agent_reply_at: float = 0.0
    last_user_transcript: str = ""
    last_user_transcript_at: float = 0.0
    last_user_state: str = "neutral"
    recent_user_transcripts: list[tuple[str, float]] = field(default_factory=list)
    transcript_logger: ConversationLogger | None = None
    greeted_participants: set[str] = field(default_factory=set)
    participants: dict[str, dict] = field(default_factory=dict) # identity -> metadata_dict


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
    participant_info = conversation_state.participants.get(participant_identity, {})
    speaker_name = participant_info.get("label") or participant_identity
    speaker_role = participant_info.get("participant_kind") or "interviewee"
    try:
        transcript = await speech_to_text(
            utterance,
            sample_rate,
            num_channels,
            groq_client,
            config,
        )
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

        print(f"📝 {speaker_name} ({speaker_role}): {transcript}")
        if conversation_state.transcript_logger:
            conversation_state.transcript_logger.write(speaker_name, transcript)

        conversation_state.last_user_transcript = normalized
        conversation_state.last_user_transcript_at = now
        conversation_state.recent_user_transcripts.append((normalized, now))

        async with conversation_state.response_lock:
            print("🤖 Generating reply...")
            style = infer_conversation_style(transcript, conversation_state.last_user_state)
            conversation_state.last_user_state = style.user_state
            print(
                "🧭 Conversation style "
                f"state={style.user_state} tone={style.tone} humor={'yes' if style.humor_allowed else 'no'}"
            )
            panel_members = [
                f"{p.get('label', 'Unknown')} ({p.get('participant_kind', 'guest')})"
                for ident, p in conversation_state.participants.items()
                if p.get("participant_kind") != "agent"
            ]
            panel_info = "Active participants in the room:\n- " + "\n- ".join(panel_members) if panel_members else ""
            
            reply_messages = build_reply_messages(
                conversation_state.history, 
                transcript, 
                style, 
                speaker_name=speaker_name,
                speaker_role=speaker_role,
                panel_info=panel_info
            )
            reply = await asyncio.to_thread(ask_llm_with_history, reply_messages)
            conversation_state.history.append({"role": "user", "content": f"[{speaker_name}]: {transcript}"})
            await deliver_agent_message(audio_source, conversation_state, reply, style=style)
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
    speech_chunks: list[AudioChunk] = []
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
                peak_energy = 0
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
            speech_chunks.append(AudioChunk(pcm_bytes=pcm_bytes, energy=energy, duration_ms=frame_ms))
            continue

        if speaking:
            speech_chunks.append(AudioChunk(pcm_bytes=pcm_bytes, energy=energy, duration_ms=frame_ms))
            silence_ms += frame_ms
            speech_ms += frame_ms
            peak_energy = max(peak_energy, energy)

        turn_finished = speaking and (
            (
                silence_ms >= config.fast_sentence_pause_ms
                and speech_ms >= config.fast_sentence_min_speech_ms
            )
            or
            silence_ms >= config.end_of_turn_silence_ms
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

        min_bytes = int(
            sample_rate * num_channels * 2 * (config.min_speech_ms / 1000)
        )
        if len(utterance) < min_bytes:
            print("ℹ️ Ignoring very short audio segment")
            peak_energy = 0
            continue

        print(
            "⚡ Finalized utterance "
            f"speech={effective_speech_ms:.0f}ms silence_trimmed={trailing_silence_ms:.0f}ms"
        )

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
    effective_room = read_session_livekit_room() or config.room_name
    print(
        f"🔌 Connecting agent pid={os.getpid()} to {config.livekit_url} "
        f"room={effective_room} identity={config.agent_identity}"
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
        if participant_identity not in room.remote_participants:
            return

        participant = room.remote_participants.get(participant_identity)
        if participant and participant.metadata:
            try:
                conversation_state.participants[participant_identity] = json.loads(participant.metadata)
            except Exception:
                pass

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
        if participant.metadata:
            try:
                conversation_state.participants[participant.identity] = json.loads(participant.metadata)
            except Exception:
                pass
        if participant.identity != config.agent_identity:
            asyncio.create_task(greet_participant_if_needed(participant.identity))

    @room.on("participant_metadata_changed")
    def on_participant_metadata_changed(participant, _):
        if participant.metadata:
            try:
                conversation_state.participants[participant.identity] = json.loads(participant.metadata)
            except Exception:
                pass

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

    token = create_agent_token(effective_room)
    await room.connect(config.livekit_url, token)
    print("✅ Agent joined room")

    # Register self in participants
    conversation_state.participants[config.agent_identity] = {
        "label": "Alex",
        "participant_kind": "agent"
    }

    audio_source = rtc.AudioSource(config.tts_sample_rate, config.tts_channels)
    local_track = rtc.LocalAudioTrack.create_audio_track("agent-voice", audio_source)
    publish_options = rtc.TrackPublishOptions()
    publish_options.source = rtc.TrackSource.SOURCE_MICROPHONE
    await room.local_participant.publish_track(local_track, publish_options)
    print("🔊 Agent audio track published")

    for identity, participant in room.remote_participants.items():
        print(f"👤 Existing participant: {identity}")
        if participant.metadata:
            try:
                conversation_state.participants[identity] = json.loads(participant.metadata)
            except Exception:
                pass
        if identity != config.agent_identity:
            asyncio.create_task(greet_participant_if_needed(identity))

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
