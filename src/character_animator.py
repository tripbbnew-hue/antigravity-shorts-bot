from __future__ import annotations

import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def extract_rms_envelope(audio_path: Path, fps: int, duration_sec: float) -> list[float]:
    """
    Decode audio via ffmpeg to mono 16kHz PCM and compute normalized RMS amplitude
    per video frame (0.0 .. 1.0) for accurate lip-sync and voice-reactive glow.
    """
    sample_rate = 16000
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(audio_path),
        "-f",
        "s16le",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True)
    num_frames = max(1, int(round(duration_sec * fps)))
    if res.returncode != 0 or not res.stdout:
        return [0.0] * num_frames

    samples = np.frombuffer(res.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size == 0:
        return [0.0] * num_frames

    samples_per_frame = max(1, int(sample_rate / fps))
    raw_rms: list[float] = []
    for i in range(num_frames):
        start = i * samples_per_frame
        chunk = samples[start : start + samples_per_frame]
        raw_rms.append(0.0 if chunk.size == 0 else float(np.sqrt(np.mean(chunk * chunk))))

    peak = float(np.percentile(raw_rms, 95)) if raw_rms else 0.0
    if peak < 1e-4:
        return [0.0] * num_frames

    smoothed: list[float] = []
    prev = 0.0
    for val in raw_rms:
        norm = min(1.0, val / peak)
        norm = 0.0 if norm < 0.14 else norm
        prev = 0.52 * norm + 0.48 * prev
        smoothed.append(prev)
    return smoothed


def _draw_rounded_line(
    draw: ImageDraw.ImageDraw,
    p1: tuple[float, float],
    p2: tuple[float, float],
    color: tuple[int, int, int, int],
    width: int,
) -> None:
    draw.line([p1, p2], fill=color, width=width)
    r = width / 2
    draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=color)
    draw.ellipse([p2[0] - r, p2[1] - r, p2[0] + r, p2[1] + r], fill=color)


THEME_PALETTES: dict[str, dict[str, tuple[int, int, int]]] = {
    "cyan": {"ring": (56, 189, 248), "glow": (0, 229, 255), "hoodie": (30, 56, 108), "hoodie_dark": (20, 38, 76), "bg": (12, 20, 42)},
    "amber": {"ring": (251, 191, 36), "glow": (255, 214, 70), "hoodie": (92, 52, 22), "hoodie_dark": (62, 34, 14), "bg": (32, 20, 12)},
    "violet": {"ring": (192, 132, 252), "glow": (216, 180, 254), "hoodie": (66, 36, 108), "hoodie_dark": (44, 24, 74), "bg": (22, 12, 38)},
    "emerald": {"ring": (52, 211, 153), "glow": (16, 232, 168), "hoodie": (18, 76, 68), "hoodie_dark": (12, 52, 46), "bg": (10, 28, 26)},
    "crimson": {"ring": (248, 113, 113), "glow": (255, 92, 108), "hoodie": (104, 28, 44), "hoodie_dark": (72, 18, 30), "bg": (32, 12, 18)},
}


def _render_host_sprite(
    *,
    width: int = 560,
    height: int = 560,
    mouth_open: float = 0.0,
    blink: bool = False,
    mood: str = "explain",
    head_bob: float = 0.0,
    head_tilt: float = 0.0,
    gesture_phase: float = 0.0,
    glow_level: float = 0.0,
    theme: str = "cyan",
) -> Image.Image:
    """
    Draw a crisp, expressive 2D cel-shaded Indian science host character inside a sleek
    circular studio badge (fast 2x supersampled Pillow rendering, true alpha compositing).
    """
    pal = THEME_PALETTES.get(theme, THEME_PALETTES["cyan"])
    base_size = 560
    scale = 2
    W, H = base_size * scale, base_size * scale
    cx, cy = W // 2, H // 2
    bob_y = int(head_bob * scale)

    # Outer frame + voice-reactive concentric neon ring
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    outer_r = int(248 * scale)
    ring_alpha = int(130 + 115 * glow_level)
    base_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base_layer)
    bd.ellipse([cx - outer_r - 12 * scale, cy - outer_r - 12 * scale, cx + outer_r + 12 * scale, cy + outer_r + 12 * scale],
               outline=(*pal["glow"], int(45 + 90 * glow_level)), width=int(10 * scale))
    bd.ellipse([cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r],
               fill=(*pal["bg"], 234), outline=(*pal["ring"], ring_alpha), width=int(7 * scale))
    canvas.alpha_composite(base_layer)

    # Draw character onto inner transparent layer, then clip cleanly to circle badge!
    char_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(char_layer)

    skin = (234, 184, 146, 255)
    skin_shadow = (204, 150, 112, 255)
    outline = (20, 24, 38, 255)
    hair = (24, 28, 42, 255)
    hair_shine = (74, 86, 122, 255)
    hoodie = (*pal["hoodie"], 255)
    hoodie_dark = (*pal["hoodie_dark"], 255)
    hoodie_trim = (*pal["glow"], 255)
    shirt_inner = (240, 246, 255, 255)
    glasses_frame = (24, 30, 48, 255)

    # Subtle radial-like studio spotlight rings inside badge
    d.ellipse([cx - 190 * scale, cy - 190 * scale, cx + 190 * scale, cy + 190 * scale], fill=(24, 42, 82, 130))
    d.ellipse([cx - 135 * scale, cy - 135 * scale, cx + 135 * scale, cy + 135 * scale], fill=(38, 66, 118, 90))

    # ---- Torso / Hoodie ----
    body_top = int(356 * scale) + bob_y // 2
    torso_pts = [
        (cx - 180 * scale, H + 10 * scale),
        (cx - 166 * scale, body_top + 66 * scale),
        (cx - 118 * scale, body_top + 14 * scale),
        (cx - 50 * scale, body_top - 4 * scale),
        (cx + 50 * scale, body_top - 4 * scale),
        (cx + 118 * scale, body_top + 14 * scale),
        (cx + 166 * scale, body_top + 66 * scale),
        (cx + 180 * scale, H + 10 * scale),
    ]
    d.polygon(torso_pts, fill=hoodie)
    d.polygon(
        [
            (cx - 166 * scale, body_top + 66 * scale),
            (cx - 118 * scale, body_top + 14 * scale),
            (cx - 56 * scale, body_top + 8 * scale),
            (cx - 98 * scale, H + 10 * scale),
            (cx - 180 * scale, H + 10 * scale),
        ],
        fill=hoodie_dark,
    )
    # Inner white tee + cyan zip
    d.polygon(
        [(cx - 42 * scale, body_top - 2 * scale), (cx + 42 * scale, body_top - 2 * scale), (cx, body_top + 96 * scale)],
        fill=shirt_inner,
    )
    d.line([(cx - 42 * scale, body_top - 2 * scale), (cx, body_top + 96 * scale)], fill=outline, width=int(5.5 * scale))
    d.line([(cx + 42 * scale, body_top - 2 * scale), (cx, body_top + 96 * scale)], fill=outline, width=int(5.5 * scale))
    d.line([(cx, body_top + 96 * scale), (cx, H)], fill=hoodie_trim, width=int(4.5 * scale))
    for sx in (-26, 26):
        x0 = cx + sx * scale
        d.line([(x0, body_top + 52 * scale), (x0, body_top + 126 * scale)], fill=(224, 238, 255, 255), width=int(4.5 * scale))
        d.ellipse([x0 - 5.5 * scale, body_top + 122 * scale, x0 + 5.5 * scale, body_top + 134 * scale], fill=hoodie_trim)

    # Anti-gravity orbital atom badge on chest
    bx, by = cx + 74 * scale, body_top + 94 * scale
    d.ellipse([bx - 24 * scale, by - 10 * scale, bx + 24 * scale, by + 10 * scale], outline=hoodie_trim, width=int(3 * scale))
    d.ellipse([bx - 10 * scale, by - 24 * scale, bx + 10 * scale, by + 24 * scale], outline=hoodie_trim, width=int(3 * scale))
    d.ellipse([bx - 6.5 * scale, by - 6.5 * scale, bx + 6.5 * scale, by + 6.5 * scale], fill=(255, 224, 71, 255))
    d.line(torso_pts[1:-1], fill=outline, width=int(6 * scale), joint="curve")

    # ---- Neck ----
    d.rounded_rectangle(
        [cx - 34 * scale, int(300 * scale) + bob_y, cx + 34 * scale, body_top + 32 * scale],
        radius=int(20 * scale),
        fill=skin,
        outline=outline,
        width=int(5 * scale),
    )
    d.ellipse([cx - 30 * scale, int(316 * scale) + bob_y, cx + 30 * scale, int(356 * scale) + bob_y], fill=skin_shadow)

    # ---- Head Layer (proper alpha compositing!) ----
    head_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(head_layer)
    h_cx = cx
    h_cy = int(218 * scale) + bob_y

    # Ears
    for side in (-1, 1):
        ex = h_cx + side * 114 * scale
        hd.ellipse([ex - 20 * scale, h_cy - 12 * scale, ex + 20 * scale, h_cy + 42 * scale],
                   fill=skin, outline=outline, width=int(5 * scale))

    # Back hair volume
    hd.ellipse([h_cx - 126 * scale, h_cy - 144 * scale, h_cx + 126 * scale, h_cy + 34 * scale],
               fill=hair, outline=outline, width=int(5.5 * scale))

    # Face contour
    hd.ellipse([h_cx - 108 * scale, h_cy - 108 * scale, h_cx + 108 * scale, h_cy + 124 * scale],
               fill=skin, outline=outline, width=int(5.5 * scale))

    # Soft rosy cheek blush on separate layer using alpha_composite!
    blush = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bld = ImageDraw.Draw(blush)
    bld.ellipse([h_cx - 86 * scale, h_cy + 20 * scale, h_cx - 42 * scale, h_cy + 44 * scale], fill=(235, 118, 112, 65))
    bld.ellipse([h_cx + 42 * scale, h_cy + 20 * scale, h_cx + 86 * scale, h_cy + 44 * scale], fill=(235, 118, 112, 65))
    head_layer.alpha_composite(blush)
    hd = ImageDraw.Draw(head_layer)

    # Styled hair sweep
    hair_pts = [
        (h_cx - 112 * scale, h_cy - 20 * scale),
        (h_cx - 120 * scale, h_cy - 98 * scale),
        (h_cx - 72 * scale, h_cy - 146 * scale),
        (h_cx + 12 * scale, h_cy - 158 * scale),
        (h_cx + 98 * scale, h_cy - 134 * scale),
        (h_cx + 122 * scale, h_cy - 68 * scale),
        (h_cx + 108 * scale, h_cy - 16 * scale),
        (h_cx + 76 * scale, h_cy - 62 * scale),
        (h_cx + 32 * scale, h_cy - 84 * scale),
        (h_cx - 18 * scale, h_cy - 66 * scale),
        (h_cx - 72 * scale, h_cy - 76 * scale),
    ]
    hd.polygon(hair_pts, fill=hair, outline=outline, width=int(4.5 * scale))
    _draw_rounded_line(hd, (h_cx - 56 * scale, h_cy - 118 * scale), (h_cx + 32 * scale, h_cy - 124 * scale), hair_shine, int(10 * scale))

    # Eyes (crisp white sclera + lively iris + bright sparkle catchlight)
    eye_y = h_cy - 8 * scale
    for side in (-1, 1):
        ex = h_cx + side * 44 * scale
        if blink:
            _draw_rounded_line(hd, (ex - 22 * scale, eye_y + 2 * scale), (ex + 22 * scale, eye_y + 2 * scale), outline, int(6 * scale))
        else:
            eh = 23 if mood == "hook" else 19
            hd.ellipse([ex - 23 * scale, eye_y - eh * scale, ex + 23 * scale, eye_y + eh * scale],
                       fill=(255, 255, 255, 255), outline=outline, width=int(4 * scale))
            px = ex + (3 * scale if mood == "skeptic" else 0)
            pr = 11 if mood == "hook" else 13
            hd.ellipse([px - pr * scale, eye_y - pr * scale, px + pr * scale, eye_y + pr * scale], fill=(28, 36, 56, 255))
            hd.ellipse([px - 6 * scale, eye_y - 8 * scale, px, eye_y - 2 * scale], fill=(255, 255, 255, 255))
            hd.ellipse([px + 3 * scale, eye_y + 2 * scale, px + 7 * scale, eye_y + 6 * scale], fill=(255, 255, 255, 200))

    # Expressive eyebrows
    brow_y = eye_y - 36 * scale
    if mood == "hook":
        l_pts = ((h_cx - 70 * scale, brow_y - 6 * scale), (h_cx - 22 * scale, brow_y - 16 * scale))
        r_pts = ((h_cx + 22 * scale, brow_y - 16 * scale), (h_cx + 70 * scale, brow_y - 6 * scale))
    elif mood == "skeptic":
        l_pts = ((h_cx - 70 * scale, brow_y + 4 * scale), (h_cx - 22 * scale, brow_y + 2 * scale))
        r_pts = ((h_cx + 22 * scale, brow_y - 12 * scale), (h_cx + 70 * scale, brow_y - 15 * scale))
    elif mood == "cta":
        l_pts = ((h_cx - 70 * scale, brow_y - 2 * scale), (h_cx - 22 * scale, brow_y - 9 * scale))
        r_pts = ((h_cx + 22 * scale, brow_y - 9 * scale), (h_cx + 70 * scale, brow_y - 2 * scale))
    else:
        l_pts = ((h_cx - 70 * scale, brow_y + 1 * scale), (h_cx - 22 * scale, brow_y - 6 * scale))
        r_pts = ((h_cx + 22 * scale, brow_y - 6 * scale), (h_cx + 70 * scale, brow_y + 1 * scale))
    _draw_rounded_line(hd, l_pts[0], l_pts[1], hair, int(8.5 * scale))
    _draw_rounded_line(hd, r_pts[0], r_pts[1], hair, int(8.5 * scale))

    # Clear modern glasses composited properly via alpha_composite so eyes shine through!
    glasses = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glasses)
    for side in (-1, 1):
        gx = h_cx + side * 44 * scale
        gd.rounded_rectangle([gx - 35 * scale, eye_y - 29 * scale, gx + 35 * scale, eye_y + 29 * scale],
                             radius=int(15 * scale), fill=(180, 232, 255, 28), outline=glasses_frame, width=int(6 * scale))
        gd.line([(gx - 22 * scale, eye_y - 19 * scale), (gx - 6 * scale, eye_y - 23 * scale)],
                fill=(255, 255, 255, 130), width=int(4 * scale))
    gd.line([(h_cx - 9 * scale, eye_y - 4 * scale), (h_cx + 9 * scale, eye_y - 4 * scale)], fill=glasses_frame, width=int(5.5 * scale))
    head_layer.alpha_composite(glasses)
    hd = ImageDraw.Draw(head_layer)

    # Nose
    hd.arc([h_cx - 10 * scale, h_cy + 10 * scale, h_cx + 12 * scale, h_cy + 38 * scale],
           start=270, end=95, fill=skin_shadow, width=int(4.5 * scale))

    # Audio-reactive lip-sync mouth
    my = h_cy + 68 * scale
    if mouth_open < 0.16:
        if mood in {"cta", "explain"}:
            hd.arc([h_cx - 30 * scale, my - 18 * scale, h_cx + 30 * scale, my + 14 * scale],
                   start=15, end=165, fill=outline, width=int(6 * scale))
        else:
            _draw_rounded_line(hd, (h_cx - 22 * scale, my + 2 * scale), (h_cx + 22 * scale, my - 1 * scale), outline, int(6 * scale))
    else:
        mw = int((22 + 16 * mouth_open) * scale)
        mh = int((10 + 26 * mouth_open) * scale)
        hd.rounded_rectangle([h_cx - mw, my - mh // 2, h_cx + mw, my + mh],
                             radius=int(max(8, mh // 2)), fill=(82, 24, 36, 255), outline=outline, width=int(5 * scale))
        if mouth_open > 0.25:
            hd.rounded_rectangle([h_cx - mw + 6 * scale, my - mh // 2 + 4 * scale, h_cx + mw - 6 * scale, my - mh // 2 + 13 * scale],
                                 radius=int(3 * scale), fill=(252, 252, 252, 255))
        if mouth_open > 0.42:
            hd.ellipse([h_cx - int(mw * 0.55), my + int(mh * 0.30), h_cx + int(mw * 0.55), my + mh - 2 * scale],
                       fill=(232, 98, 118, 255))

    rotated_head = head_layer.rotate(head_tilt, resample=Image.Resampling.BICUBIC, center=(h_cx, int(330 * scale) + bob_y))
    char_layer.alpha_composite(rotated_head)

    # Clip character cleanly inside circular studio badge!
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    inner_r = outer_r - int(4 * scale)
    md.ellipse([cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r], fill=255)
    canvas.paste(char_layer, (0, 0), mask=Image.fromarray(np.minimum(np.array(char_layer.split()[-1]), np.array(mask))))

    # Re-stroke crisp outer themed ring on top of clipped edge
    ring_top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring_top)
    rd.ellipse([cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r],
               outline=(*pal["ring"], ring_alpha), width=int(7 * scale))
    canvas.alpha_composite(ring_top)

    return canvas.resize((width, height), resample=Image.Resampling.LANCZOS)


def render_character_video_overlay(
    *,
    audio_path: Path,
    duration_sec: float,
    fps: int,
    mood: str,
    scene_index: int,
    out_mov: Path,
    width: int = 500,
    height: int = 500,
    theme: str = "cyan",
) -> Path:
    """
    Generate a transparent lip-synced 2D circular host overlay video (.mov qtrle)
    matched frame-for-frame to audio_path. Fast cached rendering for GitHub Actions.
    """
    envelope = extract_rms_envelope(audio_path, fps, duration_sec)

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "qtrle",
        "-pix_fmt",
        "argb",
        str(out_mov),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    cache: dict[tuple[int, bool, int, int, int], bytes] = {}
    for frame_idx, amp in enumerate(envelope):
        t = frame_idx / fps
        mouth_q = int(round(min(1.0, amp * 1.15) * 4))
        blink = (frame_idx + scene_index * 23) % 108 in {0, 1, 2, 3}
        bob_q = int(round(math.sin(t * 2.8 + scene_index) * 2.0))
        tilt_q = int(round(math.sin(t * 1.6 + scene_index) * (2.0 if amp > 0.15 else 1.0)))
        gesture_q = int(round(math.sin(t * 3.2) * 1.0))

        key = (mouth_q, blink, bob_q, tilt_q, gesture_q)
        raw = cache.get(key)
        if raw is None:
            sprite = _render_host_sprite(
                width=width,
                height=height,
                mouth_open=mouth_q / 4.0,
                blink=blink,
                mood=mood,
                head_bob=float(bob_q * 1.5),
                head_tilt=float(tilt_q * 1.2),
                gesture_phase=gesture_q * 1.1,
                glow_level=mouth_q / 4.0,
                theme=theme,
            )
            raw = sprite.tobytes()
            if len(cache) < 160:
                cache[key] = raw
        proc.stdin.write(raw)

    proc.stdin.close()
    stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"2D character overlay render failed: {stderr[-600:]}")
    return out_mov
