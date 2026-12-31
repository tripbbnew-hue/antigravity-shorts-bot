from __future__ import annotations

import subprocess
from pathlib import Path

from .character_animator import render_character_video_overlay
from .config import Settings
from .sound_design import build_cinematic_soundbed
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


def _pick_scene_mood(scene_index: int, total_scenes: int) -> str:
    if scene_index == 0:
        return "hook"
    if scene_index == total_scenes - 1:
        return "cta"
    if scene_index == max(1, total_scenes - 2):
        return "skeptic"
    return "explain"


ASS_THEME_COLORS: dict[str, str] = {
    "cyan": "&H00FFE500",      # ASS BGR hex (#00e5ff)
    "amber": "&H0046D6FF",     # (#ffd646)
    "violet": "&H00FCB4D8",    # (#d8b4fc)
    "emerald": "&H00A8E810",   # (#10e8a8)
    "crimson": "&H006C5CFF",   # (#ff5c6c)
}


def write_ass_subtitles(
    scene_audios: list[SceneAudio],
    badge_text: str,
    title_text: str,
    settings: Settings,
    out_ass: Path,
    *,
    video_format: str = "short",
    theme: str = "cyan",
) -> Path:
    font_name = _pick_subtitle_font(settings)
    total_dur = sum(a.duration_sec for a in scene_audios)
    accent_bgr = ASS_THEME_COLORS.get(theme, ASS_THEME_COLORS["cyan"])

    is_long = video_format == "long"
    res_w = 1920 if is_long else settings.width
    res_h = 1080 if is_long else settings.height

    if is_long:
        cap_size = 44
        cap_align = 1          # bottom-left
        margin_l, margin_r, margin_v = 80, 460, 72
        badge_align, badge_ml, badge_mv = 7, 70, 56
        wm_align, wm_ml, wm_mv = 7, 72, 118
    else:
        cap_size = 54
        cap_align = 2          # bottom-center
        margin_l, margin_r = 90, 90
        margin_v = 290 if settings.enable_2d_character else 410
        badge_align, badge_ml, badge_mv = 8, 60, 135
        wm_align, wm_ml, wm_mv = 8, 40, 210

    header = f"""[Script Info]
Title: {title_text}
ScriptType: v4.00+
PlayResX: {res_w}
PlayResY: {res_h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{font_name},{cap_size},&H00FFFFFF,{accent_bgr},&H00000000,&H99000000,-1,0,0,0,100,100,1,0,1,5,2,{cap_align},{margin_l},{margin_r},{margin_v},1
Style: CaptionAccent,{font_name},{cap_size + 2},{accent_bgr},&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,101,101,1,0,1,5,2,{cap_align},{margin_l},{margin_r},{margin_v},1
Style: Badge,{font_name},{30 if is_long else 34},{accent_bgr},{accent_bgr},&H00121824,&HCC121824,-1,0,0,0,100,100,3,0,3,14,0,{badge_align},{badge_ml},60,{badge_mv},1
Style: Watermark,{font_name},{22 if is_long else 25},&HBBFFFFFF,&HBBFFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,2,0,1,2,0,{wm_align},{wm_ml},40,{wm_mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = [header.rstrip()]

    if badge_text:
        lines.append(
            f"Dialogue: 2,{_format_ass_time(0)},{_format_ass_time(total_dur)},Badge,,0,0,0,,{_escape_ass(badge_text)}"
        )
    sub_label = "DEEP-DIVE ARCHIVE  •  HORIZONTAL SPECIAL" if is_long else "PAST THEORY & SCIENCE ARCHIVE"
    lines.append(
        f"Dialogue: 1,{_format_ass_time(0)},{_format_ass_time(total_dur)},Watermark,,0,0,0,,{sub_label}"
    )

    words_per = 6 if is_long else 4
    cursor = 0.0
    for idx, sa in enumerate(scene_audios):
        chunks = _chunk_words(sa.subtitle_text, words_per_chunk=words_per)
        if not chunks:
            cursor += sa.duration_sec
            continue
        weights = [max(len(c), 4) for c in chunks]
        total_w = sum(weights)
        chunk_start = cursor
        for c_idx, (chunk, weight) in enumerate(zip(chunks, weights)):
            chunk_dur = sa.duration_sec * (weight / total_w)
            chunk_end = min(cursor + sa.duration_sec, chunk_start + chunk_dur)
            style = "CaptionAccent" if (idx == 0 and c_idx == 0) or c_idx % 3 == 2 else "Caption"
            safe_txt = _escape_ass(
                chunk.upper() if (not is_long and settings.subtitle_style == "hinglish" and settings.video_language != "hindi") else chunk
            )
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
    total_scenes: int,
    work_dir: Path,
    *,
    video_format: str = "short",
    theme: str = "cyan",
) -> Path:
    is_long = video_format == "long"
    w = 1920 if is_long else settings.width
    h = 1080 if is_long else settings.height
    fps = settings.fps
    dur = max(1.0, audio.duration_sec)
    total_frames = max(fps, int(round(dur * fps)))

    char_mov: Path | None = None
    if settings.enable_2d_character:
        mood = _pick_scene_mood(visual.scene_index, total_scenes)
        char_mov = work_dir / f"host_{visual.scene_index:02d}.mov"
        avatar_size = 360 if is_long else 500
        print(f"[character] Animating 2D host (scene {visual.scene_index + 1}, mood={mood}, theme={theme})...")
        render_character_video_overlay(
            audio_path=audio.audio_path,
            duration_sec=dur,
            fps=fps,
            mood=mood,
            scene_index=visual.scene_index,
            out_mov=char_mov,
            width=avatar_size,
            height=avatar_size,
            theme=theme,
        )

    if visual.kind == "video":
        bg_vf = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},setsar=1,"
            f"eq=contrast=1.10:brightness=-0.04:saturation=1.16,"
            f"vignette=PI/4.5,"
            f"fade=t=in:st=0:d=0.22"
        )
        input_args = ["-stream_loop", "-1", "-i", str(visual.path)]
    else:
        move = visual.scene_index % 4
        if move == 0:
            # Smooth push-in zoom
            zp = f"zoompan=z='min(zoom+0.0010,1.16)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps}"
        elif move == 1:
            # Slow cinematic pan right
            zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*on/{total_frames}':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps}"
        elif move == 2:
            # Dramatic pull-back zoom out
            zp = f"zoompan=z='if(eq(on,1),1.16,max(1.0,zoom-0.0010))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps}"
        else:
            # Slow cinematic pan left
            zp = f"zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps}"
        bg_vf = (
            f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,"
            f"crop={w * 2}:{h * 2},"
            f"{zp},"
            f"setsar=1,"
            f"eq=contrast=1.10:brightness=-0.03:saturation=1.18,"
            f"vignette=PI/4.5,"
            f"fade=t=in:st=0:d=0.22"
        )
        input_args = ["-i", str(visual.path)]

    if char_mov is not None:
        overlay_xy = "W-w-50:H-h-48" if is_long else "(W-w)/2:970"
        cmd = [
            "ffmpeg",
            "-y",
            *input_args,
            "-i",
            str(char_mov),
            "-i",
            str(audio.audio_path),
            "-t",
            f"{dur:.3f}",
            "-filter_complex",
            (
                f"[0:v]{bg_vf}[bg];"
                f"[bg][1:v]overlay={overlay_xy}:format=auto[vout]"
            ),
            "-map",
            "[vout]",
            "-map",
            "2:a",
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
            str(out_clip),
        ]
    else:
        cmd = [
            "ffmpeg",
            "-y",
            *input_args,
            "-i",
            str(audio.audio_path),
            "-t",
            f"{dur:.3f}",
            "-vf",
            bg_vf,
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
    *,
    video_format: str = "short",
    theme: str = "cyan",
) -> Path:
    work_dir.mkdir(parents=True, exist_ok=True)
    final_mp4.parent.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    total_scenes = len(scene_audios)
    for sa, sv in zip(scene_audios, scene_visuals):
        clip_path = work_dir / f"clip_{sa.scene_index:02d}.mp4"
        print(f"[video] Rendering {video_format} scene {sa.scene_index + 1}/{total_scenes} ({sa.duration_sec:.2f}s)...")
        _render_scene_clip(
            sv, sa, settings, clip_path, total_scenes, work_dir,
            video_format=video_format, theme=theme,
        )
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

    ass_path = write_ass_subtitles(
        scene_audios, badge_text, title_text, settings, work_dir / "captions.ass",
        video_format=video_format, theme=theme,
    )
    total_dur = sum(a.duration_sec for a in scene_audios)

    soundbed_wav = build_cinematic_soundbed(
        [a.duration_sec for a in scene_audios],
        work_dir / "sound",
        work_dir / "soundbed.wav",
    )

    ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")

    # Mix crisp studio narration slightly forward over cinematic drone + wind + bass-hit scene transitions
    filter_complex = (
        f"[0:v]ass='{ass_escaped}'[vout];"
        f"[1:a]volume=0.88[bg];"
        f"[0:a]volume=1.12[vox];"
        f"[vox][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.95[aout]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(stitched),
        "-i",
        str(soundbed_wav),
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
