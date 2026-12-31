from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageDraw, ImageFilter

from .config import Settings
from .script_gen import Scene

USER_AGENT = "AntiGravityShortsBot/1.0 (https://github.com; educational science shorts)"


@dataclass
class SceneVisual:
    scene_index: int
    path: Path
    kind: str  # "video" | "image"
    credit: str = ""


def _build_painterly_prompt(scene: Scene, *, video_format: str = "short") -> str:
    base = (scene.image_prompt or scene.visual_query or scene.wiki_query or "mysterious anti-gravity laboratory").strip()
    orient = "vertical portrait 9:16 composition" if video_format != "long" else "wide horizontal 16:9 cinematic composition"
    return (
        f"Dramatic retro painterly documentary illustration, vivid cinematic lighting with warm amber-orange hero glow "
        f"against deep cobalt blue atmosphere, graphic novel realism, atmospheric mist and sparks, highly detailed, "
        f"no text, no watermark, no letters, {orient}: {base}"
    )


def _fetch_cloudflare_ai_image(
    prompt: str,
    settings: Settings,
    dest: Path,
) -> SceneVisual | None:
    """
    100% free tier Cloudflare Workers AI FLUX.1-schnell — ZERO watermark, razor-sharp!
    Activates automatically when CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are set.
    """
    if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
        return None
    try:
        url = f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {settings.cloudflare_api_token}", "Content-Type": "application/json"},
            json={"prompt": prompt, "num_steps": 6},
            timeout=45,
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        import base64

        b64 = (payload.get("result") or {}).get("image", "")
        if not b64:
            return None
        dest.write_bytes(base64.b64decode(b64))
        if dest.exists() and dest.stat().st_size > 10_000:
            return SceneVisual(scene_index=-1, path=dest, kind="image", credit="Cloudflare FLUX.1-schnell")
    except Exception:
        return None
    return None


def _fetch_pollinations_ai_image(
    prompt: str,
    dest: Path,
    *,
    video_format: str = "short",
    seed: int = 42,
) -> SceneVisual | None:
    """100% free, ZERO-API-key AI painterly illustration via Pollinations.ai."""
    w, h = (1280, 720) if video_format == "long" else (720, 1280)
    encoded = quote(prompt, safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={w}&height={h}&model=flux&nologo=true&seed={seed}"
    for attempt in range(2):
        try:
            if _download_file(url, dest, timeout=40):
                return SceneVisual(scene_index=-1, path=dest, kind="image", credit="Pollinations AI Illustration")
        except Exception:
            pass
        if attempt == 0:
            time.sleep(2)
    return None


def _download_file(url: str, dest: Path, timeout: int = 25) -> bool:
    try:
        with requests.get(url, headers={"User-Agent": USER_AGENT}, stream=True, timeout=timeout) as resp:
            if resp.status_code != 200:
                return False
            content_type = resp.headers.get("Content-Type", "").lower()
            if "text/html" in content_type:
                return False
            with dest.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if chunk:
                        f.write(chunk)
        return dest.exists() and dest.stat().st_size > 10_000
    except Exception:
        return False


def _fetch_pexels_video(query: str, api_key: str, dest: Path) -> SceneVisual | None:
    if not api_key:
        return None
    try:
        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": api_key, "User-Agent": USER_AGENT},
            params={"query": query, "orientation": "portrait", "size": "medium", "per_page": 6},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        videos = resp.json().get("videos", [])
        random.shuffle(videos)
        for video in videos:
            files = video.get("video_files", [])
            mp4s = [vf for vf in files if vf.get("file_type") == "video/mp4" and (vf.get("height") or 0) >= 720]
            if not mp4s:
                continue
            mp4s.sort(key=lambda vf: abs((vf.get("height") or 1280) - 1280))
            if _download_file(mp4s[0]["link"], dest):
                return SceneVisual(scene_index=-1, path=dest, kind="video", credit=f"Pexels #{video.get('id')}")
    except Exception:
        return None
    return None


def _fetch_pexels_photo(query: str, api_key: str, dest: Path) -> SceneVisual | None:
    if not api_key:
        return None
    try:
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": api_key, "User-Agent": USER_AGENT},
            params={"query": query, "orientation": "portrait", "per_page": 6},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        photos = resp.json().get("photos", [])
        if not photos:
            return None
        chosen = random.choice(photos)
        url = chosen.get("src", {}).get("large2x") or chosen.get("src", {}).get("large")
        if url and _download_file(url, dest):
            return SceneVisual(scene_index=-1, path=dest, kind="image", credit=f"Pexels #{chosen.get('id')}")
    except Exception:
        return None
    return None


def _fetch_pixabay_video(query: str, api_key: str, dest: Path) -> SceneVisual | None:
    if not api_key:
        return None
    try:
        resp = requests.get(
            "https://pixabay.com/api/videos/",
            headers={"User-Agent": USER_AGENT},
            params={"key": api_key, "q": query, "video_type": "all", "per_page": 6, "safesearch": "true"},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        hits = resp.json().get("hits", [])
        random.shuffle(hits)
        for hit in hits:
            videos = hit.get("videos", {}) or {}
            # Prefer medium/large MP4 (fast download, sharp after 9:16 crop)
            for quality in ("medium", "large", "small"):
                candidate = videos.get(quality) or {}
                url = candidate.get("url")
                if url and int(candidate.get("height") or 0) >= 540 and _download_file(url, dest):
                    return SceneVisual(scene_index=-1, path=dest, kind="video", credit=f"Pixabay Video #{hit.get('id')}")
    except Exception:
        return None
    return None


def _fetch_pixabay_photo(query: str, api_key: str, dest: Path) -> SceneVisual | None:
    if not api_key:
        return None
    try:
        resp = requests.get(
            "https://pixabay.com/api/",
            headers={"User-Agent": USER_AGENT},
            params={"key": api_key, "q": query, "image_type": "photo", "orientation": "vertical", "per_page": 6, "safesearch": "true"},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        hits = resp.json().get("hits", [])
        if not hits:
            return None
        chosen = random.choice(hits)
        url = chosen.get("largeImageURL") or chosen.get("webformatURL")
        if url and _download_file(url, dest):
            return SceneVisual(scene_index=-1, path=dest, kind="image", credit=f"Pixabay #{chosen.get('id')}")
    except Exception:
        return None
    return None


def _fetch_nasa_image(query: str, dest: Path) -> SceneVisual | None:
    """100% free, ZERO-API-key public domain space/physics/lab imagery from NASA."""
    search_term = (query or "").strip() or "gravity space physics"
    try:
        resp = requests.get(
            "https://images-api.nasa.gov/search",
            headers={"User-Agent": USER_AGENT},
            params={"q": search_term, "media_type": "image", "page_size": 8},
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        items = resp.json().get("collection", {}).get("items", []) or []
        random.shuffle(items)
        for item in items:
            links = item.get("links") or []
            img_link = next((lk.get("href") for lk in links if lk.get("render") == "image" and lk.get("href")), "")
            meta = (item.get("data") or [{}])[0]
            title = str(meta.get("title") or "NASA Archive")[:40]
            if img_link and _download_file(img_link, dest):
                return SceneVisual(scene_index=-1, path=dest, kind="image", credit=f"NASA: {title}")
    except Exception:
        return None
    return None


def _fetch_wikimedia_image(query: str, dest: Path) -> SceneVisual | None:
    """Zero-API-key archival/scientific images from Wikimedia Commons."""
    if not query:
        return None
    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers={"User-Agent": USER_AGENT},
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap",
                "gsrnamespace": 6,
                "gsrlimit": 6,
                "prop": "imageinfo",
                "iiprop": "url|size|mime",
                "iiurlwidth": 1280,
                "format": "json",
            },
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        pages = list((resp.json().get("query", {}).get("pages", {}) or {}).values())
        random.shuffle(pages)
        blocked_terms = ("drone", "logo", "icon", "flag of", "coat of arms", "stamp", "signature", "diagram", "chart", "map of", "qrcode", "fig.", "fig_", "eb1911", "-ar.", "oscilloscope-", "curve")
        for page in pages:
            page_title = (page.get("title") or "").lower()
            if any(term in page_title for term in blocked_terms):
                continue
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            mime = info.get("mime", "")
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            if mime not in {"image/jpeg", "image/png"} or width < 500 or height < 400:
                continue
            url = info.get("thumburl") or info.get("url")
            if url and _download_file(url, dest):
                return SceneVisual(scene_index=-1, path=dest, kind="image", credit=f"Wikimedia: {page.get('title', '')[:40]}")
    except Exception:
        return None
    return None


def _generate_scifi_backdrop(dest: Path, scene_idx: int, width: int = 1080, height: int = 1920) -> SceneVisual:
    """Sleek dark cosmic/physics blueprint backdrop fallback (works 100% offline)."""
    palettes = [
        ((10, 18, 40), (30, 88, 160), (56, 189, 248)),    # deep cyan nebula
        ((24, 12, 46), (92, 36, 148), (192, 132, 252)),   # quantum violet
        ((20, 14, 24), (112, 52, 28), (251, 191, 36)),    # amber archive
        ((8, 24, 28), (18, 102, 110), (45, 212, 191)),    # emerald plasma
        ((14, 16, 28), (54, 72, 112), (147, 197, 253)),   # slate aerospace
    ]
    base, mid, accent = palettes[scene_idx % len(palettes)]

    img = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(img)

    # Vertical gradient
    for y in range(0, height, 4):
        t = y / height
        r = int(base[0] * (1 - t * 0.5) + mid[0] * (0.75 * math.sin(t * math.pi)))
        g = int(base[1] * (1 - t * 0.5) + mid[1] * (0.75 * math.sin(t * math.pi)))
        b = int(base[2] * (1 - t * 0.5) + mid[2] * (0.85 * math.sin(t * math.pi)))
        draw.rectangle([0, y, width, y + 4], fill=(min(r, 255), min(g, 255), min(b, 255)))

    # Glowing orbital rings (gravity field motif)
    glow = Image.new("RGB", (width, height), (0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = width // 2, int(height * (0.40 + (scene_idx % 3) * 0.05))
    for i in range(1, 6):
        rx = 120 + i * 95
        ry = 60 + i * 52
        gdraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=accent, width=6)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=10))
    img = Image.blend(img, glow, alpha=0.6)

    # Crisp subtle blueprint grid & star dust
    draw = ImageDraw.Draw(img)
    grid_color = (min(accent[0] // 4 + 12, 255), min(accent[1] // 4 + 12, 255), min(accent[2] // 4 + 18, 255))
    step = 90
    for x in range(0, width, step):
        draw.line([(x, 0), (x, height)], fill=grid_color, width=1)
    for y in range(0, height, step):
        draw.line([(0, y), (width, y)], fill=grid_color, width=1)

    rng = random.Random(1000 + scene_idx)
    for _ in range(120):
        px = rng.randint(20, width - 20)
        py = rng.randint(20, height - 20)
        rad = rng.choice([1, 1, 2, 3])
        draw.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(220, 235, 255))

    # Crisp inner orbital geometry
    for i in range(1, 4):
        rx = 150 + i * 110
        ry = 75 + i * 56
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=accent, width=2)
    draw.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=accent)
    draw.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill=base)

    img.save(dest, quality=92)
    return SceneVisual(scene_index=scene_idx, path=dest, kind="image", credit="Procedural Sci-Fi Visual")


def fetch_scene_visuals(
    scenes: list[Scene],
    settings: Settings,
    work_dir: Path,
    *,
    offline_only: bool = False,
    video_format: str = "short",
) -> list[SceneVisual]:
    work_dir.mkdir(parents=True, exist_ok=True)
    visuals: list[SceneVisual] = []
    use_ai_first = settings.visual_style in {"cinematic_ai", "ai", "illustrated"}

    for idx, scene in enumerate(scenes):
        found: SceneVisual | None = None
        if not offline_only:
            if use_ai_first:
                art_prompt = _build_painterly_prompt(scene, video_format=video_format)
                # 1. Cloudflare Workers AI FLUX.1-schnell (free tier, ZERO watermark!)
                found = _fetch_cloudflare_ai_image(art_prompt, settings, work_dir / f"scene_{idx:02d}.jpg")
                # 2. Pollinations.ai (100% free, ZERO API key!)
                if found is None:
                    found = _fetch_pollinations_ai_image(
                        art_prompt,
                        work_dir / f"scene_{idx:02d}.jpg",
                        video_format=video_format,
                        seed=random.randint(100, 99999),
                    )
            # 3. Optional free stock videos/photos (Pexels / Pixabay)
            if found is None and settings.pexels_api_key:
                found = _fetch_pexels_video(scene.visual_query, settings.pexels_api_key, work_dir / f"scene_{idx:02d}.mp4")
            if found is None and settings.pixabay_api_key:
                found = _fetch_pixabay_video(scene.visual_query, settings.pixabay_api_key, work_dir / f"scene_{idx:02d}.mp4")
            if found is None and settings.pexels_api_key:
                found = _fetch_pexels_photo(scene.visual_query, settings.pexels_api_key, work_dir / f"scene_{idx:02d}.jpg")
            if found is None and settings.pixabay_api_key:
                found = _fetch_pixabay_photo(scene.visual_query, settings.pixabay_api_key, work_dir / f"scene_{idx:02d}.jpg")
            # 4. NASA Image Library (100% free, ZERO API key!)
            if found is None:
                found = _fetch_nasa_image(scene.wiki_query or scene.visual_query, work_dir / f"scene_{idx:02d}.jpg")
            # 5. Wikimedia Commons archival photo (100% free, ZERO API key!)
            if found is None:
                found = _fetch_wikimedia_image(scene.wiki_query or scene.visual_query, work_dir / f"scene_{idx:02d}.jpg")
            # 6. Broad NASA gravity/space fallback
            if found is None:
                found = _fetch_nasa_image("gravity space physics laboratory", work_dir / f"scene_{idx:02d}.jpg")

        if found is None:
            w, h = (1920, 1080) if video_format == "long" else (settings.width, settings.height)
            found = _generate_scifi_backdrop(work_dir / f"scene_{idx:02d}.jpg", idx, w, h)
        else:
            found.scene_index = idx

        visuals.append(found)
        print(f"[visuals] Scene {idx + 1}/{len(scenes)}: {found.kind} ({found.credit})")

    return visuals
