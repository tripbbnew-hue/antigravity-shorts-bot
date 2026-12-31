"""
One-time helper to generate YOUTUBE_REFRESH_TOKEN for GitHub Actions.

Usage:
  1. Download OAuth 2.0 Desktop Client JSON from Google Cloud Console
     (Enable 'YouTube Data API v3' first).
  2. Save it next to this repo as `client_secret.json`.
  3. Run locally:
       pip install google-auth-oauthlib
       python scripts/setup_youtube_oauth.py
  4. Copy the printed CLIENT_ID, CLIENT_SECRET, and REFRESH_TOKEN into
     GitHub Repo -> Settings -> Secrets and variables -> Actions.
"""

from __future__ import annotations

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> None:
    secret_path = Path("client_secret.json")
    if not secret_path.exists():
        raise SystemExit(
            "client_secret.json not found! Download it from Google Cloud Console "
            "(APIs & Services -> Credentials -> OAuth 2.0 Client IDs -> Desktop App)."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    raw = json.loads(secret_path.read_text(encoding="utf-8"))
    cfg = raw.get("installed") or raw.get("web") or {}

    print("\n=== ADD THESE 3 VALUES AS GITHUB ACTIONS SECRETS ===")
    print(f"YOUTUBE_CLIENT_ID={cfg.get('client_id', '')}")
    print(f"YOUTUBE_CLIENT_SECRET={cfg.get('client_secret', '')}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token or ''}")
    print("====================================================\n")


if __name__ == "__main__":
    main()
