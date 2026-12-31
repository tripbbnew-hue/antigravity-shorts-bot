from __future__ import annotations

import json
import math
import random
import re
from dataclasses import dataclass, field
from typing import Any

import requests

from .config import SEED_TOPICS_FILE, Settings
from .history import HistoryStore, slugify

CORE_ANTIGRAVITY_KEYWORDS = (
    "anti gravity",
    "antigravity",
    "anti-gravity",
    "levitation",
    "hutchison",
    "townsend brown",
    "biefeld",
    "die glocke",
    "nazi bell",
    "podkletnov",
    "superconductor",
    "otis carr",
    "emdrive",
    "em drive",
    "searl",
    "greenglow",
    "electrogravit",
    "zero point",
    "warp drive",
    "propulsion",
)

ANTI_GRAVITY_KEYWORDS = CORE_ANTIGRAVITY_KEYWORDS + (
    "gravity",
    "tesla",
    "incident",
    "theory",
    "experiment",
    "mystery",
    "secret",
    "nasa",
    "patent",
    "physics",
    "ufo",
)

BLOCKED_CANDIDATE_TERMS = (
    "gravity falls",
    "disney",
    "cartoon",
    "anime",
    "minecraft",
    "roblox",
    "fortnite",
    "gameplay",
    "trailer",
    "movie scene",
    "official video",
    "music video",
    "lyrics",
    "full podcast",
    "3 hours",
    "meditation",
    "frequency 432",
    "sleep",
    "asmr",
    "song",
)


@dataclass
class ViralTopic:
    slug: str
    title: str
    summary: str
    source_type: str  # "youtube_scan" | "seed_bank" | "custom_topic"
    source_video_id: str = ""
    source_url: str = ""
    view_count: int = 0
    channel: str = ""
    transcript_excerpt: str = ""
    year: str = ""
    hook_hint: str = ""
    visual_keywords: list[str] = field(default_factory=list)
    wiki_queries: list[str] = field(default_factory=list)
    score: float = 0.0


def _score_candidate(title: str, description: str, views: int, duration_sec: int) -> float:
    text = f"{title} {description}".lower()
    if any(bad in text for bad in BLOCKED_CANDIDATE_TERMS):
        return 0.0
    if not any(core in text for core in CORE_ANTIGRAVITY_KEYWORDS):
        return 0.0
    keyword_hits = sum(1 for kw in ANTI_GRAVITY_KEYWORDS if kw in text)
    if keyword_hits == 0:
        return 0.0

    # Logarithmic view score rewards viral reach without letting 1 mega-video dominate forever
    view_score = math.log10(max(views, 10)) * 2.0

    # Prefer focused explainers / Shorts (30s - 10min)
    dur_bonus = 2.0 if 35 <= duration_sec <= 600 else 0.5
    history_bonus = 1.5 if any(w in text for w in ("19", "20", "incident", "theory", "history", "experiment", "patent", "secret", "mystery")) else 0.0

    return view_score + keyword_hits * 1.4 + dur_bonus + history_bonus


def _parse_iso_duration(iso_dur: str) -> int:
    match = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_dur or "")
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def _fetch_transcript_excerpt(video_id: str, max_chars: int = 2400) -> str:
    if not video_id:
        return ""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            entries = YouTubeTranscriptApi.get_transcript(video_id, languages=["hi", "en", "en-US", "en-GB"])
            text = " ".join(item.get("text", "") for item in entries)
        else:
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id, languages=["hi", "en", "en-US", "en-GB"])
            text = " ".join(getattr(snippet, "text", "") for snippet in fetched)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:max_chars]
    except Exception:
        return ""


def _search_via_youtube_api(settings: Settings, query: str) -> list[dict[str, Any]]:
    search_url = "https://www.googleapis.com/youtube/v3/search"
    resp = requests.get(
        search_url,
        params={
            "part": "snippet",
            "q": query,
            "type": "video",
            "order": "viewCount",
            "maxResults": 8,
            "relevanceLanguage": "en",
            "key": settings.youtube_api_key,
        },
        timeout=20,
    )
    resp.raise_for_status()
    items = resp.json().get("items", [])
    video_ids = [item["id"]["videoId"] for item in items if item.get("id", {}).get("videoId")]
    if not video_ids:
        return []

    stats_resp = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(video_ids),
            "key": settings.youtube_api_key,
        },
        timeout=20,
    )
    stats_resp.raise_for_status()

    results: list[dict[str, Any]] = []
    for item in stats_resp.json().get("items", []):
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        details = item.get("contentDetails", {})
        duration_sec = _parse_iso_duration(details.get("duration", ""))
        results.append(
            {
                "id": item.get("id", ""),
                "title": snippet.get("title", ""),
                "description": snippet.get("description", ""),
                "channel": snippet.get("channelTitle", ""),
                "view_count": int(stats.get("viewCount", 0) or 0),
                "duration": duration_sec,
                "url": f"https://www.youtube.com/watch?v={item.get('id', '')}",
            }
        )
    return results


def _search_via_ytdlp(query: str, max_results: int = 8) -> list[dict[str, Any]]:
    import yt_dlp

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "socket_timeout": 15,
    }
    results: list[dict[str, Any]] = []
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f"ytsearch{max_results}:{query}", download=False)
        for entry in (info or {}).get("entries", []) or []:
            if not entry or not entry.get("id"):
                continue
            vid = entry["id"]
            results.append(
                {
                    "id": vid,
                    "title": entry.get("title") or "",
                    "description": entry.get("description") or "",
                    "channel": entry.get("channel") or entry.get("uploader") or "",
                    "view_count": int(entry.get("view_count") or 0),
                    "duration": int(entry.get("duration") or 0),
                    "url": f"https://www.youtube.com/watch?v={vid}",
                }
            )
    return results


def load_seed_topics() -> list[dict[str, Any]]:
    if not SEED_TOPICS_FILE.exists():
        return []
    return json.loads(SEED_TOPICS_FILE.read_text(encoding="utf-8"))


def pick_seed_topic(history: HistoryStore, *, video_format: str = "short") -> ViralTopic:
    seeds = load_seed_topics()
    if not seeds:
        return ViralTopic(
            slug="anti-gravity-history-overview",
            title="History's Most Mysterious Anti-Gravity Experiments",
            summary="From Tesla-inspired flying discs to superconducting weight-loss claims, scientists and inventors have tried to defy gravity for a century.",
            source_type="seed_bank",
            year="1921-1996",
            hook_hint="Kya humans sach mein gravity ko tod paye hain? Past ke 3 sabse ajeeb incidents dekho!",
            visual_keywords=["space gravity galaxy", "vintage physics lab", "lightning tesla coil", "superconductor smoke"],
            wiki_queries=["Gravity", "Tesla coil", "Superconductivity"],
        )

    unused = [
        item for item in seeds
        if not history.is_topic_used(item["slug"], video_format=video_format)
        and not history.is_title_too_similar(item["title"], video_format=video_format)
    ]
    chosen = random.choice(unused) if unused else random.choice(seeds)
    return ViralTopic(
        slug=chosen["slug"],
        title=chosen["title"],
        summary=chosen["summary"],
        source_type="seed_bank",
        year=chosen.get("year", ""),
        hook_hint=chosen.get("hook_hint", ""),
        visual_keywords=list(chosen.get("visual_keywords", [])),
        wiki_queries=list(chosen.get("wiki_queries", [])),
        score=5.0,
    )


def _infer_wiki_queries(title: str) -> list[str]:
    low = title.lower()
    if "podkletnov" in low or "superconductor" in low:
        return ["Superconductivity", "Meissner effect", "Liquid nitrogen", "General relativity", "Physics laboratory"]
    if "hutchison" in low or "tesla" in low:
        return ["Tesla coil", "Van de Graaff generator", "Lightning", "Oscilloscope", "Electromagnetism"]
    if "townsend" in low or "biefeld" in low or "lifter" in low:
        return ["Ionocraft", "Capacitor", "Coolidge tube", "High voltage", "Electromagnetism"]
    if "glocke" in low or "nazi" in low or "bell" in low:
        return ["Project Riese", "World War II bunker", "Mercury (element)", "Turbine", "Underground bunker"]
    if "carr" in low or "saucer" in low or "otc" in low:
        return ["Nikola Tesla", "Flying saucer", "Moon surface", "Aerospace engineering", "Patent drawing"]
    if "emdrive" in low or "nasa" in low or "thruster" in low:
        return ["Spacecraft propulsion", "Ion thruster", "Rocket engine", "Isaac Newton", "Deep space"]
    if "warp" in low or "alcubierre" in low or "heim" in low:
        return ["Spacetime", "Black hole", "General relativity", "NASA spacecraft", "Galaxy"]
    if "searl" in low or "magnet" in low:
        return ["Magnet", "Faraday cage", "Electric generator", "Copper coil", "Electromagnetism"]
    return ["Tesla coil", "Superconductivity", "General relativity", "Spacetime", "Physics laboratory"]


def find_viral_topic(
    settings: Settings,
    history: HistoryStore,
    *,
    custom_topic: str = "",
    offline_only: bool = False,
    video_format: str = "short",
) -> ViralTopic:
    if custom_topic.strip():
        clean = custom_topic.strip()
        return ViralTopic(
            slug=slugify(clean),
            title=clean,
            summary=f"Explore the historical background, mystery, claims, and scientific reality behind: {clean}.",
            source_type="custom_topic",
            visual_keywords=[clean, "physics laboratory dark", "space gravity cosmos", "vintage archive mystery"],
            wiki_queries=_infer_wiki_queries(clean),
            score=10.0,
        )

    if offline_only:
        return pick_seed_topic(history, video_format=video_format)

    queries = list(settings.search_queries)
    random.shuffle(queries)
    candidates: list[ViralTopic] = []
    seen_ids: set[str] = set()

    query_batch = 6 if video_format == "long" else 5
    for query in queries[:query_batch]:
        rows: list[dict[str, Any]] = []
        if settings.youtube_api_key:
            try:
                rows = _search_via_youtube_api(settings, query)
            except Exception as exc:
                print(f"[scanner] YouTube API search failed for '{query}': {exc}")
        if not rows:
            try:
                rows = _search_via_ytdlp(query, max_results=8)
            except Exception as exc:
                print(f"[scanner] yt-dlp search failed for '{query}': {exc}")

        for row in rows:
            vid = row.get("id", "")
            row_title = row.get("title", "")
            if not vid or vid in seen_ids or history.is_video_used(vid, video_format=video_format):
                continue
            seen_ids.add(vid)
            dur = int(row.get("duration") or 0)
            if video_format == "long":
                if dur and (dur < 120 or dur > 2400):
                    continue
            else:
                if dur and (dur < settings.min_video_duration_sec or dur > settings.max_video_duration_sec):
                    continue
            slug = slugify(row_title)
            if history.is_topic_used(slug, video_format=video_format):
                continue
            if history.is_title_too_similar(row_title, video_format=video_format):
                print(f"[scanner] Skipping similar/duplicate topic: '{row_title[:60]}'")
                continue
            score = _score_candidate(
                row_title,
                row.get("description", ""),
                int(row.get("view_count") or 0),
                dur,
            )
            if score <= 0:
                continue
            candidates.append(
                ViralTopic(
                    slug=slug,
                    title=row_title,
                    summary=(row.get("description") or "")[:700],
                    source_type="youtube_scan",
                    source_video_id=vid,
                    source_url=row.get("url", ""),
                    view_count=int(row.get("view_count") or 0),
                    channel=row.get("channel", ""),
                    score=score,
                    visual_keywords=["physics laboratory dark", "space gravity cosmos", "vintage science mystery", "electricity tesla coil"],
                    wiki_queries=_infer_wiki_queries(row_title),
                )
            )

    if not candidates:
        print("[scanner] No new online viral videos found; using curated seed topic bank.")
        return pick_seed_topic(history, video_format=video_format)

    candidates.sort(key=lambda c: c.score, reverse=True)
    # Pick randomly among top 3 fresh trending candidates so runs stay exciting & diverse
    top_pool = candidates[: max(1, min(3, settings.max_viral_candidates, len(candidates)))]
    chosen = top_pool[0] if video_format == "long" else random.choice(top_pool)

    print(
        f"[scanner] Selected viral topic ({video_format}): '{chosen.title}' "
        f"(views={chosen.view_count:,}, score={chosen.score:.2f}, id={chosen.source_video_id})"
    )
    transcript = _fetch_transcript_excerpt(chosen.source_video_id)
    if transcript:
        chosen.transcript_excerpt = transcript
        print(f"[scanner] Scanned transcript excerpt ({len(transcript)} chars).")
    else:
        print("[scanner] No public transcript available; using title + description metadata.")
    return chosen
