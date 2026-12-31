from __future__ import annotations

import asyncio
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import Settings
from .script_gen import Scene


@dataclass
class SceneAudio:
    scene_index: int
    audio_path: Path
    duration_sec: float
    subtitle_text: str
    used_fallback: bool = False


def get_media_duration(path: Path) -> float:
    """Return duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)
    return float(info["format"]["duration"])


async def _edge_tts_save(text: str, voice: str, rate: str, pitch: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(out_path))


def _master_voiceover_human(raw_mp3: Path, out_mp3: Path) -> Path:
    """
    Apply warm studio podcast mastering (gentle low-end warmth, clarity presence boost,
    soft dynamic compression, and loudness normalization) so neural TTS sounds richer & more human.
    """
    af = (
        "highpass=f=85,"
        "equalizer=f=220:t=q:w=1.1:g=2.4,"
        "equalizer=f=3200:t=q:w=1.3:g=2.6,"
        "acompressor=threshold=-20dB:ratio=2.8:attack=10:release=120:makeup=2,"
        "loudnorm=I=-16:TP=-1.5:LRA=9"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(raw_mp3),
        "-af",
        af,
        "-ar",
        "44100",
        "-ac",
        "2",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "128k",
        str(out_mp3),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 1000:
        return out_mp3
    return raw_mp3


def _create_silent_fallback_audio(out_path: Path, duration_sec: float) -> None:
    """Offline safety fallback used only if edge-tts is unreachable."""
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "anullsrc=r=44100:cl=mono",
        "-t",
        f"{duration_sec:.2f}",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "96k",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, check=True)


def _elevenlabs_save(text: str, settings: Settings, out_path: Path) -> bool:
    """Optional ultra-human voiceover via ElevenLabs free tier (~10k chars/month)."""
    if not settings.elevenlabs_api_key:
        return False
    try:
        import requests

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}"
        resp = requests.post(
            url,
            headers={
                "xi-api-key": settings.elevenlabs_api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            json={
                "text": text,
                "model_id": settings.elevenlabs_model,
                "voice_settings": {
                    "stability": 0.42,
                    "similarity_boost": 0.78,
                    "style": 0.35,
                    "use_speaker_boost": True,
                },
            },
            timeout=45,
        )
        if resp.status_code != 200 or len(resp.content) < 1000:
            print(f"[tts] ElevenLabs returned HTTP {resp.status_code}; falling back to edge-tts.")
            return False
        out_path.write_bytes(resp.content)
        return True
    except Exception as exc:
        print(f"[tts] ElevenLabs failed ({exc}); falling back to edge-tts.")
        return False


def synthesize_scenes(
    scenes: list[Scene],
    settings: Settings,
    work_dir: Path,
) -> list[SceneAudio]:
    work_dir.mkdir(parents=True, exist_ok=True)
    results: list[SceneAudio] = []

    for idx, scene in enumerate(scenes):
        raw_path = work_dir / f"scene_{idx:02d}_raw.mp3"
        out_path = work_dir / f"scene_{idx:02d}.mp3"
        used_fallback = False
        provider_label = settings.tts_voice
        last_exc: Exception | None = None

        if settings.elevenlabs_api_key and _elevenlabs_save(scene.narration_tts, settings, raw_path):
            provider_label = f"elevenlabs:{settings.elevenlabs_model}"
        else:
            for attempt in range(1, 4):
                try:
                    asyncio.run(
                        _edge_tts_save(
                            scene.narration_tts,
                            settings.tts_voice,
                            settings.tts_rate,
                            settings.tts_pitch,
                            raw_path,
                        )
                    )
                    if not raw_path.exists() or raw_path.stat().st_size < 500:
                        raise RuntimeError("Empty TTS output")
                    last_exc = None
                    break
                except Exception as exc:
                    last_exc = exc
                    if attempt < 3:
                        import time

                        wait_s = attempt * 2
                        print(f"[tts] Retry {attempt}/3 for scene {idx + 1} after transient error: {exc} (waiting {wait_s}s)")
                        time.sleep(wait_s)

        if last_exc is not None and not raw_path.exists():
            print(f"[tts] Warning: edge-tts failed for scene {idx} after 3 attempts ({last_exc}); creating timed fallback audio.")
            used_fallback = True
            _create_silent_fallback_audio(out_path, max(4.5, min(11.0, scene.duration_hint_sec)))
        else:
            mastered = _master_voiceover_human(raw_path, out_path)
            if mastered != out_path:
                raw_path.replace(out_path)

        duration = get_media_duration(out_path)
        subtitle_txt = (
            scene.subtitle_text if settings.subtitle_style == "hinglish" or settings.video_language == "english" else scene.narration_tts
        )
        results.append(
            SceneAudio(
                scene_index=idx,
                audio_path=out_path,
                duration_sec=duration,
                subtitle_text=subtitle_txt,
                used_fallback=used_fallback,
            )
        )
        print(f"[tts] Scene {idx + 1}/{len(scenes)}: {duration:.2f}s ({'fallback' if used_fallback else provider_label})")

    return results
