from __future__ import annotations

import asyncio
import base64
import json
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from contextlib import suppress
from pathlib import Path

from livekit import rtc

from .conversation_support import ConversationStyle


def write_wav(audio_bytes: bytes, sample_rate: int, num_channels: int) -> str:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
        temp_path = temp_file.name
    with wave.open(temp_path, "wb") as wav_file:
        wav_file.setnchannels(num_channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio_bytes)
    return temp_path


def speech_to_text_sync(audio_bytes: bytes, sample_rate: int, num_channels: int, groq_client, config) -> str:
    temp_path = write_wav(audio_bytes, sample_rate, num_channels)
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
            Path(temp_path).unlink()


async def speech_to_text(audio_bytes: bytes, sample_rate: int, num_channels: int, groq_client, config) -> str:
    return await asyncio.to_thread(
        speech_to_text_sync,
        audio_bytes,
        sample_rate,
        num_channels,
        groq_client,
        config,
    )


def cartesia_request_payload(text: str, config, style: ConversationStyle | None = None) -> dict:
    generation_config = {
        "volume": 1.0,
        "speed": style.tts_speed if style else 1.0,
        "emotion": style.tts_emotion if style else "neutral",
    }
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
        "generation_config": generation_config,
    }


def synthesize_speech_sync(text: str, config, style: ConversationStyle | None = None) -> bytes:
    if not config.tts_api_key:
        raise RuntimeError("CARTESIA_API_KEY is missing")

    request = urllib.request.Request(
        url="https://api.cartesia.ai/tts/bytes",
        data=json.dumps(cartesia_request_payload(text, config, style)).encode("utf-8"),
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


async def synthesize_speech(text: str, config, style: ConversationStyle | None = None) -> bytes:
    return await asyncio.to_thread(synthesize_speech_sync, text, config, style)


async def publish_pcm(audio_source: rtc.AudioSource, pcm_bytes: bytes, config) -> None:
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


async def stream_speech(audio_source: rtc.AudioSource, text: str, config, style: ConversationStyle | None = None) -> None:
    try:
        import websockets
    except ImportError:
        audio_bytes = await synthesize_speech(text, config, style)
        await publish_pcm(audio_source, audio_bytes, config)
        return

    params = urllib.parse.urlencode(
        {
            "api_key": config.tts_api_key,
            "cartesia_version": config.cartesia_version,
        }
    )
    websocket_url = f"wss://api.cartesia.ai/tts/websocket?{params}"
    request_payload = cartesia_request_payload(text, config, style)
    request_payload["context_id"] = str(uuid.uuid4())
    request_payload["continue"] = False

    async with websockets.connect(websocket_url, max_size=None) as websocket:
        await websocket.send(json.dumps(request_payload))
        async for message in websocket:
            event = json.loads(message)
            event_type = event.get("type")
            if event_type == "chunk":
                audio_chunk = base64.b64decode(event["data"])
                if not audio_chunk:
                    continue
                bytes_per_sample = 2
                samples_per_channel = len(audio_chunk) // (bytes_per_sample * config.tts_channels)
                if samples_per_channel <= 0:
                    continue
                frame = rtc.AudioFrame(
                    data=audio_chunk,
                    sample_rate=config.tts_sample_rate,
                    num_channels=config.tts_channels,
                    samples_per_channel=samples_per_channel,
                )
                await audio_source.capture_frame(frame)
            elif event_type == "done":
                break
            elif event_type == "error":
                raise RuntimeError(event.get("error", "Cartesia websocket TTS failed"))
