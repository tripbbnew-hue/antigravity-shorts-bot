from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import HISTORY_FILE

IST = timezone(timedelta(hours=5, minutes=30))

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "all", "can", "into",
    "about", "over", "after", "before", "how", "why", "what", "when", "who",
    "did", "just", "really", "could", "would", "anti", "gravity", "antigravity",
    "theory", "theories", "experiment", "experiments", "mystery", "incident",
    "secret", "shorts", "short", "video", "youtube", "science", "physics",
    "history", "facts", "fact", "kya", "hai", "aur", "mein", "nahi", "ye",
    "yeh", "kiya", "thi", "tha", "ke", "ka", "ki", "ko", "se", "par", "ek",
    "bhi", "hua", "hui", "sach", "jaaniye", "dekho", "break", "explained",
}

HOOK_STYLES: list[tuple[str, str]] = [
    ("myth-vs-fact", "Open by challenging a viral myth immediately and promising the real lab verdict."),
    ("timeline-mystery", "Open with an exact year + location timestamp like a classified case file."),
    ("what-if-twist", "Open with a bold 'What if...' question that flips common physics upside down."),
    ("hidden-document", "Open by referencing a real patent, leaked memo, or forgotten university paper."),
    ("countdown-shock", "Open with a shocking claim or statistic first, then rewind to explain how it happened."),
]

VISUAL_THEMES: list[str] = ["cyan", "amber", "violet", "emerald", "crimson"]


def now_ist_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %I:%M %p IST")


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:70] or "antigravity-topic"


def extract_core_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+", (text or "").lower())
    return {t for t in tokens if len(t) >= 3 and t not in STOP_WORDS}


def token_similarity(a: str, b: str) -> float:
    ta = extract_core_tokens(a)
    tb = extract_core_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    smaller = min(len(ta), len(tb))
    return inter / max(1, smaller)


class HistoryStore:
    def __init__(self, path: Path = HISTORY_FILE) -> None:
        self.path = path
        self.data: dict[str, Any] = {
            "used_video_ids": [],
            "used_topic_slugs": [],
            "used_long_slugs": [],
            "posts": [],
        }
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data["used_video_ids"] = list(loaded.get("used_video_ids", []))
                self.data["used_topic_slugs"] = list(loaded.get("used_topic_slugs", []))
                self.data["used_long_slugs"] = list(loaded.get("used_long_slugs", []))
                self.data["posts"] = list(loaded.get("posts", []))
        except Exception:
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def is_video_used(self, video_id: str, *, video_format: str = "short") -> bool:
        if not video_id:
            return False
        if video_format == "long":
            long_ids = {p.get("source_video_id") for p in self.data["posts"] if p.get("format") == "long"}
            return video_id in long_ids
        return video_id in set(self.data["used_video_ids"])

    def is_topic_used(self, slug: str, *, video_format: str = "short") -> bool:
        if not slug:
            return False
        if video_format == "long":
            return slug in set(self.data["used_long_slugs"])
        return slug in set(self.data["used_topic_slugs"])

    def is_title_too_similar(
        self,
        title: str,
        *,
        video_format: str = "short",
        threshold: float = 0.55,
    ) -> bool:
        if not title:
            return False
        posts = self.data["posts"]
        if video_format == "long":
            compare_titles = [p.get("title", "") for p in posts if p.get("format") == "long"]
            compare_titles += [p.get("source_title", "") for p in posts if p.get("format") == "long"]
        else:
            compare_titles = [p.get("title", "") for p in posts]
            compare_titles += [p.get("source_title", "") for p in posts]
            compare_titles += [s.replace("-", " ") for s in self.data["used_topic_slugs"]]

        for prev in compare_titles:
            if prev and token_similarity(title, prev) >= threshold:
                return True
        return False

    def recent_posts(self, limit: int = 20) -> list[dict[str, Any]]:
        return list(self.data["posts"][-limit:])

    def pick_fresh_hook_style(self) -> tuple[str, str]:
        recent_hooks = [p.get("hook_style", "") for p in self.data["posts"][-3:]]
        for name, instruction in HOOK_STYLES:
            if name not in recent_hooks:
                return name, instruction
        idx = len(self.data["posts"]) % len(HOOK_STYLES)
        return HOOK_STYLES[idx]

    def pick_fresh_visual_theme(self) -> str:
        recent_themes = [p.get("visual_theme", "") for p in self.data["posts"][-2:]]
        for theme in VISUAL_THEMES:
            if theme not in recent_themes:
                return theme
        idx = len(self.data["posts"]) % len(VISUAL_THEMES)
        return VISUAL_THEMES[idx]

    def record_post(
        self,
        *,
        topic_slug: str,
        title: str,
        source_title: str = "",
        source_video_id: str = "",
        source_url: str = "",
        source_views: int = 0,
        youtube_id: str = "",
        instagram_id: str = "",
        video_format: str = "short",
        hook_style: str = "",
        visual_theme: str = "cyan",
        novelty_note: str = "",
        duration_sec: float = 0.0,
        size_mb: float = 0.0,
    ) -> dict[str, Any]:
        if video_format == "long":
            if topic_slug and topic_slug not in self.data["used_long_slugs"]:
                self.data["used_long_slugs"].append(topic_slug)
        else:
            if source_video_id and source_video_id not in self.data["used_video_ids"]:
                self.data["used_video_ids"].append(source_video_id)
            if topic_slug and topic_slug not in self.data["used_topic_slugs"]:
                self.data["used_topic_slugs"].append(topic_slug)

        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "posted_at_ist": now_ist_str(),
            "format": video_format,
            "topic_slug": topic_slug,
            "title": title,
            "source_title": source_title,
            "source_video_id": source_video_id,
            "source_url": source_url,
            "source_views": source_views,
            "youtube_id": youtube_id,
            "youtube_url": f"https://youtube.com/shorts/{youtube_id}" if (youtube_id and video_format == "short") else (f"https://www.youtube.com/watch?v={youtube_id}" if youtube_id else ""),
            "instagram_id": instagram_id,
            "hook_style": hook_style,
            "visual_theme": visual_theme,
            "novelty_note": novelty_note,
            "duration_sec": round(duration_sec, 1),
            "size_mb": round(size_mb, 2),
        }
        self.data["posts"].append(entry)
        self.data["posts"] = self.data["posts"][-250:]
        self.save()
        return entry
