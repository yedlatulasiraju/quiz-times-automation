import os
import io
import json
import time
import math
import random
import asyncio
import textwrap
import subprocess
import base64
import requests
import pandas as pd
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ==========================================
# CONFIGURATION & ENVIRONMENT VARIABLES
# ==========================================
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
HF_TOKEN = os.getenv("HF_TOKEN", "").strip()

IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN", "").strip()
IG_USER_ID = os.getenv("IG_USER_ID", "").strip()
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "").strip()

INSTAGRAM_USERNAME = "@quiz.time__"
EXCEL_FILE = "questions.xlsx"
STATE_FILE = "state.json"

FONT_PATHS = [
    "/usr/share/fonts/truetype/noto/NotoSansTelugu-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf",
    "/usr/share/fonts/truetype/lohit-telugu/Lohit-Telugu.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
]

ART_STYLES = [
    "3D Pixar Animation Style, vibrant colors, cinematic lighting",
    "Studio Ghibli anime aesthetic, lush painterly background, soft glow",
    "Cyberpunk neon digital art, futuristic glowing accents, dynamic atmosphere",
    "Royal Indian heritage miniature painting fusion, intricate cultural motifs",
    "Ultra-detailed Unreal Engine 5 fantasy landscape, dramatic depth",
    "Clean modern flat vector illustration, bold geometric shapes",
    "Watercolor and ink storybook art, soft artistic textures",
    "Sci-fi holographic cosmic nebula, glowing particles, deep space",
    "Origami paper-cut layered 3D craft art, soft studio shadows",
    "Cinematic golden hour oil painting, rich warm brushstrokes"
]

LAYOUTS = [
    "classic_center_card",
    "split_character_right",
    "neon_cyber_arena",
    "floating_glass_panels",
    "royal_gold_frame",
    "top_banner_bottom_grid",
    "minimal_dark_spotlight",
    "gradient_pill_stack",
    "cosmic_quiz_board",
    "editorial_magazine_card",
    "arcade_retro_screen",
    "emerald_heritage_card"
]

MUSIC_STYLES = [
    {"name": "Upbeat Game Show", "tempo": 128, "program": 80, "scale": [60, 62, 64, 67, 69, 72]},
    {"name": "Indian Classical Fusion", "tempo": 105, "program": 104, "scale": [60, 61, 64, 65, 67, 68, 71, 72]},
    {"name": "Suspenseful Quiz", "tempo": 115, "program": 48, "scale": [57, 58, 60, 62, 64, 65, 69]},
    {"name": "Chill Lo-Fi Study", "tempo": 85, "program": 4, "scale": [60, 63, 65, 67, 70, 72]},
    {"name": "Energetic Synthwave", "tempo": 122, "program": 81, "scale": [57, 60, 62, 64, 67, 69]},
    {"name": "Marimba Puzzle", "tempo": 118, "program": 12, "scale": [60, 64, 67, 69, 72, 76]}
]

# Verified Facebook Graph API Location Page IDs (with automatic skip fallback if rejected)
AP_TS_LOCATIONS = [
    {"name": "Hyderabad, Telangana", "id": "106012066106635"},
    {"name": "Visakhapatnam, Andhra Pradesh", "id": "112058512142758"},
    {"name": "Vijayawada, Andhra Pradesh", "id": "108152395875625"},
    {"name": "Tirupati, Andhra Pradesh", "id": "103133106391882"},
    {"name": "Warangal, Telangana", "id": "108624869164207"},
    {"name": "Guntur, Andhra Pradesh", "id": "107668792593731"}
]

# ==========================================
# HELPER FUNCTIONS
# ==========================================
def get_font(size):
    for path in FONT_PATHS:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"last_index": -1}


def save_state(index):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"last_index": index}, f, indent=2)


# ==========================================
# STEP 1: 3-TIER AI METADATA & PROMPT GENERATION
# ==========================================
def generate_ai_metadata(question, options, art_style):
    prompt = f"""You are an expert Telugu Instagram content creator for {INSTAGRAM_USERNAME}.
Given this Telugu MCQ:
Question: {question}
Options: A) {options[0]}, B) {options[1]}, C) {options[2]}, D) {options[3]}

Return ONLY a valid JSON object (no markdown fences) with these exact keys:
1. "caption": Engaging Telugu Instagram caption encouraging followers to comment the right option and follow {INSTAGRAM_USERNAME}.
2. "hashtags": Array of 6 relevant hashtags (mix of Telugu & English like #TeluguQuiz #GeneralKnowledge).
3. "category": Short English topic category (e.g., "Andhra Pradesh History", "Science", "Geography", "Indian Polity").
4. "image_prompt": Detailed English visual background prompt tailored specifically to the question topic (e.g., cultural monuments, historical symbols, scientific visuals) in the style of "{art_style}". Ensure the center area is clean/high-contrast for readability, NO text or letters in the background.
"""

    # Tier 1: Google Gemini
    if GEMINI_API_KEY:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"}
            }
            resp = requests.post(url, json=payload, timeout=30)
            if resp.status_code == 200:
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(text)
                return data, "Gemini 2.5 Flash"
        except Exception as e:
            print(f"[Tier 1 Gemini Metadata Failed]: {e}")

    # Tier 2: Groq AI
    if GROQ_API_KEY:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
            payload = {
                "model": "llama-3.3-70b-versatile",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"}
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"]
                data = json.loads(text)
                return data, "Groq Llama-3.3-70B"
        except Exception as e:
            print(f"[Tier 2 Groq Metadata Failed]: {e}")

    # Tier 3: OpenRouter
    if OPENROUTER_API_KEY:
        try:
            url = "https://openrouter.ai/api/v1/chat/completions"
            headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"}
            payload = {
                "model": "meta-llama/llama-3.1-8b-instruct:free",
                "messages": [{"role": "user", "content": prompt}]
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"]
                text = text.replace("```json", "").replace("```", "").strip()
                data = json.loads(text)
                return data, "OpenRouter"
        except Exception as e:
            print(f"[Tier 3 OpenRouter Metadata Failed]: {e}")

    # Fallback Metadata
    fallback = {
        "caption": f"{question}\n\nమీ సమాధానాన్ని కింద కామెంట్ చేయండి! 👇 ప్రతిరోజూ ఇలాంటి మరిన్ని క్విజ్ ప్రశ్నల కోసం {INSTAGRAM_USERNAME} పేజీని ఫాలో అవ్వండి! ✨",
        "hashtags": ["#TeluguQuiz", "#GeneralKnowledge", "#TeluguFacts", "#CompetitiveExams", "#APPSC", "#TSPSC"],
        "category": "General Knowledge",
        "image_prompt": f"Rich cultural and educational thematic background, {art_style}, clean high-contrast center, no text"
    }
    return fallback, "Default Fallback"


# ==========================================
# STEP 2A: DYNAMIC TOPIC-BASED GEMINI FULL TEMPLATE GENERATOR (FIRST PREFERENCE)
# ==========================================
def verify_telugu_template_with_gemini(image_path, question, options):
    """Uses Gemini Vision to verify that the generated full template contains accurate Telugu text without gibberish."""
    if not GEMINI_API_KEY or not os.path.exists(image_path):
        return False
    try:
        with open(image_path, "rb") as f:
            b64_img = base64.b64encode(f.read()).decode("utf-8")

        check_prompt = f"""Inspect this quiz poster image carefully.
Expected Telugu Question: {question}
Expected Options:
A: {options[0]}
B: {options[1]}
C: {options[2]}
D: {options[3]}

Check if:
1. All Telugu text (question and 4 options) is clearly readable and matches the expected text without severe spelling corruption, missing letters, or garbled symbols.
2. All 4 options (A, B, C, D) are present and properly aligned.

Reply with ONLY "YES" if it passes quality inspection, or "NO" if there are spelling mistakes, garbled Telugu glyphs, or missing options."""

        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        payload = {
            "contents": [{
                "parts": [
                    {"text": check_prompt},
                    {"inlineData": {"mimeType": "image/png", "data": b64_img}}
                ]
            }]
        }
        resp = requests.post(url, json=payload, timeout=30)
        if resp.status_code == 200:
            answer = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip().upper()
            print(f"[Gemini Vision OCR Check Result]: {answer}")
            return "YES" in answer
    except Exception as e:
        print(f"[Gemini Vision Check Error]: {e}")
    return False


def try_generate_gemini_full_template(question, options, category, art_style, output_path="quiz_card.png"):
    """Generates a dynamic, topic-matched 1080x1920 quiz template without fixed color constraints."""
    if not GEMINI_API_KEY:
        return False, None

    full_prompt = f"""Create a visually captivating vertical 9:16 (1080x1920) Instagram Quiz Reel poster tailored dynamically to the question's topic: "{category}".

Creative Direction & Dynamic Color Palette:
- Do NOT stick to any single fixed color scheme. Automatically choose fresh, vibrant, topic-appropriate colors, textures, decorative frames, and artistic styling inspired by "{category}" and "{art_style}".
- Surround the borders and outer edges with rich thematic illustrations, symbols, or scenery directly related to the question's subject while keeping the central card area clean and high-contrast so all text pops out with maximum readability.

Required Poster Layout & Exact Text:
1. Top Header: A prominent, stylish badge at the top reading "QUIZ TIME".
2. Question Card: A central, high-contrast framed card displaying the exact Telugu question in crisp, bold, easily readable Telugu script:
"{question}"
3. Four Option Boxes: Directly below the question card, 4 neatly aligned, distinct option boxes with clear A, B, C, D badges displaying the exact Telugu options:
A) {options[0]}
B) {options[1]}
C) {options[2]}
D) {options[3]}
4. Footer Call-to-Action & Page Branding: Below the 4 options at the bottom, display a clear call-to-action line reading "సరైన సమాధానాన్ని కామెంట్ చేయండి! 👇" and right below or beside it, display the Instagram handle "{INSTAGRAM_USERNAME}" clearly.

Typography Rule: Render every Telugu character, vowel sign (గుణింతాలు), and conjunct consonant (ఒత్తులు) accurately, sharply, and legibly with strong contrast against its box background."""

    gemini_image_endpoints = [
        ("Gemini 2.5 Flash Image", f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-image:generateContent?key={GEMINI_API_KEY}", "gemini"),
        ("Imagen 3.0", f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-001:predict?key={GEMINI_API_KEY}", "imagen")
    ]

    for model_label, url, api_type in gemini_image_endpoints:
        try:
            print(f"[Trying Full Template Generation]: {model_label}...")
            img_bytes = None
            if api_type == "gemini":
                payload = {
                    "contents": [{"parts": [{"text": full_prompt}]}],
                    "generationConfig": {
                        "responseModalities": ["IMAGE"],
                        "imageConfig": {"aspectRatio": "9:16"}
                    }
                }
                resp = requests.post(url, json=payload, timeout=60)
                if resp.status_code == 200:
                    parts = resp.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    for part in parts:
                        if "inlineData" in part:
                            img_bytes = base64.b64decode(part["inlineData"]["data"])
                            break
                else:
                    print(f"[{model_label} HTTP {resp.status_code}]: {resp.text[:200]}")
            else:
                payload = {
                    "instances": [{"prompt": full_prompt}],
                    "parameters": {"sampleCount": 1, "aspectRatio": "9:16"}
                }
                resp = requests.post(url, json=payload, timeout=60)
                if resp.status_code == 200:
                    preds = resp.json().get("predictions", [])
                    if preds and "bytesBase64Encoded" in preds[0]:
                        img_bytes = base64.b64decode(preds[0]["bytesBase64Encoded"])
                else:
                    print(f"[{model_label} HTTP {resp.status_code}]: {resp.text[:200]}")

            if img_bytes:
                temp_path = "temp_gemini_template.png"
                img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                img = img.resize((1080, 1920), Image.Resampling.LANCZOS)
                img.save(temp_path)

                if verify_telugu_template_with_gemini(temp_path, question, options):
                    img.save(output_path)
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
                    return True, f"Gemini Dynamic Template ({model_label})"
                else:
                    print(f"[{model_label} Rejected]: Telugu OCR verification failed, falling back to main-v2 pipeline.")
                    if os.path.exists(temp_path):
                        os.remove(temp_path)
        except Exception as e:
            print(f"[{model_label} Exception]: {e}")

    return False, None


# ==========================================
# STEP 2B: EXISTING MAIN-V2 BACKGROUND + PYTHON PIL PIPELINE (AUTOMATIC BACKUP)
# ==========================================
def download_background_image(image_prompt, output_path="bg.png"):
    # 1. Pollinations.ai
    try:
        encoded = requests.utils.quote(image_prompt)
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true&seed={random.randint(1, 99999)}"
        resp = requests.get(url, timeout=45)
        if resp.status_code == 200 and len(resp.content) > 5000:
            img = Image.open(io.BytesIO(resp.content)).convert("RGB").resize((1080, 1920))
            img.save(output_path)
            return "Pollinations.ai + Python PIL"
    except Exception as e:
        print(f"[Pollinations Failed]: {e}")

    # 2. Cloudflare Flux
    if CF_ACCOUNT_ID and CF_API_TOKEN:
        try:
            url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
            headers = {"Authorization": f"Bearer {CF_API_TOKEN}"}
            resp = requests.post(url, headers=headers, json={"prompt": image_prompt}, timeout=45)
            if resp.status_code == 200:
                data = resp.json()
                b64_img = data.get("result", {}).get("image")
                if b64_img:
                    img = Image.open(io.BytesIO(base64.b64decode(b64_img))).convert("RGB").resize((1080, 1920))
                    img.save(output_path)
                    return "Cloudflare Flux + Python PIL"
        except Exception as e:
            print(f"[Cloudflare Flux Failed]: {e}")

    # 3. HuggingFace Flux
    if HF_TOKEN:
        try:
            url = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"
            headers = {"Authorization": f"Bearer {HF_TOKEN}"}
            resp = requests.post(url, headers=headers, json={"inputs": image_prompt}, timeout=45)
            if resp.status_code == 200 and len(resp.content) > 5000:
                img = Image.open(io.BytesIO(resp.content)).convert("RGB").resize((1080, 1920))
                img.save(output_path)
                return "HuggingFace Flux + Python PIL"
        except Exception as e:
            print(f"[HuggingFace Flux Failed]: {e}")

    # 4. Multi-Color Gradient Fallback
    palettes = [
        ((15, 23, 42), (45, 43, 102)),     # Midnight Indigo
        ((28, 16, 48), (88, 28, 135)),     # Royal Purple
        ((10, 36, 33), (17, 94, 89)),      # Deep Emerald
        ((46, 16, 24), (127, 29, 29)),     # Crimson Maroon
        ((17, 24, 39), (30, 64, 175))      # Cobalt Blue
    ]
    c1, c2 = random.choice(palettes)
    img = Image.new("RGB", (1080, 1920), c1)
    draw = ImageDraw.Draw(img)
    for y in range(1920):
        ratio = y / 1920
        r = int(c1[0] + (c2[0] - c1[0]) * ratio)
        g = int(c1[1] + (c2[1] - c1[1]) * ratio)
        b = int(c1[2] + (c2[2] - c1[2]) * ratio)
        draw.line([(0, y), (1080, y)], fill=(r, g, b))
    img.save(output_path)
    return "Gradient Fallback + Python PIL"


def create_quiz_image(bg_path, question, options, layout_name, output_path="quiz_card.png"):
    """Existing main-v2 PIL quiz card generator (preserving textwrap.shorten logic and adding CTA + username)."""
    base = Image.open(bg_path).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Translucent center panel for crisp text readability
    draw.rectangle([(40, 160), (1040, 1780)], fill=(15, 23, 42, 200), outline=(250, 204, 21, 255), width=6)

    title_font = get_font(44)
    q_font = get_font(48)
    opt_font = get_font(40)
    footer_font = get_font(34)
    handle_font = get_font(32)

    # Top Badge
    draw.rounded_rectangle([(320, 120), (760, 200)], radius=30, fill=(217, 119, 6, 255), outline=(254, 240, 138, 255), width=4)
    draw.text((540, 160), "QUIZ TIME", fill=(255, 255, 255, 255), font=title_font, anchor="mm")

    # Question Box
    draw.rounded_rectangle([(80, 245), (1000, 645)], radius=30, fill=(30, 41, 59, 235), outline=(250, 204, 21, 255), width=4)
    wrapped_q = textwrap.fill(str(question), width=26)
    draw.multiline_text((540, 445), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=14)

    # Options (Preserving textwrap.shorten exactly as in main-v2)
    labels = ["A", "B", "C", "D"]
    start_y = 705
    box_height = 165
    gap = 32

    for i in range(4):
        y1 = start_y + i * (box_height + gap)
        y2 = y1 + box_height
        draw.rounded_rectangle([(90, y1), (990, y2)], radius=28, fill=(15, 23, 42, 240), outline=(250, 204, 21, 220), width=3)
        draw.ellipse([(115, y1 + 32), (215, y2 - 32)], fill=(217, 119, 6, 255), outline=(254, 240, 138, 255), width=3)
        draw.text((165, (y1 + y2) // 2), labels[i], fill=(255, 255, 255, 255), font=opt_font, anchor="mm")

        opt_text = textwrap.shorten(str(options[i]), width=20, placeholder="...")
        draw.text((250, (y1 + y2) // 2), opt_text, fill=(248, 250, 252, 255), font=opt_font, anchor="lm")

    # Footer CTA & Instagram Username
    draw.rounded_rectangle([(130, 1525), (950, 1605)], radius=25, fill=(217, 119, 6, 235))
    draw.text((540, 1565), "సరైన సమాధానాన్ని కామెంట్ చేయండి! 👇", fill=(255, 255, 255, 255), font=footer_font, anchor="mm")
    draw.text((540, 1685), INSTAGRAM_USERNAME, fill=(254, 240, 138, 255), font=handle_font, anchor="mm")

    final_img = Image.alpha_composite(base, overlay).convert("RGB")
    final_img.save(output_path)


# ==========================================
# STEP 3: TELUGU VOICEOVER & UNIQUE BACKGROUND MUSIC
# ==========================================
async def generate_voiceover_async(question, options, output_path="voice.mp3"):
    script = (
        f"{question} ... "
        f"ఆప్షన్ ఏ: {options[0]} ... "
        f"ఆప్షన్ బి: {options[1]} ... "
        f"ఆప్షన్ సి: {options[2]} ... "
        f"ఆప్షన్ డి: {options[3]} ... "
        f"సరైన సమాధానాన్ని కామెంట్ చేయండి! మరిన్ని ప్రశ్నల కోసం మన పేజీని ఫాలో చేయండి."
    )
    communicate = edge_tts.Communicate(script, "te-IN-ShrutiNeural", rate="+5%")
    await communicate.save(output_path)


def generate_unique_music(style, duration_sec=15, output_wav="bg_music.wav"):
    midi_path = "temp_tune.mid"
    bpm = style["tempo"]
    program = style["program"]
    scale = style["scale"]

    ticks_per_beat = 480
    tempo_us = int(60_000_000 / bpm)
    events = bytearray()
    events += b"\x00\xFF\x51\x03" + tempo_us.to_bytes(3, "big")
    events += b"\x00\xC0" + bytes([program])

    total_beats = int((duration_sec + 2) * (bpm / 60))
    for _ in range(total_beats):
        note = random.choice(scale)
        vel = random.randint(65, 95)
        events += b"\x00\x90" + bytes([note, vel])
        events += b"\x83\x60\x80" + bytes([note, 0])

    events += b"\x00\xFF\x2F\x00"
    header = b"MThd" + (6).to_bytes(4, "big") + (0).to_bytes(2, "big") + (1).to_bytes(2, "big") + ticks_per_beat.to_bytes(2, "big")
    track = b"MTrk" + len(events).to_bytes(4, "big") + bytes(events)

    with open(midi_path, "wb") as f:
        f.write(header + track)

    soundfont = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
    if not os.path.exists(soundfont):
        soundfont = "/usr/share/sounds/sf2/TimGM6mb.sf2"

    subprocess.run(["fluidsynth", "-ni", soundfont, midi_path, "-F", output_wav, "-r", "44100"], check=True)


# ==========================================
# STEP 4: RENDER FINAL VIDEO REEL (FFMPEG)
# ==========================================
def render_video(image_path, voice_path, music_path, output_video="final_reel.mp4"):
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", voice_path
    ]).decode().strip()
    duration = float(probe) + 1.5

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", image_path,
        "-i", voice_path,
        "-i", music_path,
        "-filter_complex",
        f"[0:v]scale=1080:1920,zoompan=z='min(zoom+0.0005,1.06)':d={int(duration*30)}:s=1080x1920[v];"
        f"[1:a]volume=1.3[va];[2:a]volume=0.18[ma];[va][ma]amix=inputs=2:duration=first[a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-t", str(duration), "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k",
        output_video
    ]
    subprocess.run(cmd, check=True)
    return duration


# ==========================================
# STEP 5: TEMPORARY GITHUB RELEASE & INSTAGRAM TRIAL REEL
# ==========================================
def upload_to_temp_github_release(video_path, image_path):
    tag = f"temp-reel-{int(time.time())}"
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    rel_url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"
    rel_resp = requests.post(rel_url, headers=headers, json={"tag_name": tag, "name": tag, "prerelease": True}, timeout=30)
    rel_resp.raise_for_status()
    rel_data = rel_resp.json()
    release_id = rel_data["id"]
    upload_url = rel_data["upload_url"].split("{")[0]

    urls = {}
    for key, file_path, mime in [("video", video_path, "video/mp4"), ("cover", image_path, "image/png")]:
        fname = os.path.basename(file_path)
        with open(file_path, "rb") as f:
            up_resp = requests.post(
                f"{upload_url}?name={fname}",
                headers={"Authorization": f"token {GITHUB_TOKEN}", "Content-Type": mime},
                data=f.read(),
                timeout=60
            )
            up_resp.raise_for_status()
            urls[key] = up_resp.json()["browser_download_url"]

    return release_id, tag, urls["video"], urls["cover"]


def delete_temp_github_release(release_id, tag):
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}", headers=headers, timeout=20)
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{tag}", headers=headers, timeout=20)


def post_to_instagram(video_url, cover_url, caption, location_id=None):
    base_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}"
    media_payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "cover_url": cover_url,
        "caption": caption,
        "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
        "access_token": IG_ACCESS_TOKEN
    }
    if location_id:
        media_payload["location_id"] = location_id

    create_resp = requests.post(f"{base_url}/media", data=media_payload, timeout=30)
    create_data = create_resp.json()

    # Automatic Retry WITHOUT location_id if Instagram rejects the Location Page ID (#100)
    if "id" not in create_data and location_id and "location_id" in str(create_data):
        print(f"[Location ID {location_id} Rejected by IG API]: Retrying upload without location tag...")
        media_payload.pop("location_id", None)
        create_resp = requests.post(f"{base_url}/media", data=media_payload, timeout=30)
        create_data = create_resp.json()

    if "id" not in create_data:
        raise RuntimeError(f"Instagram container creation failed: {create_data}")
    creation_id = create_data["id"]

    # Wait up to 300s (30 x 10s) for FINISHED status
    is_finished = False
    for attempt in range(30):
        time.sleep(10)
        status_resp = requests.get(
            f"https://graph.facebook.com/v21.0/{creation_id}",
            params={"fields": "status_code", "access_token": IG_ACCESS_TOKEN},
            timeout=20
        ).json()
        status = status_resp.get("status_code")
        print(f"[IG Processing Check {attempt + 1}/30]: {status}")
        if status == "FINISHED":
            is_finished = True
            break
        elif status == "ERROR":
            raise RuntimeError(f"Instagram video processing error: {status_resp}")

    if not is_finished:
        raise TimeoutError("Instagram video processing timed out after 300 seconds.")

    pub_resp = requests.post(
        f"{base_url}/media_publish",
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
        timeout=30
    ).json()
    if "id" not in pub_resp:
        raise RuntimeError(f"Instagram publish failed: {pub_resp}")
    return pub_resp["id"], ("location_id" in media_payload)


# ==========================================
# STEP 6: TELEGRAM NOTIFICATION
# ==========================================
def send_telegram_notification(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}, timeout=20)
    except Exception as e:
        print(f"[Telegram Notification Error]: {e}")


# ==========================================
# MAIN ORCHESTRATOR
# ==========================================
def main():
    try:
        df = pd.read_excel(EXCEL_FILE)
        df.columns = df.columns.str.strip()
        df = df.dropna(subset=["Question", "A", "B", "C", "D"]).reset_index(drop=True)

        state = load_state()
        next_index = state.get("last_index", -1) + 1

        if next_index >= len(df):
            send_telegram_notification("⚠️ <b>Quiz Automation Notice:</b> All questions in <code>questions.xlsx</code> have been posted!")
            return

        row = df.iloc[next_index]
        question = str(row["Question"]).strip()
        options = [str(row["A"]).strip(), str(row["B"]).strip(), str(row["C"]).strip(), str(row["D"]).strip()]

        art_style = ART_STYLES[next_index % len(ART_STYLES)]
        layout_name = LAYOUTS[next_index % len(LAYOUTS)]
        music_style = MUSIC_STYLES[next_index % len(MUSIC_STYLES)]
        location = random.choice(AP_TS_LOCATIONS)

        # 1. Generate Caption, Hashtags, Category & Topic Image Prompt
        meta, text_ai_used = generate_ai_metadata(question, options, art_style)
        full_caption = f"{meta['caption']}\n\n{' '.join(meta['hashtags'])}"

        # 2. Image Generation: First Preference -> Dynamic Gemini Template; Backup -> Existing main-v2 Pipeline
        used_gemini_full, image_provider = try_generate_gemini_full_template(
            question=question,
            options=options,
            category=meta.get("category", "General Knowledge"),
            art_style=art_style,
            output_path="quiz_card.png"
        )

        if not used_gemini_full:
            image_provider = download_background_image(meta["image_prompt"], output_path="bg.png")
            create_quiz_image("bg.png", question, options, layout_name, output_path="quiz_card.png")

        # 3. Voiceover & Music
        asyncio.run(generate_voiceover_async(question, options, output_path="voice.mp3"))
        generate_unique_music(music_style, duration_sec=16, output_wav="bg_music.wav")

        # 4. Render Video
        video_duration = render_video("quiz_card.png", "voice.mp3", "bg_music.wav", output_video="final_reel.mp4")

        # 5. Temporary GitHub Release & Instagram Publish
        release_id, tag, video_url, cover_url = upload_to_temp_github_release("final_reel.mp4", "quiz_card.png")
        try:
            media_id, location_attached = post_to_instagram(video_url, cover_url, full_caption, location["id"])
        finally:
            delete_temp_github_release(release_id, tag)

        # 6. Update State & Notify Telegram
        save_state(next_index)
        remaining = len(df) - (next_index + 1)
        loc_display = location["name"] if location_attached else "Skipped (IG API Location Restriction)"

        tg_msg = (
            f"✅ <b>Instagram Quiz Reel Posted!</b>\n\n"
            f"📌 <b>Question #{next_index + 1}:</b> {question}\n"
            f"🤖 <b>Caption AI:</b> {text_ai_used}\n"
            f"🖼️ <b>ఇమేజ్ AI:</b> {image_provider}\n"
            f"🎵 <b>Music:</b> {music_style['name']}\n"
            f"📍 <b>Location:</b> {loc_display}\n"
            f"⏱️ <b>Duration:</b> {video_duration:.1f}s\n"
            f"📊 <b>Remaining Questions:</b> {remaining}\n"
            f"🆔 <b>Media ID:</b> <code>{media_id}</code>"
        )
        send_telegram_notification(tg_msg)
        print("Workflow completed successfully!")

    except Exception as e:
        err_msg = f"❌ <b>Instagram Quiz Automation Failed!</b>\n\n<b>Error:</b> <code>{str(e)[:500]}</code>"
        send_telegram_notification(err_msg)
        raise


if __name__ == "__main__":
    main()
