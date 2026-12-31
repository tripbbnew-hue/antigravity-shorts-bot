from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

import requests

from .config import Settings


@dataclass
class StagedMedia:
    public_url: str
    release_id: int
    tag_name: str


def stage_video_on_github_release(video_path: Path, settings: Settings) -> StagedMedia:
    """
    Uploads an MP4 to a temporary GitHub Release on a PUBLIC repository so Meta's
    Instagram Graph API can download it via a clean HTTPS URL — 100% free!
    """
    if not settings.github_token or not settings.github_repository:
        raise RuntimeError(
            "GITHUB_TOKEN and GITHUB_REPOSITORY are required for GitHub Releases media staging."
        )

    repo = settings.github_repository
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    tag = f"tmp-reel-{int(time.time())}"

    create_resp = requests.post(
        f"https://api.github.com/repos/{repo}/releases",
        headers=headers,
        json={
            "tag_name": tag,
            "name": f"Temp Reel Asset ({tag})",
            "body": "Temporary public asset for Instagram Reels Graph API ingestion. Auto-deleted after publish.",
            "draft": False,
            "prerelease": True,
        },
        timeout=30,
    )
    if create_resp.status_code not in (200, 201):
        raise RuntimeError(f"Failed creating temp GitHub Release ({create_resp.status_code}): {create_resp.text[:300]}")

    release = create_resp.json()
    release_id = int(release["id"])
    upload_url = release["upload_url"].split("{", 1)[0]

    print(f"[host_temp] Uploading {video_path.name} to temporary GitHub Release {tag}...")
    with video_path.open("rb") as fh:
        upload_resp = requests.post(
            f"{upload_url}?name={video_path.name}",
            headers={
                "Authorization": f"Bearer {settings.github_token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "video/mp4",
            },
            data=fh,
            timeout=180,
        )
    if upload_resp.status_code not in (200, 201):
        cleanup_github_release(release_id, tag, settings)
        raise RuntimeError(f"Failed uploading MP4 asset ({upload_resp.status_code}): {upload_resp.text[:300]}")

    public_url = upload_resp.json()["browser_download_url"]
    print(f"[host_temp] Public staging URL ready: {public_url}")
    return StagedMedia(public_url=public_url, release_id=release_id, tag_name=tag)


def cleanup_github_release(release_id: int, tag_name: str, settings: Settings) -> None:
    if not settings.github_token or not settings.github_repository:
        return
    repo = settings.github_repository
    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        requests.delete(f"https://api.github.com/repos/{repo}/releases/{release_id}", headers=headers, timeout=20)
        requests.delete(f"https://api.github.com/repos/{repo}/git/refs/tags/{tag_name}", headers=headers, timeout=20)
        print(f"[host_temp] Cleaned up temporary release {tag_name}.")
    except Exception as exc:
        print(f"[host_temp] Warning: could not clean up temp release {tag_name}: {exc}")
