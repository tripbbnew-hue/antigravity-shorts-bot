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


async def _edge_tts_save(text: str, voice: str, rate: str, out_path: Path) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_path))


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


def synthesize_scenes(
    scenes: list[Scene],
    settings: Settings,
    work_dir: Path,
) -> list[SceneAudio]:
    work_dir.mkdir(parents=True, exist_ok=True)
    results: list[SceneAudio] = []

    for idx, scene in enumerate(scenes):
        out_path = work_dir / f"scene_{idx:02d}.mp3"
        used_fallback = False
        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                asyncio.run(_edge_tts_save(scene.narration_tts, settings.tts_voice, settings.tts_rate, out_path))
                if not out_path.exists() or out_path.stat().st_size < 500:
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
        if last_exc is not None:
            print(f"[tts] Warning: edge-tts failed for scene {idx} after 3 attempts ({last_exc}); creating timed fallback audio.")
            used_fallback = True
            _create_silent_fallback_audio(out_path, max(4.5, min(11.0, scene.duration_hint_sec)))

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
        print(f"[tts] Scene {idx + 1}/{len(scenes)}: {duration:.2f}s ({'fallback' if used_fallback else settings.tts_voice})")

    return results
