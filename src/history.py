from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import HISTORY_FILE


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:70] or "antigravity-topic"


class HistoryStore:
    def __init__(self, path: Path = HISTORY_FILE) -> None:
        self.path = path
        self.data: dict[str, Any] = {
            "used_video_ids": [],
            "used_topic_slugs": [],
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
                self.data["posts"] = list(loaded.get("posts", []))
        except Exception:
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def is_video_used(self, video_id: str) -> bool:
        return bool(video_id) and video_id in set(self.data["used_video_ids"])

    def is_topic_used(self, slug: str) -> bool:
        return bool(slug) and slug in set(self.data["used_topic_slugs"])

    def record_post(
        self,
        *,
        topic_slug: str,
        title: str,
        source_video_id: str = "",
        source_url: str = "",
        youtube_id: str = "",
        instagram_id: str = "",
    ) -> None:
        if source_video_id and source_video_id not in self.data["used_video_ids"]:
            self.data["used_video_ids"].append(source_video_id)
        if topic_slug and topic_slug not in self.data["used_topic_slugs"]:
            self.data["used_topic_slugs"].append(topic_slug)
        self.data["posts"].append(
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "topic_slug": topic_slug,
                "title": title,
                "source_video_id": source_video_id,
                "source_url": source_url,
                "youtube_id": youtube_id,
                "instagram_id": instagram_id,
            }
        )
        # Keep history bounded
        self.data["posts"] = self.data["posts"][-200:]
        self.save()
