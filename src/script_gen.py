from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import requests

from .config import Settings
from .scanner import ViralTopic


@dataclass
class Scene:
    narration_tts: str
    subtitle_text: str
    visual_query: str
    wiki_query: str = ""
    duration_hint_sec: float = 8.0


@dataclass
class VideoScript:
    title: str
    badge_text: str
    scenes: list[Scene] = field(default_factory=list)
    youtube_title: str = ""
    youtube_description: str = ""
    youtube_tags: list[str] = field(default_factory=list)
    instagram_caption: str = ""
    source_provider: str = "fallback"

    @property
    def full_narration_tts(self) -> str:
        return " ".join(s.narration_tts.strip() for s in self.scenes if s.narration_tts.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "badge_text": self.badge_text,
            "source_provider": self.source_provider,
            "youtube_title": self.youtube_title,
            "youtube_description": self.youtube_description,
            "youtube_tags": self.youtube_tags,
            "instagram_caption": self.instagram_caption,
            "scenes": [
                {
                    "narration_tts": s.narration_tts,
                    "subtitle_text": s.subtitle_text,
                    "visual_query": s.visual_query,
                    "wiki_query": s.wiki_query,
                    "duration_hint_sec": s.duration_hint_sec,
                }
                for s in self.scenes
            ],
        }


def _extract_json_block(text: str) -> dict[str, Any]:
    raw = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    if fence:
        raw = fence.group(1)
    else:
        brace_start = raw.find("{")
        brace_end = raw.rfind("}")
        if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
            raw = raw[brace_start : brace_end + 1]
    return json.loads(raw)


def _build_prompt(topic: ViralTopic, settings: Settings) -> str:
    language_guide = {
        "hinglish": (
            "Write `narration_tts` in warm, expressive, HUMAN-sounding conversational Hindi using Devanagari script mixed with common English words "
            "(like NASA, anti-gravity, patent, lab, experiment, scientist, twist). Use short punchy sentences, rhetorical pauses ('...', '—', commas, '?') "
            "and natural Indian storyteller phrasing (like 'सोचो ज़रा...', 'पर असल ट्विस्ट तो यहाँ है!', 'सच कहूँ तो...') so the voiceover sounds like a real human creator, NOT a newsreader. "
            "Write `subtitle_text` in crisp, viral Roman Hinglish (Latin alphabet only, e.g. 'Socho zara... 1979 mein ek basement lab mein bhari metal udne laga!')."
        ),
        "hindi": (
            "Write BOTH `narration_tts` and `subtitle_text` in crisp, natural Devanagari Hindi suitable for YouTube Shorts."
        ),
        "english": (
            "Write BOTH `narration_tts` and `subtitle_text` in punchy, mysterious conversational English."
        ),
    }.get(settings.video_language, "Use Hinglish style.")

    source_context = (
        f"Title: {topic.title}\n"
        f"Year/Era: {topic.year or 'Historical'}\n"
        f"Summary: {topic.summary}\n"
    )
    if topic.hook_hint:
        source_context += f"Hook inspiration: {topic.hook_hint}\n"
    if topic.transcript_excerpt:
        source_context += f"Viral video transcript excerpt (use ONLY for topic research, NEVER copy verbatim):\n{topic.transcript_excerpt[:1800]}\n"

    return f"""You are an expert viral YouTube Shorts & Instagram Reels storyteller for an Indian mystery/science channel focused on past anti-gravity theories, historical lab incidents, and real scientific skepticism.

Research context:
{source_context}

Rules:
1. Create a 100% ORIGINAL, fast-paced, factually responsible script (distinguish between claims/legends vs proven physics — do NOT present debunked myths as proven science!).
2. Total length should be ~{settings.target_duration_sec} seconds (around 100-130 spoken words across exactly 5 scenes).
3. Scene 1 MUST be a scroll-stopping hook in the first 3 seconds. Scene 5 MUST end with a cliffhanger question or follow/comment CTA.
4. {language_guide}
5. For each scene provide a specific English `visual_query` (3-5 words for stock photo/video search) and `wiki_query` (1-3 words for Wikipedia/Wikimedia archival photo search).
6. Return STRICT valid JSON only, matching this schema exactly:
{{
  "title": "Short punchy topic title",
  "badge_text": "MAX 22 CHARS UPPERCASE",
  "youtube_title": "Catchy title with #shorts (max 85 chars)",
  "youtube_description": "2-3 engaging lines in Hinglish + hashtags #shorts #antigravity #science #mystery #facts",
  "youtube_tags": ["antigravity", "science facts", "hindi shorts", "mystery", "physics"],
  "instagram_caption": "Engaging Reels caption in Hinglish + question CTA + hashtags",
  "scenes": [
    {{
      "narration_tts": "...",
      "subtitle_text": "...",
      "visual_query": "tesla coil lightning dark",
      "wiki_query": "Tesla coil",
      "duration_hint_sec": 8
    }}
  ]
}}"""


def _generate_with_gemini(prompt: str, settings: Settings) -> tuple[dict[str, Any], str]:
    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    candidates: list[str] = []
    for name in (settings.gemini_model, "gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.0-flash"):
        if name and name not in candidates:
            candidates.append(name)

    last_exc: Exception | None = None
    for model_name in candidates:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            return _extract_json_block(response.text or ""), model_name
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            if "404" in msg or "NOT_FOUND" in msg or "no longer available" in msg.lower():
                print(f"[script_gen] Gemini model '{model_name}' unavailable, trying fallback...")
                continue
            raise
    raise last_exc or RuntimeError("All Gemini models failed")


def _generate_with_groq(prompt: str, settings: Settings) -> dict[str, Any]:
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.groq_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.groq_model,
            "messages": [
                {"role": "system", "content": "Respond with strict valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
        },
        timeout=45,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _extract_json_block(content)


def _dict_to_script(data: dict[str, Any], provider: str) -> VideoScript:
    scenes: list[Scene] = []
    for raw_scene in data.get("scenes", [])[:7]:
        narration = str(raw_scene.get("narration_tts", "")).strip()
        subtitle = str(raw_scene.get("subtitle_text", narration)).strip()
        if not narration:
            continue
        scenes.append(
            Scene(
                narration_tts=narration,
                subtitle_text=subtitle,
                visual_query=str(raw_scene.get("visual_query", "space gravity cosmos")).strip(),
                wiki_query=str(raw_scene.get("wiki_query", "")).strip(),
                duration_hint_sec=float(raw_scene.get("duration_hint_sec", 9.0) or 9.0),
            )
        )
    if not scenes:
        raise ValueError("LLM returned empty scenes list")

    tags = [str(t).strip() for t in data.get("youtube_tags", []) if str(t).strip()][:12]
    return VideoScript(
        title=str(data.get("title", "Anti-Gravity Mystery")).strip(),
        badge_text=str(data.get("badge_text", "PAST THEORY")).strip().upper()[:26],
        scenes=scenes,
        youtube_title=str(data.get("youtube_title", "Anti-Gravity Mystery #shorts")).strip()[:95],
        youtube_description=str(data.get("youtube_description", "")).strip(),
        youtube_tags=tags,
        instagram_caption=str(data.get("instagram_caption", "")).strip(),
        source_provider=provider,
    )


def _fallback_script(topic: ViralTopic, settings: Settings) -> VideoScript:
    """Zero-API-key curated Hinglish script generator grounded in topic data."""
    vkw = topic.visual_keywords or [
        "tesla coil electricity dark",
        "vintage physics laboratory",
        "deep space gravity earth",
        "nasa aerospace technology",
        "glowing plasma energy",
    ]
    wkw = topic.wiki_queries or ["Tesla coil", "Gravity", "Superconductivity"]
    year_label = f"{topic.year} INCIDENT" if topic.year else "ANTI-GRAVITY FILE"

    # Rich topic-specific scripts for popular seed incidents when running completely keyless
    slug_scripts: dict[str, list[tuple[str, str]]] = {
        "hutchison-effect-1979": [
            (
                "1979 में कनाडा के एक बेसमेंट लैब में कुछ ऐसा हुआ, जिसने एंटी-ग्रैविटी की बहस हमेशा के लिए बदल दी।",
                "1979 mein Canada ke ek basement lab mein kuch aisa hua, jisne anti-gravity ki behas badal di!",
            ),
            (
                "जॉन हचिसन ने टेस्ला कॉइल्स और हाई-वोल्टेज मशीनें एक साथ चलाईं, और दावा किया कि भारी धातु के टुकड़े हवा में उड़ने लगे।",
                "John Hutchison ne Tesla coils aur high-voltage machines chalayi — aur daava kiya ki bhari metal hawa mein udne laga!",
            ),
            (
                "सिर्फ इतना ही नहीं — कहा गया कि कुछ मेटल बिना गर्म हुए मुड़ गए और कांच के सामान रहस्यमयी तरीके से टूट गए।",
                "Sirf itna hi nahi — kaha gaya ki kuch metal bina garm hue mud gaye aur glass mysterious tareeke se toot gaya!",
            ),
            (
                "लेकिन जब दूसरे साइंटिस्ट्स ने यह एक्सपेरिमेंट दोहराने की कोशिश की, तो वह दोबारा कभी रिपीट नहीं हो पाया। आज इसे अनवेरिफाइड फ्रिंज थ्योरी माना जाता है।",
                "Lekin dusre scientists isey kabhi repeat nahi kar paye. Aaj ise ek unverified fringe theory maana jata hai.",
            ),
            (
                "क्या यह सच में कोई छुप हुई फिजिक्स थी, या सिर्फ एक चालाक लैब इल्यूजन? कमेंट में बताओ और ऐसे ही मिस्ट्री शॉर्ट्स के लिए फॉलो करो!",
                "Kya ye sach mein chhupi hui physics thi, ya sirf ek illusion? Comment mein batao aur follow karo!",
            ),
        ],
        "podkletnov-spinning-superconductor-1992": [
            (
                "1992 में फिनलैंड के एक साइंटिस्ट ने ऐसा दावा किया, जिसे सुनकर नासा तक चौक गया।",
                "1992 mein Finland ke ek scientist ne aisa daava kiya, jise sunkar NASA tak chaunk gaya!",
            ),
            (
                "फिजिसिस्ट यूजीन पॉडक्लेतनोव ने कहा कि एक तेज़ घूमते सुपरकंडक्टर डिस्क के ऊपर रखे सामान का वज़न 2 प्रतिशत कम हो गया।",
                "Eugene Podkletnov ne kaha ki spinning superconductor disc ke upar rakhe object ka weight 2% kam ho gaya!",
            ),
            (
                "यानी दुनिया की सबसे ताकतवर ताकत, ग्रैविटी, को शायद शील्ड किया जा सकता था — अगर यह सच होता।",
                "Yaani duniya ki sabse strong force, GRAVITY, ko shayad shield kiya ja sakta tha — agar ye sach hota!",
            ),
            (
                "नासा और बड़ी एयरोस्पेस लैब्स ने इस टेस्ट को दोहराया, लेकिन किसी को भी पक्का सबूत नहीं मिल पाया।",
                "NASA aur badi aerospace labs ne ye test repeat kiya, lekin kisi ko bhi solid proof nahi mila.",
            ),
            (
                "क्या सुपरकंडक्टर्स फ्यूचर में ग्रैविटी को हरा पाएंगे? अपनी राय कमेंट करो और सब्सक्राइब करना मत भूलना!",
                "Kya superconductors future mein gravity ko hara payenge? Apni ray comment karo aur subscribe karo!",
            ),
        ],
    }

    pairs = slug_scripts.get(topic.slug)
    if not pairs:
        hook_hindi = (
            f"क्या आपने {topic.year or 'अतीत'} के इस रहस्यमयी एंटी-ग्रैविटी किस्से के बारे में सुना है?"
            if settings.video_language != "english"
            else f"Have you ever heard about this bizarre anti-gravity claim from {topic.year or 'history'}?"
        )
        hook_sub = topic.hook_hint or f"Kya aapne {topic.year or 'past'} ke is mystery anti-gravity case ke bare mein suna hai?"
        pairs = [
            (hook_hindi, hook_sub),
            (
                f"यह कहानी जुड़ी है '{topic.title}' से, जिसने वैज्ञानिकों और थ्योरी लवर्स दोनों को हैरान कर दिया था।",
                f"Ye kahani judi hai '{topic.title[:52]}' se, jisne scientists ko bhi sochne par majboor kar diya.",
            ),
            (
                "उस दौर में कई एक्सपेरिमेंट्स और पेटेंट्स में दावा किया गया कि ग्रैविटी को बिजली या मैग्नेट से कंट्रोल किया जा सकता है।",
                "Us daur mein kai experiments aur patents mein daava hua ki gravity ko electricity ya magnet se control kiya ja sakta hai.",
            ),
            (
                "लेकिन मॉडर्न फिजिक्स और लैब टेस्ट्स के मुताबिक, अब तक असली एंटी-ग्रैविटी का कोई पक्का सबूत नहीं मिला है।",
                "Lekin modern physics ke mutabik, ab tak asli anti-gravity ka koi pakka saboot nahi mila hai.",
            ),
            (
                "आपको क्या लगता है — क्या कोई पुरानी थ्योरी फिर सच साबित हो सकती है? कमेंट करो और ऐसी ही कहानियों के लिए फॉलो करो!",
                "Aapko kya lagta hai — kya koi purani theory sach ho sakti hai? Comment karo aur follow karo!",
            ),
        ]

    scenes = [
        Scene(
            narration_tts=tts_txt,
            subtitle_text=sub_txt,
            visual_query=vkw[i % len(vkw)],
            wiki_query=wkw[i % len(wkw)],
            duration_hint_sec=9.0,
        )
        for i, (tts_txt, sub_txt) in enumerate(pairs)
    ]
    short_title = topic.title[:65]
    return VideoScript(
        title=short_title,
        badge_text=year_label.upper()[:24],
        scenes=scenes,
        youtube_title=f"{short_title} #shorts #science",
        youtube_description=(
            f"{topic.summary}\n\n"
            "Ye video historical claims aur modern science ke perspective se banaya gaya hai.\n\n"
            "#shorts #antigravity #science #mystery #physics #hindifacts"
        ),
        youtube_tags=["antigravity", "anti gravity theory", "science shorts", "hindi facts", "physics mystery", "history"],
        instagram_caption=(
            f"{scenes[0].subtitle_text}\n\n"
            "Purani anti-gravity theories vs asli science — aapka kya view hai? Comment mein batao! 👇\n\n"
            "#antigravity #sciencefacts #mysteryreels #hindireels #physics #didyouknow"
        ),
        source_provider="fallback_curated",
    )


def generate_script(topic: ViralTopic, settings: Settings) -> VideoScript:
    prompt = _build_prompt(topic, settings)

    if settings.gemini_api_key:
        try:
            data, used_model = _generate_with_gemini(prompt, settings)
            script = _dict_to_script(data, f"gemini:{used_model}")
            print(f"[script_gen] Generated original script via {script.source_provider}.")
            return script
        except Exception as exc:
            print(f"[script_gen] Gemini failed, trying next provider: {exc}")

    if settings.groq_api_key:
        try:
            data = _generate_with_groq(prompt, settings)
            script = _dict_to_script(data, f"groq:{settings.groq_model}")
            print(f"[script_gen] Generated original script via {script.source_provider}.")
            return script
        except Exception as exc:
            print(f"[script_gen] Groq failed, falling back to curated template: {exc}")

    print("[script_gen] No LLM API key active — using curated offline Hinglish script generator.")
    return _fallback_script(topic, settings)
