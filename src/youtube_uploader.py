from __future__ import annotations

from pathlib import Path

from .config import Settings
from .script_gen import VideoScript


def is_youtube_configured(settings: Settings) -> bool:
    return bool(settings.youtube_client_id and settings.youtube_client_secret and settings.youtube_refresh_token)


def upload_youtube_short(
    video_path: Path,
    script: VideoScript,
    settings: Settings,
    *,
    video_format: str = "short",
) -> str:
    """Upload a vertical Short (9:16) or horizontal Long video (16:9) via YouTube Data API v3."""
    if not is_youtube_configured(settings):
        raise RuntimeError(
            "YouTube OAuth secrets missing (YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN)."
        )

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        token=None,
        refresh_token=settings.youtube_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.youtube_client_id,
        client_secret=settings.youtube_client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    creds.refresh(Request())

    youtube = build("youtube", "v3", credentials=creds, cache_discovery=False)

    is_short = video_format != "long"
    title = script.youtube_title.strip() or script.title
    if is_short and "#shorts" not in title.lower():
        title = f"{title[:88]} #shorts"
    elif not is_short:
        title = title.replace("#shorts", "").replace("#Shorts", "").strip()
    title = title[:100]

    description = script.youtube_description.strip()
    if is_short and "#shorts" not in description.lower():
        description = f"{description}\n\n#shorts #antigravity #science"
    elif not is_short:
        description = description.replace("#shorts", "").replace("#Shorts", "").strip()
        if "#antigravity" not in description.lower():
            description = f"{description}\n\n#antigravity #science #physics #documentary"

    body = {
        "snippet": {
            "title": title,
            "description": description[:4900],
            "tags": script.youtube_tags[:15],
            "categoryId": settings.youtube_category_id,
            "defaultLanguage": "hi" if settings.video_language in {"hinglish", "hindi"} else "en",
        },
        "status": {
            "privacyStatus": settings.youtube_privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"[youtube] Uploading '{title}' ({settings.youtube_privacy_status})...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[youtube] Upload progress: {int(status.progress() * 100)}%")

    video_id = str(response.get("id", ""))
    out_url = f"https://youtube.com/shorts/{video_id}" if is_short else f"https://www.youtube.com/watch?v={video_id}"
    print(f"[youtube] Uploaded successfully: {out_url}")
    return video_id
