from __future__ import annotations

import time
from pathlib import Path

import requests

from .config import Settings
from .host_temp import StagedMedia, cleanup_github_release, stage_video_on_github_release
from .script_gen import VideoScript


def is_instagram_configured(settings: Settings) -> bool:
    return bool(settings.ig_user_id and settings.ig_access_token)


def _wait_for_container(creation_id: str, settings: Settings, timeout_sec: int = 240) -> None:
    base = f"https://graph.facebook.com/{settings.ig_graph_version}"
    deadline = time.time() + timeout_sec

    while time.time() < deadline:
        resp = requests.get(
            f"{base}/{creation_id}",
            params={
                "fields": "status_code,status",
                "access_token": settings.ig_access_token,
            },
            timeout=20,
        )
        resp.raise_for_status()
        payload = resp.json()
        code = payload.get("status_code", "")
        print(f"[instagram] Container status: {code or 'PROCESSING'}")
        if code == "FINISHED":
            return
        if code == "ERROR":
            raise RuntimeError(f"Instagram media processing failed: {payload}")
        time.sleep(8)

    raise TimeoutError(f"Instagram container {creation_id} did not finish processing within {timeout_sec}s.")


def upload_instagram_reel(video_path: Path, script: VideoScript, settings: Settings) -> str:
    """Publish a Reel via the official Meta Instagram Graph API."""
    if not is_instagram_configured(settings):
        raise RuntimeError("Instagram Graph API secrets missing (IG_USER_ID, IG_ACCESS_TOKEN).")

    staged: StagedMedia | None = None
    public_url = settings.ig_public_video_url_override.strip()

    try:
        if not public_url:
            if not settings.stage_media_on_github_releases:
                raise RuntimeError(
                    "Instagram Reels API requires a public HTTPS video URL. "
                    "Enable STAGE_MEDIA_ON_GITHUB_RELEASES=true on a public repo or set IG_PUBLIC_VIDEO_URL_OVERRIDE."
                )
            staged = stage_video_on_github_release(video_path, settings)
            public_url = staged.public_url

        base = f"https://graph.facebook.com/{settings.ig_graph_version}"
        caption = script.instagram_caption.strip() or f"{script.title}\n\n#antigravity #science #reels"

        print("[instagram] Creating Reels media container...")
        create_resp = requests.post(
            f"{base}/{settings.ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": public_url,
                "caption": caption[:2150],
                "share_to_feed": "true",
                "access_token": settings.ig_access_token,
            },
            timeout=40,
        )
        if create_resp.status_code not in (200, 201):
            raise RuntimeError(f"IG create container failed ({create_resp.status_code}): {create_resp.text[:400]}")

        creation_id = create_resp.json()["id"]
        _wait_for_container(creation_id, settings)

        print("[instagram] Publishing Reel...")
        publish_resp = requests.post(
            f"{base}/{settings.ig_user_id}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": settings.ig_access_token,
            },
            timeout=40,
        )
        if publish_resp.status_code not in (200, 201):
            raise RuntimeError(f"IG publish failed ({publish_resp.status_code}): {publish_resp.text[:400]}")

        media_id = str(publish_resp.json()["id"])
        print(f"[instagram] Reel published successfully! media_id={media_id}")
        return media_id
    finally:
        if staged and settings.delete_staged_release_after_post:
            cleanup_github_release(staged.release_id, staged.tag_name, settings)
