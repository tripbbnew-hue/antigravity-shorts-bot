from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Settings
from .tts import SceneAudio
from .visuals import SceneVisual


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis >= 100:
        secs += 1
        centis = 0
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ")


def _pick_subtitle_font(settings: Settings) -> str:
    if settings.subtitle_style == "hindi" or settings.video_language == "hindi":
        return "Noto Sans Devanagari"
    return "DejaVu Sans"


def _chunk_words(text: str, words_per_chunk: int = 4) -> list[str]:
    words = [w for w in text.strip().split() if w]
    if not words:
        return []
    chunks: list[str] = []
    for i in range(0, len(words), words_per_chunk):
        chunks.append(" ".join(words[i : i + words_per_chunk]))
    return chunks


def write_ass_subtitles(
    scene_audios: list[SceneAudio],
    badge_text: str,
    title_text: str,
    settings: Settings,
    out_ass: Path,
) -> Path:
    font_name = _pick_subtitle_font(settings)
    total_dur = sum(a.duration_sec for a in scene_audios)

    header = f"""[Script Info]
Title: {title_text}
ScriptType: v4.00+
PlayResX: {settings.width}
PlayResY: {settings.height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font_name},54,&H00FFFFFF,&H0000FFFF,&H00000000,&H99000000,-1,0,0,0,100,100,1,0,1,6,2,2,90,90,410,1
Style: CaptionAccent,{font_name},56,&H0000E5FF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,102,102,1,0,1,6,2,2,90,90,410,1
Style: Badge,{font_name},34,&H0000E5FF,&H0000E5FF,&H00121824,&HCC121824,-1,0,0,0,100,100,3,0,3,14,0,8,60,60,150,1
Style: Watermark,{font_name},26,&H99FFFFFF,&H99FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,2,0,1,2,0,8,40,40,225,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = [header.rstrip()]

    # Persistent top badge & small sub-label
    if badge_text:
        lines.append(
            f"Dialogue: 2,{_format_ass_time(0)},{_format_ass_time(total_dur)},Badge,,0,0,0,,{_escape_ass(badge_text)}"
        )
    lines.append(
        f"Dialogue: 1,{_format_ass_time(0)},{_format_ass_time(total_dur)},Watermark,,0,0,0,,PAST THEORY & SCIENCE ARCHIVE"
    )

    cursor = 0.0
    for idx, sa in enumerate(scene_audios):
        chunks = _chunk_words(sa.subtitle_text, words_per_chunk=4)
        if not chunks:
            cursor += sa.duration_sec
            continue
        # Distribute chunk durations proportionally by character count
        weights = [max(len(c), 4) for c in chunks]
        total_w = sum(weights)
        chunk_start = cursor
        for c_idx, (chunk, weight) in enumerate(zip(chunks, weights)):
            chunk_dur = sa.duration_sec * (weight / total_w)
            chunk_end = min(cursor + sa.duration_sec, chunk_start + chunk_dur)
            style = "CaptionAccent" if (idx == 0 and c_idx == 0) or c_idx % 3 == 2 else "Caption"
            safe_txt = _escape_ass(chunk.upper() if settings.subtitle_style == "hinglish" and settings.video_language != "hindi" else chunk)
            lines.append(
                f"Dialogue: 3,{_format_ass_time(chunk_start)},{_format_ass_time(chunk_end)},{style},,0,0,0,,{{\\fad(80,80)}}{safe_txt}"
            )
            chunk_start = chunk_end
        cursor += sa.duration_sec

    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_ass


def _render_scene_clip(
    visual: SceneVisual,
    audio: SceneAudio,
    settings: Settings,
    out_clip: Path,
) -> Path:
    w, h, fps = settings.width, settings.height, settings.fps
    dur = max(1.0, audio.duration_sec)
    total_frames = max(fps, int(round(dur * fps)))

    if visual.kind == "video":
        vf = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},setsar=1,"
            f"eq=contrast=1.08:brightness=-0.06:saturation=1.10,"
            f"vignette=PI/4"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-stream_loop",
            "-1",
            "-i",
            str(visual.path),
            "-i",
            str(audio.audio_path),
            "-t",
            f"{dur:.3f}",
            "-vf",
            vf,
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "128k",
            "-shortest",
            str(out_clip),
        ]
    else:
        # Smooth Ken Burns zoom-in / zoom-out alternating per scene
        if visual.scene_index % 2 == 0:
            z_expr = "min(zoom+0.0009,1.16)"
        else:
            z_expr = "if(eq(on,1),1.16,max(1.0,zoom-0.0009))"
        vf = (
            f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,"
            f"crop={w * 2}:{h * 2},"
            f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps},"
            f"setsar=1,"
            f"eq=contrast=1.06:brightness=-0.05:saturation=1.08,"
            f"vignette=PI/4"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(visual.path),
            "-i",
            str(audio.audio_path),
            "-t",
            f"{dur:.3f}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "128k",
            str(out_clip),
        ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg scene render failed (scene {visual.scene_index}): {res.stderr[-800:]}")
    return out_clip


def build_final_video(
    scene_audios: list[SceneAudio],
    scene_visuals: list[SceneVisual],
    badge_text: str,
    title_text: str,
    settings: Settings,
    work_dir: Path,
    final_mp4: Path,
) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    final_mp4.parent.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    for sa, sv in zip(scene_audios, scene_visuals):
        clip_path = work_dir / f"clip_{sa.scene_index:02d}.mp4"
        print(f"[video] Rendering scene {sa.scene_index + 1}/{len(scene_audios)} ({sa.duration_sec:.2f}s)...")
        _render_scene_clip(sv, sa, settings, clip_path)
        clip_paths.append(clip_path)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths) + "\n", encoding="utf-8")

    stitched = work_dir / "stitched.mp4"
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(stitched),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg concat failed: {res.stderr[-800:]}")

    ass_path = write_ass_subtitles(scene_audios, badge_text, title_text, settings, work_dir / "captions.ass")
    total_dur = sum(a.duration_sec for a in scene_audios)

    # Escape path for ffmpeg ass filter (handles colons/spaces cleanly)
    ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")

    # Subtle mysterious low ambient drone mixed at low volume behind narration
    filter_complex = (
        f"[0:v]ass='{ass_escaped}'[vout];"
        f"[1:a]volume=0.06,afade=t=in:st=0:d=1.2,afade=t=out:st={max(0.5, total_dur - 1.5):.2f}:d=1.5[bg];"
        f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(stitched),
        "-f",
        "lavfi",
        "-t",
        f"{total_dur:.2f}",
        "-i",
        "sine=frequency=65:sample_rate=44100",
        "-filter_complex",
        filter_complex,
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(final_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg final compose failed: {res.stderr[-1000:]}")

    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"[video] Final vertical Short/Reel built: {final_mp4} ({size_mb:.2f} MB, {total_dur:.1f}s)")
    return final_mp4
