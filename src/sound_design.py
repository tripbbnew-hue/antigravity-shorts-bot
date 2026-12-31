from __future__ import annotations

import subprocess
from pathlib import Path


def _build_scene_hit_wav(out_wav: Path, duration_sec: float = 0.85) -> Path:
    """
    Generate a crisp copyright-free cinematic sub-bass boom + whoosh transition SFX
    via FFmpeg procedural audio synthesis.
    """
    # Pitch-dropping sub hit (115Hz -> 36Hz) + band-passed noise whoosh swell
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-t",
        f"{duration_sec:.2f}",
        "-i",
        "aevalsrc=0.75*sin(2*PI*(115-80*t/0.85)*t)*exp(-4.2*t):s=44100",
        "-f",
        "lavfi",
        "-t",
        f"{duration_sec:.2f}",
        "-i",
        "anoisesrc=color=pink:amplitude=0.45:sample_rate=44100",
        "-filter_complex",
        (
            "[0:a]lowpass=f=180,volume=0.85[boom];"
            "[1:a]bandpass=f=700:width_type=h:w=900,"
            "afade=t=in:st=0:d=0.14,afade=t=out:st=0.20:d=0.60,volume=0.35[whoosh];"
            "[boom][whoosh]amix=inputs=2:duration=first:normalize=0,"
            "alimiter=limit=0.92[sfx]"
        ),
        "-map",
        "[sfx]",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out_wav),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"SFX generation failed: {res.stderr.decode('utf-8', errors='ignore')[-400:]}")
    return out_wav


def build_cinematic_soundbed(
    scene_durations: list[float],
    work_dir: Path,
    out_bed_wav: Path,
) -> Path:
    """
    Build a full-length copyright-free documentary soundbed:
      - Deep atmospheric suspense drone (layered low fifth + subtle pulsing modulation)
      - Soft filtered wind / blizzard texture for immersive tension
      - Cinematic bass boom + whoosh hit right at 0.0s and every scene transition cut!
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    total_dur = max(1.0, sum(scene_durations))
    hit_wav = _build_scene_hit_wav(work_dir / "scene_hit.wav", duration_sec=0.85)

    # Calculate scene cut timestamps (opening hook hit + each scene transition)
    cut_times_ms: list[int] = [0]
    cursor = 0.0
    for dur in scene_durations[:-1]:
        cursor += dur
        cut_times_ms.append(int(round(cursor * 1000)))

    # Limit max hits to keep ffmpeg filtergraph tidy
    cut_times_ms = cut_times_ms[:12]

    inputs = [
        "-f", "lavfi", "-t", f"{total_dur:.2f}",
        "-i", "aevalsrc=(0.45*sin(2*PI*55*t)+0.32*sin(2*PI*82.41*t)+0.18*sin(2*PI*110*t))*(0.72+0.28*sin(2*PI*0.22*t)):s=44100",
        "-f", "lavfi", "-t", f"{total_dur:.2f}",
        "-i", "anoisesrc=color=pink:amplitude=0.22:sample_rate=44100",
    ]
    for _ in cut_times_ms:
        inputs.extend(["-i", str(hit_wav)])

    fade_out_st = max(0.5, total_dur - 1.8)
    parts = [
        f"[0:a]lowpass=f=220,volume=0.14,afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_st:.2f}:d=1.8[drone]",
        f"[1:a]lowpass=f=480,highpass=f=70,volume=0.06,afade=t=in:st=0:d=1.2,afade=t=out:st={fade_out_st:.2f}:d=1.8[wind]",
    ]
    mix_labels = ["[drone]", "[wind]"]
    for idx, ms in enumerate(cut_times_ms):
        in_idx = idx + 2
        lbl = f"[hit{idx}]"
        vol = "0.26" if idx == 0 else "0.20"
        if ms > 0:
            parts.append(f"[{in_idx}:a]adelay={ms}|{ms},volume={vol}{lbl}")
        else:
            parts.append(f"[{in_idx}:a]volume={vol}{lbl}")
        mix_labels.append(lbl)

    total_inputs = len(mix_labels)
    parts.append(
        f"{''.join(mix_labels)}amix=inputs={total_inputs}:duration=first:dropout_transition=0:normalize=0,"
        f"alimiter=limit=0.90[bed]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(parts),
        "-map",
        "[bed]",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out_bed_wav),
    ]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"Soundbed build failed: {res.stderr.decode('utf-8', errors='ignore')[-500:]}")
    print(f"[sound] Built cinematic soundbed ({total_dur:.1f}s, {len(cut_times_ms)} transition SFX hits).")
    return out_bed_wav
