# Anti-Gravity Auto Shorts & Reels Bot (100% Free Pipeline)

Ye automation **past anti-gravity theories & historical incidents** par viral videos ko scan karta hai, unke metadata/transcript se **original Hinglish/Hindi script** banata hai, **free neural voiceover (`edge-tts`) + free visuals (Pexels/Pixabay/Wikimedia) + animated ASS captions** ke saath **9:16 vertical Short/Reel (1080×1920)** render karta hai, aur **YouTube Shorts + Instagram Reels** par **GitHub Actions** ke through automatically post karta hai — **PC off ho tab bhi!**

---

## Pipeline Flow

```text
Viral Scanner (YouTube Data API v3 / yt-dlp + Transcript Scan + Seed Bank fallback)
        ↓
Original Script Generator (Gemini Free Tier / Groq Free Tier / Curated Fallback)
        ↓
Free Neural Voiceover (edge-tts: hi-IN-MadhurNeural / hi-IN-SwaraNeural)
        ↓
Visuals Fetcher (Pexels → Pixabay → Wikimedia Commons archival photos → Sci-Fi Backdrop)
        ↓
FFmpeg Vertical Builder (1080×1920, Ken Burns zoom, top badge, ambient drone, ASS subtitles)
        ↓
Auto Post: YouTube Data API v3 (Shorts) + Instagram Graph API (Reels via temp GitHub Release URL)
        ↓
Update data/posted_history.json (no duplicate videos/topics!)
```

> **Copyright Safety**: Ye bot kisi dusre creator ki video download ya re-upload **nahi** karta. Sirf topic/views/transcript se inspiration lekar 100% original script aur free stock / public-domain visuals se nayi video banata hai.

---

## Quick Local Test (Zero API Keys Required!)

```bash
# Ubuntu / Debian
sudo apt-get update && sudo apt-get install -y ffmpeg fonts-dejavu-core fonts-noto-core

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1) Sirf topic scan + script preview
python -m src.main --mode dry-run

# 2) Full 9:16 MP4 generate karo (output/latest_short.mp4)
python -m src.main --mode build
```

---

## Free Cloud Auto-Posting Setup (GitHub Actions)

### Step 1: GitHub Repo Banao
1. Is folder ko ek naye GitHub repository mein push karo.
2. **Note (Instagram ke liye)**: Agar aap GitHub Releases temporary staging use karna chahte ho (zero extra cost, no S3/R2 needed), to repo **Public** rakho. Bot video upload karke Meta API ko URL deta hai aur Reel publish hote hi temporary release **auto-delete** kar deta hai.
   - *(Private repo use karna hai to `IG_PUBLIC_VIDEO_URL_OVERRIDE` ya Cloudflare R2/Cloudinary free tier ka URL use kar sakte ho.)*

### Step 2: Free Script & Stock API Keys (GitHub → Settings → Secrets → Actions)
| Secret | Free Source | Zaroori? |
|---|---|---|
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) (free tier) | Highly recommended |
| `GROQ_API_KEY` | [Groq Console](https://console.groq.com/keys) (free backup) | Optional |
| `PEXELS_API_KEY` | [Pexels API](https://www.pexels.com/api/) (HD vertical stock videos!) | Highly recommended |
| `PIXABAY_API_KEY` | [Pixabay API](https://pixabay.com/api/docs/) | Optional |
| `YOUTUBE_API_KEY` | Google Cloud Console → YouTube Data API v3 | Optional (recommended for viral search in cloud) |

> Agar `GEMINI_API_KEY` ya `PEXELS_API_KEY` abhi nahi dalte, tab bhi bot **Wikimedia Commons archival photos + curated Hinglish script bank** se chal jayega!

### Step 3: YouTube Shorts Auto-Upload Setup (Free)
1. [Google Cloud Console](https://console.cloud.google.com/) mein free project banao.
2. **YouTube Data API v3** enable karo.
3. **OAuth consent screen** (External → Test Users mein apna Gmail add karo).
4. **Credentials → Create Credentials → OAuth client ID → Desktop app** → JSON download karo aur locally `client_secret.json` naam se save karo.
5. Apne PC par ek baar run karo:
   ```bash
   python scripts/setup_youtube_oauth.py
   ```
6. Output mein mile 3 values GitHub Secrets mein add karo:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`

> **Important YouTube Caveat**: Google Cloud apps jo unverified hain, unse API ke through upload ki gayi videos ko YouTube kabhi-kabhi **Private** lock kar deta hai jab tak app verification/audit pass na ho. Isliye starting mein Repository Variable `YOUTUBE_PRIVACY_STATUS=private` ya `unlisted` rakh kar check kar sakte ho, ya review karke Studio se Public kar sakte ho. Free quota ~10,000 units/day hai (1 upload = ~1,600 units → up to ~6 videos/day free).

### Step 4: Instagram Reels Auto-Upload Setup (Free)
1. Instagram account ko **Professional (Business ya Creator)** mein switch karo aur ek **Facebook Page** se link karo.
2. [Meta for Developers](https://developers.facebook.com/) par free App banao → **Instagram Graph API** permissions lo (`instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`).
3. Long-lived User/Page Access Token generate karo aur apna `IG_USER_ID` (Instagram Business Account ID) nikalo.
4. GitHub Secrets mein add karo:
   - `IG_USER_ID`
   - `IG_ACCESS_TOKEN`

*(Official Graph API free & account-safe hai. Unofficial bots/scrapers use mat karo warna account ban ho sakta hai.)*

### Step 5: Schedule & Test Run
- GitHub repo ke **Actions** tab mein jao → **Anti-Gravity Auto Shorts & Reels Bot** → **Run workflow**.
- Pehli baar `mode = build` chala kar artifact `latest-antigravity-short` download karke video quality, voice aur Hinglish subtitles check kar lo!
- Sab sahi lage to workflow har roz **1:30 PM IST (`0 8 * * *` UTC)** par automatically run hokar post karega. Time badalne ke liye `.github/workflows/auto_post.yml` mein `cron` edit karo.

---

## Customization (GitHub → Settings → Secrets & variables → Actions → Variables)
- `VIDEO_LANGUAGE`: `hinglish` (default) | `hindi` | `english`
- `SUBTITLE_STYLE`: `hinglish` (Roman script captions) | `hindi` (Devanagari captions)
- `TTS_VOICE`: `hi-IN-MadhurNeural` (Male) | `hi-IN-SwaraNeural` (Female) | `en-IN-PrabhatNeural`
- `TTS_RATE`: `+8%`
- `YOUTUBE_PRIVACY_STATUS`: `public` | `unlisted` | `private`
- `SEARCH_QUERIES`: Comma-separated viral search keywords
