import os
import json
import time
import base64
import random
import struct
import textwrap
import subprocess
import asyncio
import requests
import pandas as pd
import edge_tts
from PIL import Image, ImageDraw, ImageFont

# Environment Variables from GitHub Secrets
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID")
CF_API_TOKEN = os.getenv("CF_API_TOKEN")
HF_TOKEN = os.getenv("HF_TOKEN")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_USER_ID = os.getenv("IG_USER_ID")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY")
TEST_MODE = os.getenv("TEST_MODE", "false").strip().lower() in ("true", "1", "yes")

EXCEL_FILE = "questions.xlsx"
STATE_FILE = "state.json"


def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=15)
    except Exception as e:
        print(f"Telegram Error: {e}")



def send_telegram_video(video_path, caption=""):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
    try:
        with open(video_path, "rb") as vf:
            res = requests.post(
                url,
                data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024]},
                files={"video": vf},
                timeout=60
            )
            if res.status_code != 200:
                print(f"Telegram sendVideo HTTP {res.status_code}: {res.text[:200]}")
    except Exception as e:
        print(f"Telegram sendVideo Error: {e}")

def get_font(size, telugu=False):
    if telugu:
        telugu_fonts = [
            ("BalooTammudu2-Bold.ttf", "https://github.com/google/fonts/raw/main/ofl/balootammudu2/BalooTammudu2%5Bwght%5D.ttf", 700),
            ("Ramabhadra-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/ramabhadra/Ramabhadra-Regular.ttf", None),
            ("NTR-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/ntr/NTR-Regular.ttf", None),
            ("Mallanna-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/mallanna/Mallanna-Regular.ttf", None),
            ("Mandali-Regular.ttf", "https://github.com/google/fonts/raw/main/ofl/mandali/Mandali-Regular.ttf", None),
            ("NotoSansTelugu-Bold.ttf", "https://github.com/google/fonts/raw/main/ofl/notosanstelugu/NotoSansTelugu%5Bwdth%2Cwght%5D.ttf", 700)
        ]
        random.shuffle(telugu_fonts)

        for font_file, url, weight in telugu_fonts:
            if not os.path.exists(font_file):
                try:
                    res = requests.get(url, timeout=20)
                    if res.status_code == 200 and len(res.content) > 10000:
                        with open(font_file, "wb") as f:
                            f.write(res.content)
                except Exception as e:
                    print(f"Font download warning ({font_file}): {e}")

            if os.path.exists(font_file):
                try:
                    font = ImageFont.truetype(font_file, size)
                    if weight:
                        try:
                            font.set_variation_by_axes([weight])
                        except Exception:
                            pass
                    return font
                except Exception as e:
                    print(f"Font load warning ({font_file}): {e}")

        try:
            out = subprocess.check_output(["fc-list", ":lang=te", "file"]).decode().splitlines()
            for line in out:
                path = line.split(":")[0].strip()
                if "Bold" in path and path.endswith((".ttf", ".otf")):
                    return ImageFont.truetype(path, size)
            if out:
                return ImageFont.truetype(out[0].split(":")[0].strip(), size)
        except Exception as e:
            print(f"System Telugu font lookup warning: {e}")

    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)


def find_soundfont():
    search_dirs = ["/usr/share/sounds/sf2", "/usr/share/soundfonts"]
    for d in search_dirs:
        if os.path.exists(d):
            for root, _, files in os.walk(d):
                for file in files:
                    if file.endswith(".sf2"):
                        return os.path.join(root, file)
    return None


def generate_unique_bg_music(question_index, out_wav="bg_music.wav", duration_sec=40):
    midi_path = "temp_tune.mid"
    sf2_path = find_soundfont()
    if not sf2_path:
        return None, "None"

    rng = random.Random(f"{question_index}-{time.time()}")

    styles = [
        {
            "name": "Upbeat Game Show",
            "scale": [60, 62, 64, 67, 69, 72, 74, 76],
            "bass_root": [48, 43, 45, 41],
            "lead_inst": 12,
            "pad_inst": 4,
            "tempo_us": 440000,
            "rhythm": [240, 240, 480, 240, 240, 480]
        },
        {
            "name": "Suspense Countdown",
            "scale": [57, 60, 62, 64, 67, 69, 72, 74],
            "bass_root": [45, 41, 48, 43],
            "lead_inst": 11,
            "pad_inst": 48,
            "tempo_us": 520000,
            "rhythm": [480, 240, 240, 480, 480]
        },
        {
            "name": "Indian Classical Fusion",
            "scale": [60, 61, 64, 65, 67, 68, 71, 72],
            "bass_root": [48, 48, 43, 48],
            "lead_inst": 104,
            "pad_inst": 108,
            "tempo_us": 500000,
            "rhythm": [240, 480, 240, 240, 240, 480]
        },
        {
            "name": "Happy Acoustic Folk",
            "scale": [65, 67, 69, 72, 74, 77, 79, 81],
            "bass_root": [41, 48, 45, 46],
            "lead_inst": 24,
            "pad_inst": 0,
            "tempo_us": 460000,
            "rhythm": [240, 240, 240, 240, 480, 480]
        },
        {
            "name": "Future Synth Quiz",
            "scale": [64, 67, 69, 71, 74, 76, 79, 81],
            "bass_root": [40, 45, 47, 43],
            "lead_inst": 81,
            "pad_inst": 88,
            "tempo_us": 420000,
            "rhythm": [240, 240, 240, 480, 240, 480]
        },
        {
            "name": "Playful Music Box",
            "scale": [62, 64, 66, 69, 71, 74, 76, 78],
            "bass_root": [50, 45, 47, 43],
            "lead_inst": 10,
            "pad_inst": 46,
            "tempo_us": 540000,
            "rhythm": [360, 120, 480, 360, 120, 480]
        }
    ]

    chosen_style = styles[question_index % len(styles)]
    scale = chosen_style["scale"]
    rhythm = chosen_style["rhythm"]
    tempo_us = chosen_style["tempo_us"] + rng.randint(-30000, 30000)

    def var_len(val):
        buf = [val & 0x7F]
        while val >> 7:
            val >>= 7
            buf.append((val & 0x7F) | 0x80)
        return bytes(reversed(buf))

    t0 = bytearray()
    t0 += b"\x00\xFF\x51\x03" + tempo_us.to_bytes(3, "big")
    t0 += b"\x00\xC0" + bytes([chosen_style["lead_inst"]])

    motif = [rng.choice(scale) for _ in range(len(rhythm))]
    elapsed_ticks = 0
    target_ticks = int((duration_sec * 1_000_000 / tempo_us) * 480) + 960
    step_idx = 0

    while elapsed_ticks < target_ticks:
        if step_idx % len(rhythm) == 0 and step_idx > 0:
            motif[rng.randint(0, len(motif) - 1)] = rng.choice(scale)
        note = motif[step_idx % len(motif)]
        dur = rhythm[step_idx % len(rhythm)]
        vel = 112 if step_idx % 2 == 0 else 88
        t0 += b"\x00\x90" + bytes([note, vel])
        t0 += var_len(dur) + b"\x80" + bytes([note, 0])
        elapsed_ticks += dur
        step_idx += 1
    t0 += b"\x00\xFF\x2F\x00"

    t1 = bytearray()
    t1 += b"\x00\xC1" + bytes([chosen_style["pad_inst"]])
    bass_notes = chosen_style["bass_root"]
    b_elapsed = 0
    b_idx = 0
    while b_elapsed < target_ticks:
        b_note = bass_notes[b_idx % len(bass_notes)]
        b_dur = 960
        t1 += b"\x00\x91" + bytes([b_note, 72])
        t1 += b"\x00\x91" + bytes([b_note + 7, 62])
        t1 += var_len(b_dur) + b"\x81" + bytes([b_note, 0])
        t1 += b"\x00\x81" + bytes([b_note + 7, 0])
        b_elapsed += b_dur
        b_idx += 1
    t1 += b"\x00\xFF\x2F\x00"

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 2, 480)
    track0 = b"MTrk" + struct.pack(">I", len(t0)) + bytes(t0)
    track1 = b"MTrk" + struct.pack(">I", len(t1)) + bytes(t1)

    with open(midi_path, "wb") as f:
        f.write(header + track0 + track1)

    try:
        subprocess.run(
            ["fluidsynth", "-ni", "-g", "1.6", sf2_path, midi_path, "-F", out_wav, "-r", "44100"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        if os.path.exists(out_wav) and os.path.getsize(out_wav) > 10000:
            return out_wav, chosen_style["name"]
    except Exception as e:
        print(f"FluidSynth error: {e}")
    return None, "None"


def parse_clean_json(raw_text):
    cleaned = raw_text.replace("```json", "").replace("```", "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1:
        cleaned = cleaned[start:end + 1]
    return json.loads(cleaned)


def get_ai_metadata(question, opts, layout_theme, art_style):
    composition_hint = {
        "split_character_right": "Place cute 3D Pixar-style Indian school kids thinking with hand on chin on the LEFT side of the vertical frame, leaving the right side slightly cleaner for text cards.",
        "split_character_left": "Place a cute 3D cartoon professor or curious kids looking up with question marks on the RIGHT side of the vertical frame, leaving the left side slightly cleaner for text cards.",
        "top_hero_grid": "Place a vibrant central illustration of the question topic in the TOP 35% of the vertical frame, with soft glowing bokeh and a subtle blank frame area below.",
        "bottom_hero_top_q": "Place a vibrant detailed illustration of the question topic in the BOTTOM 35% of the vertical frame, with bright sky and a subtle blank frame area above.",
        "neon_cyber_arena": "Futuristic 3D quiz game show studio background with glowing spotlights and floating 3D question marks, deep royal blue and gold colors, with a clean dark center frame.",
        "storybook_dashed": "Bright colorful fantasy storybook landscape with floating glowing lightbulbs and colorful question marks around the borders, keeping the center clean.",
        "golden_royal_frame": "Luxurious royal palace museum backdrop with warm golden dust particles, ornate cultural pillars around the borders, and a clean dark center frame.",
        "comic_pop_art": "Vibrant retro comic pop-art sunburst background with halftone dots, dynamic action stars around the edges, and a clean center space.",
        "glass_minimalist": "Dreamy pastel aurora gradient sky with soft glowing floating glass spheres and gentle light rays.",
        "chalkboard_classroom": "Charming animated classroom blackboard background with cute chalk doodles of stars, rockets, globes, and lightbulbs around the edges.",
        "floating_islands_2x2": "Magical floating sky islands in a bright sunset sky with waterfalls and glowing crystals around the top and bottom.",
        "festival_lantern_glow": "Warm festive evening sky filled with glowing golden floating lanterns, sparkles, and rich twilight colors around the borders."
    }.get(layout_theme, "Vivid colorful vertical background illustration related to the topic.")

    prompt = f"""
    You are an expert Telugu Instagram content creator for a viral quiz page called "Quiz Times".
    Analyze this Telugu MCQ question:
    Question: {question}
    Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

    Return ONLY a valid JSON object with these exact 4 keys:
    1. "category": The subject category in English (e.g., Science, Geography, History, Sports, GK).
    2. "image_prompt": "Art Style: {art_style}. Composition: {composition_hint} Subject: Create a rich, culturally and contextually accurate vertical background illustration specifically matching the core subject of the question (for example, if it's about Andhra Pradesh, include subtle illustrations of Amaravati Stupa, traditional temple architecture, and Kalamkari motifs around the borders; if Space, include planets and nebulae; if Sports, include stadium spotlights). Keep the center clean for overlay cards. Strictly NO text, NO letters, NO numbers, NO words in the image."
    3. "caption": Write a highly engaging, catchy Instagram Reels caption in natural conversational Telugu (2-3 short lines). Start with an attention-grabbing hook/challenge (e.g., '🧠 మీ మెదడుకు ఒక చిన్న పరీక్ష!' or '🤔 90% మంది దీనికి తప్పు సమాధానం చెబుతారు!'), then ask viewers to comment A, B, C, or D below and tag a smart friend. Use expressive emojis. Do NOT reveal the correct answer!
    4. "hashtags": A string of 6 viral Telugu and English quiz hashtags tailored to the category (3 Telugu hashtags + 3 English hashtags, e.g., "#TeluguQuiz #TeluguGK #QuizTimesTelugu #DailyTrivia #BrainTeaser #GeneralKnowledge").
    """

    # Tier 1: Google Gemini API (gemini-3.5-flash-lite with fallback to gemini-2.5-flash)
    if GEMINI_API_KEY:
        gemini_models = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
        for g_model in gemini_models:
            try:
                gemini_url = f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={GEMINI_API_KEY}"
                g_res = requests.post(
                    gemini_url,
                    headers={"Content-Type": "application/json"},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"}
                    },
                    timeout=30
                )
                if g_res.status_code == 200:
                    g_text = g_res.json()["candidates"][0]["content"]["parts"][0]["text"]
                    data = parse_clean_json(g_text)
                    data["ai_provider"] = f"Google Gemini ({g_model})"
                    print(f"Metadata generated via Tier 1: Google Gemini ({g_model})")
                    return data
                else:
                    print(f"Gemini ({g_model}) HTTP {g_res.status_code}: {g_res.text[:200]}")
            except Exception as e:
                print(f"Gemini ({g_model}) failed: {e}")

    # Tier 2: Groq API
    if GROQ_API_KEY:
        try:
            res = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"}
                },
                timeout=30
            )
            if res.status_code == 200:
                data = parse_clean_json(res.json()["choices"][0]["message"]["content"])
                data["ai_provider"] = "Groq AI"
                print("Metadata generated via Tier 2: Groq AI")
                return data
            else:
                print(f"Groq HTTP {res.status_code}: {res.text[:200]}")
        except Exception as e:
            print(f"Groq failed, falling back to OpenRouter: {e}")

    # Tier 3: OpenRouter Free API
    res = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "openrouter/free",
            "messages": [{"role": "user", "content": prompt + " Respond ONLY with raw JSON."}]
        },
        timeout=45
    )
    if res.status_code != 200:
        raise Exception(f"All AI providers failed. OpenRouter ({res.status_code}): {res.text}")

    data = parse_clean_json(res.json()["choices"][0]["message"]["content"])
    data["ai_provider"] = "OpenRouter AI"
    print("Metadata generated via Tier 3: OpenRouter AI")
    return data


def generate_gradient_fallback(output_path="bg.jpg"):
    palettes = [
        ((30, 58, 138), (124, 58, 237)),
        ((15, 118, 110), (3, 105, 161)),
        ((153, 27, 27), (180, 83, 9)),
        ((67, 56, 202), (190, 24, 93)),
        ((88, 28, 135), (30, 27, 75)),
        ((180, 83, 9), (126, 34, 206)),
        ((17, 94, 89), (49, 46, 129))
    ]
    c1, c2 = random.choice(palettes)
    img = Image.new("RGB", (1080, 1920))
    draw = ImageDraw.Draw(img)
    for y in range(1920):
        ratio = y / 1920
        r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
        g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
        b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
        draw.line([(0, y), (1080, y)], fill=(r, g, b))

    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for _ in range(18):
        rx, ry, radius = random.randint(-100, 1080), random.randint(-100, 1920), random.randint(70, 280)
        odraw.ellipse([(rx - radius, ry - radius), (rx + radius, ry + radius)], fill=(255, 255, 255, 26))
    Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB").save(output_path)


def download_background_image(image_prompt, output_path="bg.jpg"):
    # Keep prompt concise so Pollinations URL never overflows
    clean_prompt = image_prompt[:380]
    encoded_prompt = requests.utils.quote(clean_prompt)
    poll_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1080&height=1920&nologo=true"
    for _ in range(2):
        try:
            bg_res = requests.get(poll_url, timeout=25)
            if bg_res.status_code == 200 and len(bg_res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(bg_res.content)
                Image.open(output_path).verify()
                print("Background image generated via Tier 1: Pollinations.ai")
                return "Pollinations.ai"
        except Exception:
            pass
        time.sleep(2)

    if CF_ACCOUNT_ID and CF_API_TOKEN:
        try:
            cf_url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
            cf_res = requests.post(
                cf_url,
                headers={"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json"},
                json={"prompt": image_prompt, "num_steps": 4},
                timeout=45
            )
            if cf_res.status_code == 200:
                img_b64 = cf_res.json().get("result", {}).get("image")
                if img_b64:
                    with open(output_path, "wb") as f:
                        f.write(base64.b64decode(img_b64))
                    Image.open(output_path).verify()
                    print("Background image generated via Tier 2: Cloudflare Flux")
                    return "Cloudflare Flux"
        except Exception:
            pass

    if HF_TOKEN:
        try:
            hf_url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
            hf_res = requests.post(
                hf_url,
                headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"},
                json={"inputs": image_prompt},
                timeout=45
            )
            if hf_res.status_code == 200 and len(hf_res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(hf_res.content)
                Image.open(output_path).verify()
                print("Background image generated via Tier 3: HuggingFace Flux")
                return "HuggingFace Flux"
        except Exception:
            pass

    generate_gradient_fallback(output_path)
    print("Background image generated via Fallback: Gradient Background")
    return "Gradient Fallback"


def draw_dashed_rounded_rect(draw, box, radius, fill, outline, width=6, dash_len=22, gap_len=14):
    draw.rounded_rectangle(box, radius=radius, fill=fill)
    x1, y1, x2, y2 = box[0][0], box[0][1], box[1][0], box[1][1]
    for x in range(x1 + radius, x2 - radius, dash_len + gap_len):
        draw.line([(x, y1), (min(x + dash_len, x2 - radius), y1)], fill=outline, width=width)
        draw.line([(x, y2), (min(x + dash_len, x2 - radius), y2)], fill=outline, width=width)
    for y in range(y1 + radius, y2 - radius, dash_len + gap_len):
        draw.line([(x1, y), (x1, min(y + dash_len, y2 - radius))], fill=outline, width=width)
        draw.line([(x2, y), (x2, min(y + dash_len, y2 - radius))], fill=outline, width=width)


def draw_decorative_stickers(draw):
    sticker_font = get_font(random.randint(70, 100), telugu=False)
    sticker_colors = [(255, 59, 92, 230), (56, 189, 248, 230), (250, 204, 21, 230), (192, 132, 252, 230)]
    spots = [(110, 145), (965, 155), (95, 1630), (960, 1615)]
    for sx, sy in spots:
        if random.random() > 0.3:
            sym = random.choice(["?", "!", "★", "✦"])
            col = random.choice(sticker_colors)
            draw.text((sx + 4, sy + 4), sym, fill=(0, 0, 0, 140), font=sticker_font, anchor="mm")
            draw.text((sx, sy), sym, fill=col, font=sticker_font, anchor="mm")


def draw_layout_theme_details(draw, layout_theme):
    """Add a distinct visual signature for each of the 12 quiz layouts."""
    white = (255, 255, 255, 220)
    gold = (250, 204, 21, 235)
    cyan = (56, 189, 248, 235)
    pink = (244, 114, 182, 235)
    purple = (167, 139, 250, 235)

    if layout_theme == "split_character_right":
        # Warm yellow comic rays on the left, keeping the text area on the right.
        for y in range(390, 1390, 150):
            draw.line([(35, y), (300, y - 90)], fill=gold, width=9)
        draw.arc((20, 250, 370, 600), 210, 330, fill=white, width=8)
    elif layout_theme == "split_character_left":
        for y in range(390, 1390, 150):
            draw.line([(1045, y), (780, y - 90)], fill=cyan, width=9)
        draw.arc((710, 250, 1060, 600), 210, 330, fill=white, width=8)
    elif layout_theme == "top_hero_grid":
        draw.rectangle((35, 35, 1045, 1885), outline=gold, width=12)
        for x in (80, 1000):
            draw.ellipse((x-22, 390, x+22, 434), fill=gold)
    elif layout_theme == "bottom_hero_top_q":
        draw.line([(40, 610), (1040, 610)], fill=cyan, width=12)
        draw.polygon([(70, 1020), (150, 940), (230, 1020)], outline=white)
        draw.polygon([(850, 1020), (930, 940), (1010, 1020)], outline=white)
    elif layout_theme == "neon_cyber_arena":
        draw.rectangle((28, 28, 1052, 1892), outline=cyan, width=14)
        draw.rectangle((48, 48, 1032, 1872), outline=purple, width=4)
        for x in (95, 985):
            draw.line([(x, 300), (x, 1450)], fill=cyan, width=5)
    elif layout_theme == "storybook_dashed":
        draw_dashed_rounded_rect(draw, [(28, 28), (1052, 1892)], 65, None, pink, 10, 24, 16)
        for x, y in [(75, 320), (1005, 320), (75, 1450), (1005, 1450)]:
            draw.ellipse((x-18, y-18, x+18, y+18), fill=gold)
    elif layout_theme == "golden_royal_frame":
        draw.rectangle((38, 38, 1042, 1882), outline=gold, width=18)
        draw.rectangle((62, 62, 1018, 1858), outline=(180, 130, 35, 230), width=5)
        for x, y in [(80, 80), (1000, 80), (80, 1800), (1000, 1800)]:
            draw.polygon([(x, y-28), (x+28, y), (x, y+28), (x-28, y)], fill=gold)
    elif layout_theme == "comic_pop_art":
        center = (540, 950)
        for angle in range(0, 360, 30):
            import math
            ex = center[0] + int(720 * math.cos(math.radians(angle)))
            ey = center[1] + int(1050 * math.sin(math.radians(angle)))
            draw.line([center, (ex, ey)], fill=(255, 210, 40, 85), width=7)
        for x, y in [(100, 300), (980, 300), (100, 1500), (980, 1500)]:
            draw.text((x, y), "★", fill=gold, font=get_font(70, False), anchor="mm")
    elif layout_theme == "glass_minimalist":
        for x, y, r in [(100, 350, 65), (980, 500, 90), (120, 1450, 75), (960, 1600, 55)]:
            draw.ellipse((x-r, y-r, x+r, y+r), outline=(210, 235, 255, 180), width=8)
            draw.ellipse((x-r+16, y-r+16, x+r-16, y+r-16), outline=white, width=3)
    elif layout_theme == "chalkboard_classroom":
        draw.rectangle((30, 30, 1050, 1890), outline=(245, 245, 235, 220), width=10)
        draw.line([(60, 1780), (1020, 1780)], fill=(245, 245, 235, 190), width=8)
        for x, y, symbol in [(95, 300, "★"), (985, 320, "?"), (95, 1500, "✦"), (985, 1500, "★")]:
            draw.text((x, y), symbol, fill=(245, 245, 235, 220), font=get_font(72, False), anchor="mm")
    elif layout_theme == "floating_islands_2x2":
        for x, y in [(160, 330), (900, 360), (170, 1500), (900, 1510)]:
            draw.ellipse((x-95, y-22, x+95, y+22), fill=(125, 211, 252, 145))
            draw.polygon([(x-70, y-15), (x-35, y-75), (x+25, y-62), (x+70, y-15)], fill=(167, 139, 250, 175))
    elif layout_theme == "festival_lantern_glow":
        for x, y in [(100, 320), (980, 420), (110, 1450), (970, 1510)]:
            draw.line([(x, y-100), (x, y-45)], fill=gold, width=4)
            draw.rounded_rectangle((x-35, y-45, x+35, y+55), radius=20, fill=(251, 191, 36, 105), outline=gold, width=5)
            draw.line([(x-22, y+5), (x+22, y+5)], fill=gold, width=3)


def choose_contextual_layout(category, question, question_index=0):
    """Choose layout family from the question topic, with Telugu/English keyword fallback."""
    text = f"{category} {question}".lower()
    topic_keywords = {
        "history": ["history", "చరిత్ర", "రాజు", "రాజ్యం", "సామ్రాజ్యం", "యుద్ధం", "శాసనం", "స్వాతంత్ర"],
        "science": ["science", "సైన్స్", "భౌతిక", "రసాయన", "జీవశాస్త్ర", "అణువు", "గ్రహం", "శాస్త్రవేత్త", "కణం"],
        "space": ["space", "అంతరిక్ష", "గ్రహం", "నక్షత్ర", "సౌరమండల", "గెలాక్సీ", "ఉపగ్రహ"],
        "geography": ["geography", "భూగోళ", "నది", "పర్వత", "సముద్ర", "ఖండం", "దేశం", "రాజధాని", "మ్యాప్"],
        "sports": ["sports", "క్రీడ", "క్రికెట్", "ఫుట్‌బాల్", "ఒలింపిక్", "ఆటగాడు", "స్టేడియం"],
        "culture": ["culture", "సంస్కృతి", "కళ", "నృత్య", "సంగీత", "పండుగ", "దేవాలయ", "ఆంధ్రప్రదేశ్", "తెలుగు"]
    }
    topic = "general"
    category_lower = str(category or "").lower()
    # Prefer explicit AI category, then use question-language clues to refine it.
    for key, words in topic_keywords.items():
        if key in category_lower:
            topic = key
            break
    if topic == "general":
        for key, words in topic_keywords.items():
            if any(word in text for word in words):
                topic = key
                break

    layout_families = {
        "history": ["golden_royal_frame", "storybook_dashed", "festival_lantern_glow"],
        "science": ["glass_minimalist", "neon_cyber_arena", "chalkboard_classroom"],
        "space": ["floating_islands_2x2", "glass_minimalist", "neon_cyber_arena"],
        "geography": ["top_hero_grid", "bottom_hero_top_q", "floating_islands_2x2"],
        "sports": ["comic_pop_art", "split_character_right", "split_character_left"],
        "culture": ["golden_royal_frame", "festival_lantern_glow", "storybook_dashed"],
        "general": ["chalkboard_classroom", "top_hero_grid", "storybook_dashed", "glass_minimalist"]
    }
    family = layout_families[topic]
    return family[question_index % len(family)], topic


def create_quiz_image(question, opts, image_prompt, layout_theme, category="General", output_path="quiz_card.png"):
    bg_provider = download_background_image(image_prompt, "bg.jpg")

    img = Image.open("bg.jpg").convert("RGBA").resize((1080, 1920))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 45))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)
    draw_layout_theme_details(draw, layout_theme)

    # Topic-aware palettes: colors, option borders and visual accents follow the subject.
    topic_palette_map = {
        "history": [
            [(212, 175, 55), (139, 69, 19), (153, 27, 27), (180, 130, 35)],
            [(245, 200, 90), (120, 53, 15), (127, 29, 29), (161, 98, 7)]
        ],
        "science": [
            [(14, 165, 233), (99, 102, 241), (168, 85, 247), (6, 182, 212)],
            [(56, 189, 248), (37, 99, 235), (124, 58, 237), (8, 145, 178)]
        ],
        "space": [
            [(129, 140, 248), (192, 132, 252), (56, 189, 248), (244, 114, 182)],
            [(99, 102, 241), (147, 51, 234), (14, 165, 233), (217, 70, 239)]
        ],
        "geography": [
            [(14, 116, 144), (37, 99, 235), (217, 119, 6), (124, 58, 237)],
            [(2, 132, 199), (30, 64, 175), (180, 83, 9), (109, 40, 217)]
        ],
        "sports": [
            [(225, 29, 72), (234, 88, 12), (37, 99, 235), (250, 204, 21)],
            [(220, 38, 38), (249, 115, 22), (29, 78, 216), (202, 138, 4)]
        ],
        "culture": [
            [(190, 18, 60), (217, 119, 6), (124, 45, 18), (147, 51, 234)],
            [(225, 29, 72), (202, 138, 4), (146, 64, 14), (126, 34, 206)]
        ],
        "general": [
            [(225, 29, 72), (37, 99, 235), (147, 51, 234), (234, 88, 12)],
            [(219, 39, 119), (2, 132, 199), (124, 58, 237), (217, 119, 6)]
        ]
    }
    category_key = str(category or "general").lower()
    if "history" in category_key: topic_key = "history"
    elif "science" in category_key: topic_key = "science"
    elif "space" in category_key or "astronomy" in category_key: topic_key = "space"
    elif "geograph" in category_key: topic_key = "geography"
    elif "sport" in category_key: topic_key = "sports"
    elif any(k in category_key for k in ("culture", "art", "literature")): topic_key = "culture"
    else: topic_key = "general"
    colors = random.choice(topic_palette_map[topic_key])
    labels = ["A", "B", "C", "D"]

    title_font = get_font(64, telugu=False)
    label_font = get_font(44, telugu=False)
    footer_font = get_font(40, telugu=False)

    draw_decorative_stickers(draw)

    if layout_theme == "split_character_right":
        q_font = get_font(42, telugu=True)
        opt_font = get_font(36, telugu=True)
        draw.rounded_rectangle([(430, 175), (990, 295)], radius=30, fill=(250, 204, 21, 255), outline=(120, 53, 15, 255), width=7)
        draw.text((710, 235), "QUIZ TIME!", fill=(30, 27, 75, 255), font=title_font, anchor="mm")
        wrapped_q = textwrap.fill(question, width=18)
        draw_dashed_rounded_rect(draw, [(420, 340), (1000, 740)], radius=35, fill=(255, 255, 255, 235), outline=(147, 51, 234, 255), width=6)
        draw.multiline_text((710, 540), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=14)
        for i in range(4):
            y1 = 785 + (i * 150)
            y2 = y1 + 120
            draw.rounded_rectangle([(420, y1), (1000, y2)], radius=60, fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.ellipse([(432, y1 + 10), (532, y2 - 10)], fill=colors[i])
            draw.text((482, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
            draw.text((552, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=20, placeholder="..."), fill=(20, 20, 20), font=opt_font, anchor="lm")
        draw.rounded_rectangle([(130, 1490), (890, 1605)], radius=32, fill=(250, 204, 21, 255), outline=(220, 38, 38, 255), width=5)
        draw.text((510, 1547), "Comment your answer!", fill=(15, 23, 42, 255), font=footer_font, anchor="mm")

    elif layout_theme == "split_character_left":
        q_font = get_font(42, telugu=True)
        opt_font = get_font(36, telugu=True)
        draw.rounded_rectangle([(80, 175), (650, 295)], radius=30, fill=(255, 107, 0, 255), outline=(255, 255, 255, 255), width=6)
        draw.text((365, 235), "QUIZ TIME!", fill=(255, 255, 255, 255), font=title_font, anchor="mm")
        wrapped_q = textwrap.fill(question, width=18)
        draw_dashed_rounded_rect(draw, [(75, 340), (665, 740)], radius=35, fill=(255, 255, 255, 235), outline=(37, 99, 235, 255), width=6)
        draw.multiline_text((370, 540), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=14)
        for i in range(4):
            y1 = 785 + (i * 150)
            y2 = y1 + 120
            draw.rounded_rectangle([(75, y1), (665, y2)], radius=60, fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.ellipse([(87, y1 + 10), (187, y2 - 10)], fill=colors[i])
            draw.text((137, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
            draw.text((207, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=20, placeholder="..."), fill=(20, 20, 20), font=opt_font, anchor="lm")
        draw.rounded_rectangle([(150, 1490), (910, 1605)], radius=32, fill=(250, 204, 21, 255), outline=(37, 99, 235, 255), width=5)
        draw.text((530, 1547), "Comment your answer!", fill=(15, 23, 42, 255), font=footer_font, anchor="mm")

    elif layout_theme in ("top_hero_grid", "floating_islands_2x2"):
        q_font = get_font(46, telugu=True)
        draw.rounded_rectangle([(240, 155), (840, 255)], radius=30, fill=(250, 204, 21, 245), outline=(255, 255, 255, 255), width=5)
        draw.text((540, 205), "QUIZ TIME!", fill=(20, 20, 20, 255), font=get_font(56, False), anchor="mm")
        wrapped_q = textwrap.fill(question, width=25)
        draw.rounded_rectangle([(100, 670), (980, 960)], radius=36, fill=(255, 255, 255, 238), outline=(234, 88, 12, 255), width=7)
        draw.multiline_text((540, 815), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=14)
        grid_coords = [(95, 1005, 520, 1185), (555, 1005, 980, 1185), (95, 1220, 520, 1400), (555, 1220, 980, 1400)]
        for i in range(4):
            x1, y1, x2, y2 = grid_coords[i]
            draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=35, fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.ellipse([(x1 + 14, y1 + 42), (x1 + 102, y1 + 130)], fill=colors[i])
            draw.text((x1 + 58, y1 + 86), labels[i], fill=(255, 255, 255), font=get_font(42, False), anchor="mm")
            draw.multiline_text((x1 + 120, (y1 + y2) // 2 + 2), textwrap.fill(str(opts[i]), width=14), fill=(20, 20, 20), font=get_font(35, True), anchor="lm", spacing=6)
        draw.rounded_rectangle([(160, 1470), (920, 1580)], radius=32, fill=(250, 204, 21, 255))
        draw.text((540, 1525), "Comment your answer!", fill=(0, 0, 0, 255), font=footer_font, anchor="mm")

    elif layout_theme == "bottom_hero_top_q":
        q_font = get_font(46, telugu=True)
        draw.rounded_rectangle([(240, 150), (840, 245)], radius=30, fill=(225, 29, 72, 250), outline=(255, 255, 255, 255), width=5)
        draw.text((540, 197), "QUIZ TIME!", fill=(255, 255, 255, 255), font=get_font(54, False), anchor="mm")
        wrapped_q = textwrap.fill(question, width=25)
        draw.rounded_rectangle([(100, 280), (980, 560)], radius=36, fill=(255, 255, 255, 238), outline=(37, 99, 235, 255), width=7)
        draw.multiline_text((540, 420), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=14)
        grid_coords = [(95, 595, 520, 765), (555, 595, 980, 765), (95, 795, 520, 965), (555, 795, 980, 965)]
        for i in range(4):
            x1, y1, x2, y2 = grid_coords[i]
            draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=35, fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.ellipse([(x1 + 14, y1 + 38), (x1 + 98, y1 + 122)], fill=colors[i])
            draw.text((x1 + 56, y1 + 80), labels[i], fill=(255, 255, 255), font=get_font(40, False), anchor="mm")
            draw.multiline_text((x1 + 115, (y1 + y2) // 2 + 2), textwrap.fill(str(opts[i]), width=14), fill=(20, 20, 20), font=get_font(34, True), anchor="lm", spacing=6)
        draw.rounded_rectangle([(160, 1500), (920, 1605)], radius=32, fill=(250, 204, 21, 255))
        draw.text((540, 1552), "Comment your answer!", fill=(0, 0, 0, 255), font=footer_font, anchor="mm")

    elif layout_theme in ("neon_cyber_arena", "festival_lantern_glow"):
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rounded_rectangle([(200, 175), (880, 295)], radius=45, fill=(147, 51, 234, 255), outline=(250, 204, 21, 255), width=6)
        draw.text((540, 235), "QUIZ TIME!", fill=(255, 255, 255, 255), font=title_font, anchor="mm")
        wrapped_q = textwrap.fill(question, width=23)
        draw.rounded_rectangle([(105, 360), (975, 730)], radius=40, fill=(15, 23, 42, 220), outline=(56, 189, 248, 255), width=7)
        draw.multiline_text((540, 545), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=16)
        for i in range(4):
            y1 = 795 + (i * 165)
            y2 = y1 + 130
            draw.rounded_rectangle([(120, y1), (960, y2)], radius=65, fill=(30, 41, 59, 225), outline=colors[i], width=6)
            draw.ellipse([(135, y1 + 12), (241, y2 - 12)], fill=colors[i])
            draw.text((188, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
            draw.text((270, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=25, placeholder="..."), fill=(255, 255, 255), font=opt_font, anchor="lm")
        draw.rounded_rectangle([(160, 1505), (920, 1620)], radius=35, fill=(56, 189, 248, 255))
        draw.text((540, 1562), "Comment your answer!", fill=(15, 23, 42, 255), font=footer_font, anchor="mm")

    elif layout_theme in ("golden_royal_frame", "comic_pop_art"):
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rectangle([(210, 175), (870, 295)], fill=(250, 204, 21, 255), outline=(15, 23, 42, 255), width=8)
        draw.text((540, 235), "QUIZ TIME!", fill=(15, 23, 42, 255), font=title_font, anchor="mm")
        wrapped_q = textwrap.fill(question, width=23)
        draw.rectangle([(112, 368), (982, 738)], fill=(15, 23, 42, 255))
        draw.rectangle([(100, 356), (970, 726)], fill=(255, 255, 255, 240), outline=(225, 29, 72, 255), width=7)
        draw.multiline_text((535, 541), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=16)
        for i in range(4):
            y1 = 795 + (i * 165)
            y2 = y1 + 128
            draw.rectangle([(126, y1 + 8), (966, y2 + 8)], fill=(15, 23, 42, 255))
            draw.rectangle([(118, y1), (958, y2)], fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.rectangle([(118, y1), (225, y2)], fill=colors[i])
            draw.text((171, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
            draw.text((255, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=25, placeholder="..."), fill=(15, 23, 42), font=opt_font, anchor="lm")
        draw.rectangle([(160, 1505), (920, 1615)], fill=(225, 29, 72, 255), outline=(255, 255, 255, 255), width=6)
        draw.text((540, 1560), "Comment your answer!", fill=(255, 255, 255, 255), font=footer_font, anchor="mm")

    else:
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rounded_rectangle([(200, 175), (880, 295)], radius=35, fill=(225, 29, 72, 255), outline=(255, 255, 255, 255), width=6)
        draw.text((540, 235), "QUIZ TIME!", fill=(255, 255, 255, 255), font=title_font, anchor="mm")
        wrapped_q = textwrap.fill(question, width=23)
        draw_dashed_rounded_rect(draw, [(105, 360), (975, 730)], radius=40, fill=(255, 255, 255, 238), outline=(147, 51, 234, 255), width=7)
        draw.multiline_text((540, 545), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=16)
        for i in range(4):
            y1 = 795 + (i * 165)
            y2 = y1 + 130
            draw.rounded_rectangle([(120, y1), (960, y2)], radius=65, fill=(255, 255, 255, 240), outline=colors[i], width=6)
            draw.ellipse([(135, y1 + 12), (241, y2 - 12)], fill=colors[i])
            draw.text((188, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
            draw.text((270, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=25, placeholder="..."), fill=(20, 20, 20), font=opt_font, anchor="lm")
        draw.rounded_rectangle([(160, 1505), (920, 1620)], radius=35, fill=(250, 204, 21, 255), outline=(225, 29, 72, 255), width=5)
        draw.text((540, 1562), "Comment your answer!", fill=(15, 23, 42, 255), font=footer_font, anchor="mm")

    img.convert("RGB").save(output_path)
    return bg_provider


async def generate_voice(text, out_audio="voice.mp3", max_retries=4):
    """Generate Telugu voice with retries for temporary edge-tts/network failures."""
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            communicate = edge_tts.Communicate(text, "te-IN-ShrutiNeural")
            await communicate.save(out_audio)
            if os.path.exists(out_audio) and os.path.getsize(out_audio) > 0:
                return out_audio
            raise RuntimeError("edge-tts completed without creating a valid audio file")
        except Exception as exc:
            last_error = exc
            print(f"edge-tts attempt {attempt}/{max_retries} failed: {exc}")
            if os.path.exists(out_audio):
                try:
                    os.remove(out_audio)
                except OSError:
                    pass
            if attempt < max_retries:
                await asyncio.sleep(min(2 ** attempt, 10))
    raise RuntimeError(f"edge-tts failed after {max_retries} attempts: {last_error}") from last_error


def create_video(image_path="quiz_card.png", audio_path="voice.mp3", bg_music_path=None, video_path="final_reel.mp4"):
    if bg_music_path and os.path.exists(bg_music_path):
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", image_path,
            "-i", audio_path, "-stream_loop", "-1", "-i", bg_music_path,
            "-filter_complex", "[1:a]volume=1.5[a1];[2:a]volume=0.35[a2];[a1][a2]amix=inputs=2:duration=first:dropout_transition=2[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
            "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-shortest", video_path
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", image_path, "-i", audio_path,
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.0",
            "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-shortest", video_path
        ]
    subprocess.run(cmd, check=True)


def upload_asset_to_release(release_id, file_path, content_type):
    upload_url = f"https://uploads.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}/assets?name={os.path.basename(file_path)}"
    with open(file_path, "rb") as f:
        asset_res = requests.post(
            upload_url,
            headers={"Authorization": f"token {GITHUB_TOKEN}", "Content-Type": content_type},
            data=f.read()
        ).json()
    if "browser_download_url" not in asset_res:
        raise Exception(f"GitHub Release asset upload failed for {file_path}: {asset_res}")
    return asset_res["browser_download_url"]


def upload_media_to_github_release(video_path="final_reel.mp4", cover_path="quiz_card.png"):
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    tag_name = f"temp-reel-{int(time.time())}"
    rel_url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"

    rel_res = requests.post(rel_url, headers=headers, json={"tag_name": tag_name, "name": tag_name}).json()
    if "id" not in rel_res:
        raise Exception(f"GitHub Release creation failed: {rel_res}")

    release_id = rel_res["id"]
    video_url = upload_asset_to_release(release_id, video_path, "video/mp4")
    cover_url = upload_asset_to_release(release_id, cover_path, "image/png")
    time.sleep(5)
    return video_url, cover_url, release_id, tag_name


def delete_github_release(release_id, tag_name):
    if not release_id or not tag_name:
        return
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}", headers=headers)
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{tag_name}", headers=headers)


def get_live_telugu_location():
    cities = [
        "Hyderabad, Telangana",
        "Vijayawada, Andhra Pradesh",
        "Visakhapatnam, Andhra Pradesh",
        "Warangal, Telangana",
        "Tirupati, Andhra Pradesh",
        "Guntur, Andhra Pradesh"
    ]
    random.shuffle(cities)

    for city in cities:
        try:
            search_res = requests.get(
                "https://graph.facebook.com/v21.0/pages/search",
                params={
                    "q": city,
                    "fields": "id,name,location",
                    "limit": 3,
                    "access_token": IG_ACCESS_TOKEN
                },
                timeout=15
            ).json()
            data = search_res.get("data", [])
            for item in data:
                if "id" in item:
                    return item.get("name", city), item["id"]
        except Exception as e:
            print(f"Live location search warning ({city}): {e}")

    return None, None


def create_and_wait_container(base_url, payload):
    res = requests.post(f"{base_url}/media", data=payload, timeout=30).json()
    if "id" not in res:
        return None, res

    creation_id = res["id"]
    last_status_res = {}
    for _ in range(30):
        time.sleep(10)
        status_res = requests.get(
            f"https://graph.facebook.com/v21.0/{creation_id}",
            params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN},
            timeout=20
        ).json()
        last_status_res = status_res
        status = status_res.get("status_code")
        if status == "FINISHED":
            return creation_id, None
        elif status == "ERROR":
            return None, status_res

    return None, {"error": f"Video processing timed out: {last_status_res}"}


def publish_container_with_retry(base_url, creation_id):
    last_pub_res = {}
    for attempt_num in range(1, 5):
        pub_res = requests.post(
            f"{base_url}/media_publish",
            data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN},
            timeout=30
        ).json()
        last_pub_res = pub_res

        if "id" in pub_res:
            return True, pub_res

        err = pub_res.get("error", {})
        if err.get("error_subcode") == 2207078:
            print("Trial Reel daily limit reached (subcode 2207078). Switching to Regular Reel...")
            return False, pub_res

        is_transient = err.get("is_transient", False) or err.get("code") in (1, 2)
        if is_transient and attempt_num < 4:
            wait_sec = attempt_num * 10
            print(f"Transient Instagram publish error (attempt {attempt_num}/4), retrying in {wait_sec}s: {pub_res}")
            time.sleep(wait_sec)
        else:
            break

    return False, last_pub_res


def post_to_instagram(video_url, cover_url, caption):
    base_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}"
    city_name, loc_id = get_live_telugu_location()

    # Step 1: Try publishing as a Trial Reel first
    trial_attempts = []
    if loc_id:
        trial_attempts.append((
            f"Trial Reel ({city_name})",
            {
                "media_type": "REELS",
                "video_url": video_url,
                "cover_url": cover_url,
                "caption": caption,
                "location_id": loc_id,
                "audio_name": "Quiz Times Telugu Challenge",
                "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
                "access_token": IG_ACCESS_TOKEN
            }
        ))

    trial_attempts.append((
        "Trial Reel (Audio + Cover)",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "cover_url": cover_url,
            "caption": caption,
            "audio_name": "Quiz Times Telugu Challenge",
            "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
            "access_token": IG_ACCESS_TOKEN
        }
    ))

    last_err = {}

    for mode_label, payload in trial_attempts:
        creation_id, c_err = create_and_wait_container(base_url, payload)
        if not creation_id:
            last_err = c_err
            continue

        ok, pub_res = publish_container_with_retry(base_url, creation_id)
        if ok:
            return mode_label

        last_err = pub_res
        if pub_res.get("error", {}).get("error_subcode") == 2207078:
            break

    # Step 2: Automatic Fallback to Regular Reel if Trial Reel daily limit is reached
    regular_attempts = []
    if loc_id:
        regular_attempts.append((
            f"Regular Reel Fallback ({city_name})",
            {
                "media_type": "REELS",
                "video_url": video_url,
                "cover_url": cover_url,
                "caption": caption,
                "location_id": loc_id,
                "audio_name": "Quiz Times Telugu Challenge",
                "share_to_feed": "true",
                "access_token": IG_ACCESS_TOKEN
            }
        ))

    regular_attempts.append((
        "Regular Reel Fallback (Audio + Cover)",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "cover_url": cover_url,
            "caption": caption,
            "audio_name": "Quiz Times Telugu Challenge",
            "share_to_feed": "true",
            "access_token": IG_ACCESS_TOKEN
        }
    ))

    regular_attempts.append((
        "Regular Reel Minimal Fallback",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": IG_ACCESS_TOKEN
        }
    ))

    for mode_label, payload in regular_attempts:
        creation_id, c_err = create_and_wait_container(base_url, payload)
        if not creation_id:
            last_err = c_err
            continue

        ok, pub_res = publish_container_with_retry(base_url, creation_id)
        if ok:
            return mode_label
        last_err = pub_res

    raise Exception(f"Publish failed across Trial & Regular Reel modes: {last_err}")

def main():
    try:
        with open(STATE_FILE, "r") as f:
            state = json.load(f)

        df = pd.read_excel(EXCEL_FILE)
        df.columns = df.columns.str.strip()
        df = df.dropna(subset=["Question", "A", "B", "C", "D"]).reset_index(drop=True)
        total_rows = len(df)
        current_idx = state.get("last_row", 0)

        if current_idx >= total_rows:
            send_telegram("🛑 ఆటోమేషన్ ఆగిపోయింది: మీ Excel ఫైల్‌లోని అన్ని ప్రశ్నలు పూర్తయ్యాయి! దయచేసి కొత్త ప్రశ్నలు యాడ్ చేయండి.")
            return

        row = df.iloc[current_idx]
        question = str(row["Question"]).strip()
        opts = [
            str(row["A"]).strip(),
            str(row["B"]).strip(),
            str(row["C"]).strip(),
            str(row["D"]).strip()
        ]

        layouts = [
            "split_character_right",
            "split_character_left",
            "top_hero_grid",
            "bottom_hero_top_q",
            "neon_cyber_arena",
            "storybook_dashed",
            "golden_royal_frame",
            "comic_pop_art",
            "glass_minimalist",
            "chalkboard_classroom",
            "floating_islands_2x2",
            "festival_lantern_glow"
        ]
        art_styles = [
            "3D Pixar Disney Animation Style",
            "Vibrant Watercolor & Ink Storybook Art",
            "3D Claymation Cute Miniature World",
            "Retro Comic Book Pop-Art Illustration",
            "Origami & Layered Paper Cutout 3D Art",
            "Cyberpunk Neon Glowing 3D Studio",
            "Studio Ghibli Hand-Painted Anime Scenery",
            "Low-Poly Geometric 3D Digital Art",
            "Golden Royal Oil Painting Fantasy",
            "Soft Pastel Dreamy Vector Illustration"
        ]

        chosen_style = art_styles[(current_idx + (current_idx // len(layouts))) % len(art_styles)]

        # 1. AI analyzes the question topic and creates a matching background prompt.
        meta = get_ai_metadata(question, opts, "contextual_auto", chosen_style)
        chosen_layout, detected_topic = choose_contextual_layout(meta.get("category", "General"), question, current_idx)
        meta["topic_theme"] = detected_topic
        full_caption = meta["caption"] + "\n\n.\n.\n" + meta["hashtags"]

        # 2. Generate topic-matched background, layout family, colors and decorations.
        bg_provider = create_quiz_image(question, opts, meta["image_prompt"], chosen_layout, detected_topic)

        # 3. Generate Telugu Voice & Distinct Multi-Track BG Music per Reel
        voice_text = (
            f"{question}. "
            f"ఆప్షన్ ఏ: {opts[0]}. "
            f"ఆప్షన్ బి: {opts[1]}. "
            f"ఆప్షన్ సి: {opts[2]}. "
            f"ఆప్షన్ డి: {opts[3]}. "
            f"మీ సమాధానాన్ని కామెంట్ చేయండి! "
            f"మరిన్ని ఇలాంటి పోస్ట్‌ల కోసం మన పేజీని ఫాలో చేయండి మరియు మీ ఫ్రెండ్స్‌కి షేర్ చేయండి!"
        )
        asyncio.run(generate_voice(voice_text))
        bg_music_path, music_style_name = generate_unique_bg_music(current_idx)
        create_video(bg_music_path=bg_music_path)

        # 4. Check TEST_MODE: If True, send preview video to Telegram & skip Instagram upload / state increment
        if TEST_MODE:
            preview_caption = (
                f"🧪 TEST MODE PREVIEW (ప్రశ్న #{current_idx + 1}/{total_rows})\n"
                f"🎨 లేఅవుట్: {chosen_layout}\n"
                f"🧩 టాపిక్: {meta.get('topic_theme', meta.get('category', 'General'))}\n"
                f"🖼️ ఇమేజ్ AI: {bg_provider}\n"
                f"🎵 మ్యూజిక్: {music_style_name}\n\n"
                f"{full_caption}"
            )
            send_telegram_video("final_reel.mp4", preview_caption)
            send_telegram(
                "ℹ️ TEST_MODE ON లో ఉంది కాబట్టి వీడియో Instagram కు అప్‌లోడ్ కాలేదు మరియు state.json మారలేదు. "
                "మళ్ళీ Instagram లో పోస్ట్ చేయాలంటే GitHub Secrets లో TEST_MODE ని false గా మార్చండి."
            )
            print("TEST_MODE run completed successfully. Sent preview to Telegram.")
            return

        # 5. Production Mode: Upload Video & Cover Image to GitHub Release, then Post to Instagram
        video_url, cover_url, release_id, tag_name = upload_media_to_github_release()
        try:
            applied_mode = post_to_instagram(video_url, cover_url, full_caption)
        finally:
            delete_github_release(release_id, tag_name)

        # 5. Update State
        new_idx = current_idx + 1
        with open(STATE_FILE, "w") as f:
            json.dump({"last_row": new_idx}, f, indent=2)

        remaining = total_rows - new_idx
        msg = (
            "✅ Quiz Times Trial Reel అప్‌లోడ్ అయింది!\n"
            f"📌 ప్రశ్న నంబర్: {new_idx}/{total_rows}\n"
            f"🤖 క్యాప్షన్ AI: {meta.get('ai_provider', 'AI')}\n"
            f"🖼️ ఇమేజ్ AI: {bg_provider}\n"
            f"📍 సెట్టింగ్స్: {applied_mode}\n"
            f"🎵 మ్యూజిక్ స్టైల్: {music_style_name}\n"
            f"🎨 లేఅవుట్: {chosen_layout}\n"
            f"🧩 టాపిక్ థీమ్: {meta.get('topic_theme', meta['category'])}\n"
            f"🏷️ కేటగిరీ: {meta['category']}\n"
            f"📊 మిగిలి ఉన్న ప్రశ్నలు: {remaining}"
        )

        if remaining <= 5:
            msg += f"\n\n⚠️ హెచ్చరిక: Excel ఫైల్‌లో కేవలం {remaining} ప్రశ్నలు మాత్రమే మిగిలి ఉన్నాయి! త్వరగా కొత్తవి యాడ్ చేయండి."

        send_telegram(msg)

    except Exception as e:
        send_telegram("❌ Quiz Times ఆటోమేషన్ ఎర్రర్:\n" + str(e))
        raise e


if __name__ == "__main__":
    main()
