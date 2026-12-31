from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from .config import ASSETS_DIR, OUTPUT_DIR, Settings, ensure_dirs
from .history import HistoryStore
from .instagram_uploader import is_instagram_configured, upload_instagram_reel
from .report import write_post_report
from .scanner import find_viral_topic
from .script_gen import generate_script
from .tts import synthesize_scenes
from .video_builder import build_final_video
from .visuals import fetch_scene_visuals
from .youtube_uploader import is_youtube_configured, upload_youtube_short


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Free automated Anti-Gravity Shorts/Reels & Weekly Long Video scanner, creator, and uploader."
    )
    parser.add_argument(
        "--mode",
        choices=["dry-run", "build", "post"],
        default="build",
        help="dry-run = scan+script only; build = create MP4 locally; post = create MP4 and publish.",
    )
    parser.add_argument(
        "--format",
        choices=["short", "long"],
        default="short",
        help="short = 9:16 vertical Short/Reel; long = 16:9 horizontal weekly deep-dive video.",
    )
    parser.add_argument(
        "--topic",
        default="",
        help="Optional custom anti-gravity topic (skips viral search).",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use only offline seed topics & procedural visuals (great for smoke tests).",
    )
    parser.add_argument(
        "--platform",
        choices=["both", "youtube", "instagram"],
        default="both",
        help="Target platform(s) when --mode=post (long horizontal videos skip Instagram Reels).",
    )
    parser.add_argument(
        "--no-record",
        action="store_true",
        help="Do not update data/posted_history.json or reports/daily_report.md.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = Settings()
    ensure_dirs()
    history = HistoryStore()

    video_format = args.format
    hook_style, hook_instruction = history.pick_fresh_hook_style()
    visual_theme = history.pick_fresh_visual_theme()
    previous_titles = [p.get("title", "") for p in history.recent_posts(20) if p.get("title")]

    run_stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    work_dir = ASSETS_DIR / run_stamp
    work_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"=== Anti-Gravity Bot | mode={args.mode} | format={video_format} "
        f"| lang={settings.video_language} | hook={hook_style} | theme={visual_theme} ==="
    )

    # 1. Scan unique viral topic
    topic = find_viral_topic(
        settings,
        history,
        custom_topic=args.topic,
        offline_only=args.offline,
        video_format=video_format,
    )
    print(f"[main] Topic slug: {topic.slug} | source={topic.source_type}")

    # 2. Generate 100% original script explicitly distinct from previous videos
    script = generate_script(
        topic,
        settings,
        video_format=video_format,
        hook_style=hook_style,
        hook_instruction=hook_instruction,
        previous_titles=previous_titles,
    )
    metadata_path = OUTPUT_DIR / "latest_metadata.json"
    metadata_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "video_format": video_format,
        "hook_style": hook_style,
        "visual_theme": visual_theme,
        "topic": {
            "slug": topic.slug,
            "title": topic.title,
            "source_type": topic.source_type,
            "source_video_id": topic.source_video_id,
            "source_url": topic.source_url,
            "view_count": topic.view_count,
        },
        "script": script.to_dict(),
    }
    metadata_path.write_text(json.dumps(metadata_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[main] Saved script metadata to {metadata_path}")

    if args.mode == "dry-run":
        print("\n--- DRY RUN SCRIPT PREVIEW ---")
        print(f"Format: {video_format} | Hook: {hook_style} | Theme: {visual_theme}")
        print(f"Title: {script.youtube_title}")
        print(f"Badge: {script.badge_text}")
        print(f"What's New: {script.novelty_note}")
        for idx, sc in enumerate(script.scenes, 1):
            print(f"  Scene {idx}: {sc.subtitle_text}")
        return 0

    # 3. Studio-mastered free neural voiceover (edge-tts + warm podcast EQ)
    scene_audios = synthesize_scenes(script.scenes, settings, work_dir / "audio")
    total_dur = sum(a.duration_sec for a in scene_audios)

    # 4. Free visuals (Cloudflare FLUX / Pollinations AI art -> stock -> NASA -> Wikimedia -> Sci-Fi backdrop)
    scene_visuals = fetch_scene_visuals(
        script.scenes,
        settings,
        work_dir / "visuals",
        offline_only=args.offline,
        video_format=video_format,
    )

    # 5. Build 9:16 vertical Short or 16:9 horizontal weekly documentary with 2D talking host
    out_name = "latest_long.mp4" if video_format == "long" else "latest_short.mp4"
    final_mp4 = OUTPUT_DIR / out_name
    build_final_video(
        scene_audios=scene_audios,
        scene_visuals=scene_visuals,
        badge_text=script.badge_text,
        title_text=script.title,
        settings=settings,
        work_dir=work_dir / "render",
        final_mp4=final_mp4,
        video_format=video_format,
        theme=visual_theme,
    )
    size_mb = final_mp4.stat().st_size / (1024 * 1024)

    youtube_id = ""
    instagram_id = ""

    if args.mode == "post":
        want_yt = args.platform in {"both", "youtube"} and settings.enable_youtube_upload
        want_ig = (
            video_format == "short"
            and args.platform in {"both", "instagram"}
            and settings.enable_instagram_upload
        )

        if want_yt:
            if is_youtube_configured(settings):
                try:
                    youtube_id = upload_youtube_short(
                        final_mp4, script, settings, video_format=video_format
                    )
                except Exception as exc:
                    print(f"[main] ERROR: YouTube upload failed: {exc}")
            else:
                print("[main] Skipping YouTube upload (secrets not configured yet).")

        if want_ig:
            if is_instagram_configured(settings):
                try:
                    instagram_id = upload_instagram_reel(final_mp4, script, settings)
                except Exception as exc:
                    print(f"[main] ERROR: Instagram upload failed: {exc}")
            else:
                print("[main] Skipping Instagram upload (secrets not configured yet).")
        elif video_format == "long":
            print("[main] Skipping Instagram Reels upload for 16:9 horizontal long video.")

        if not args.no_record and (youtube_id or instagram_id):
            entry = history.record_post(
                topic_slug=topic.slug,
                title=script.youtube_title or script.title,
                source_title=topic.title,
                source_video_id=topic.source_video_id,
                source_url=topic.source_url,
                source_views=topic.view_count,
                youtube_id=youtube_id,
                instagram_id=instagram_id,
                video_format=video_format,
                hook_style=hook_style,
                visual_theme=visual_theme,
                novelty_note=script.novelty_note,
                duration_sec=total_dur,
                size_mb=size_mb,
            )
            write_post_report(entry, history.data["posts"])
            print("[main] Updated data/posted_history.json and reports/daily_report.md")
        elif not youtube_id and not instagram_id:
            print("[main] No uploads completed; history not modified so topic can retry next run.")

    print(f"[main] Done! Output video: {final_mp4} ({size_mb:.2f} MB, {total_dur:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
