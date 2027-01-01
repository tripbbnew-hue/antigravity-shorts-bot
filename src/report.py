from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT_DIR
from .history import IST, now_ist_str

REPORTS_DIR = ROOT_DIR / "reports"
DAILY_REPORT_MD = REPORTS_DIR / "daily_report.md"
LATEST_REPORT_JSON = REPORTS_DIR / "latest_report.json"


def _entry_ist_str(entry: dict[str, Any]) -> str:
    raw = str(entry.get("posted_at_ist") or "").strip()
    if raw:
        return raw
    ts = str(entry.get("timestamp") or "").strip()
    if ts:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return dt.astimezone(IST).strftime("%Y-%m-%d %I:%M %p IST")
        except Exception:
            pass
    return "Unknown time"


def _build_entry_markdown(entry: dict[str, Any]) -> str:
    fmt_label = "Long Horizontal (16:9)" if entry.get("format") == "long" else "Short Vertical (9:16)"
    yt_link = entry.get("youtube_url") or (
        f"https://youtube.com/shorts/{entry['youtube_id']}"
        if (entry.get("youtube_id") and entry.get("format") != "long")
        else (f"https://www.youtube.com/watch?v={entry['youtube_id']}" if entry.get("youtube_id") else "Not uploaded")
    )
    source_views = int(entry.get("source_views") or 0)
    source_str = entry.get("source_title") or entry.get("topic_slug", "")
    if source_views:
        source_str += f" ({source_views:,} views)"

    lines = [
        f"### {_entry_ist_str(entry)} — {entry.get('title', 'Untitled')}",
        f"- **Format**: `{fmt_label}` | **Duration**: `{entry.get('duration_sec', 0)}s` | **Size**: `{entry.get('size_mb', 0)} MB`",
        f"- **YouTube Link**: {yt_link}",
    ]
    if entry.get("instagram_id"):
        lines.append(f"- **Instagram ID**: `{entry.get('instagram_id')}`")
    lines.extend([
        f"- **Trending Topic / Source**: {source_str}",
        f"- **Hook Style**: `{entry.get('hook_style') or 'standard'}` | **Visual Theme**: `{entry.get('visual_theme') or 'cyan'}`",
        f"- **Is Video Mein Naya Kya Hai**: {entry.get('novelty_note') or 'Fresh viral anti-gravity angle with rotating visual theme and original narration.'}",
        "",
    ])
    return "\n".join(lines)


def write_post_report(entry: dict[str, Any] | None, history_posts: list[dict[str, Any]]) -> Path:
    """Persist structured JSON report, append to reports/daily_report.md, and update GitHub Step Summary."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if entry is not None:
        LATEST_REPORT_JSON.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Rebuild compact rolling Markdown report from most recent 60 posts (newest first!)
    ordered = list(reversed(history_posts[-60:]))
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    today_posts = [p for p in ordered if _entry_ist_str(p).startswith(today_ist)]
    long_posts = [p for p in ordered if p.get("format") == "long"]

    header_lines = [
        "# Anti-Gravity YouTube Automation — Daily Report",
        "",
        f"- **Last Updated**: {now_ist_str()}",
        f"- **Posts Today ({today_ist})**: `{len(today_posts)}` (Daily schedule: 09:00 AM, 01:30 PM, 07:30 PM IST Shorts — YouTube focus)",
        f"- **Weekly Horizontal Long Videos (16:9)**: `{len(long_posts)}` (Scheduled every Sunday 11:00 AM IST)",
        f"- **Total Logged Posts**: `{len(history_posts)}`",
        "",
        "---",
        "",
    ]
    body = "\n".join(_build_entry_markdown(p) for p in ordered)
    DAILY_REPORT_MD.write_text("\n".join(header_lines) + body, encoding="utf-8")

    # Also surface nicely inside GitHub Actions run summary page
    summary_path = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if entry is not None and summary_path:
        try:
            with Path(summary_path).open("a", encoding="utf-8") as sf:
                sf.write("\n" + _build_entry_markdown(entry) + "\n")
        except Exception:
            pass

    print(f"[report] Updated {DAILY_REPORT_MD} and {LATEST_REPORT_JSON}")
    return DAILY_REPORT_MD
