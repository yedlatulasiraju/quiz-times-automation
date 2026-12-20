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


def get_ai_metadata(question, opts):
    """
    AI స్వయంగా ప్రశ్నలోని అంశాన్ని (Topic) విశ్లేషించి, దానికి సరిపోయే డిజైన్ స్టైల్, 
    రంగులు, లేఅవుట్ మరియు బ్యాక్‌గ్రౌండ్ ప్రాంప్ట్‌ను నిర్ణయిస్తుంది.
    """
    prompt = f"""
    You are an expert Telugu Instagram Graphic Designer & Content Creator for "Quiz Times".
    Analyze this Telugu MCQ question and decide the BEST visual template design, layout, and color scheme that matches the exact topic of the question:
    Question: {question}
    Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

    Choose the most suitable "design_style" from this list based on the question's topic:
    - "royal_heritage" (Best for History, Culture, Temples, States, Traditions, Kings)
    - "neon_cyber_space" (Best for Science, Space, Technology, Physics, Future)
    - "top_hero_showcase" (Best when a prominent visual object/landmark/animal/person should be showcased at the top 35% of the screen, with a 2x2 option grid below)
    - "bottom_hero_showcase" (Best when the question is at the top and a rich scenic illustration like Geography, Rivers, Mountains, Nature is at the bottom 35%)
    - "comic_pop_arena" (Best for Sports, Movies, Entertainment, Pop Culture, Records)
    - "storybook_classroom" (Best for Literature, Language, Kids, General Knowledge, Fun Facts)

    Return ONLY a valid JSON object with these exact 7 keys:
    1. "category": Subject category in English (e.g., History, Culture, Science, Geography, Sports, GK).
    2. "design_style": One exact string from the 6 styles above that fits the question topic best.
    3. "theme_accent_hex": A vibrant hex color code matching the topic mood (e.g., "#F5D061" royal gold for heritage, "#38BDF8" cyan for space/water, "#F43F5E" crimson for sports/energy, "#A855F7" purple for mystery, "#F97316" saffron for culture).
    4. "card_bg_hex": A deep contrasting dark hex color code for the text card so white Telugu text pops clearly (e.g., "#121C24", "#0F172A", "#1E1B4B", "#27131A", "#06241E").
    5. "image_prompt": "Detailed vertical illustration matching the exact subject of the question ({question}). Place iconic topic visuals according to the chosen design_style layout (e.g., for royal_heritage: intricate cultural monuments, temples, and motifs along the outer corners and borders; for top_hero_showcase: central hero subject in the top 35%; for bottom_hero_showcase: rich scenic landscape in the bottom 35%; for neon_cyber_space: glowing futuristic sci-fi elements around edges). Rich atmospheric lighting, high detail, strictly NO text, NO letters, NO numbers, NO words."
    6. "caption": Write a highly engaging, catchy Instagram Reels caption in natural conversational Telugu (2-3 short lines). Start with an attention-grabbing hook/challenge, ask viewers to comment A, B, C, or D below and tag a smart friend. Use expressive emojis. Do NOT reveal the correct answer!
    7. "hashtags": A string of 6 viral Telugu and English quiz hashtags tailored to the category (3 Telugu hashtags + 3 English hashtags).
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
                    print(f"Metadata & Design decided via Tier 1: Google Gemini ({g_model})")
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
                print("Metadata & Design decided via Tier 2: Groq AI")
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
    print("Metadata & Design decided via Tier 3: OpenRouter AI")
    return data


def hex_to_rgba(hex_str, alpha=255, fallback=(245, 208, 97, 255)):
    try:
        h = hex_str.lstrip("#")
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)
    except Exception:
        pass
    return fallback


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


def draw_double_border_card(draw, box, radius, fill, border_col):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=border_col, width=6)
    x1, y1, x2, y2 = box[0][0] + 14, box[0][1] + 14, box[1][0] - 14, box[1][1] - 14
    inner_col = (border_col[0], border_col[1], border_col[2], 150)
    draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=max(10, radius - 10), outline=inner_col, width=2)


def draw_dashed_rounded_rect(draw, box, radius, fill, outline, width=6, dash_len=22, gap_len=14):
    draw.rounded_rectangle(box, radius=radius, fill=fill)
    x1, y1, x2, y2 = box[0][0], box[0][1], box[1][0], box[1][1]
    for x in range(x1 + radius, x2 - radius, dash_len + gap_len):
        draw.line([(x, y1), (min(x + dash_len, x2 - radius), y1)], fill=outline, width=width)
        draw.line([(x, y2), (min(x + dash_len, x2 - radius), y2)], fill=outline, width=width)
    for y in range(y1 + radius, y2 - radius, dash_len + gap_len):
        draw.line([(x1, y), (x1, min(y + dash_len, y2 - radius))], fill=outline, width=width)
        draw.line([(x2, y), (x2, min(y + dash_len, y2 - radius))], fill=outline, width=width)


def create_quiz_image(question, opts, meta, output_path="quiz_card.png"):
    """
    AI నిర్ణయించిన design_style మరియు రంగుల ఆధారంగా ప్రతి ప్రశ్నకు వేర్వేరు టెంప్లేట్ నిర్మిస్తుంది.
    """
    bg_provider = download_background_image(meta["image_prompt"], "bg.jpg")

    img = Image.open("bg.jpg").convert("RGBA").resize((1080, 1920))
    overlay = Image.new("RGBA", img.size, (10, 15, 25, 75))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    design_style = meta.get("design_style", "royal_heritage")
    accent = hex_to_rgba(meta.get("theme_accent_hex", "#F5D061"), 255, (245, 208, 97, 255))
    card_bg = hex_to_rgba(meta.get("card_bg_hex", "#16222C"), 215, (22, 34, 44, 215))
    opt_bg = (min(255, card_bg[0] + 18), min(255, card_bg[1] + 18), min(255, card_bg[2] + 18), 228)

    title_font = get_font(60, telugu=False)
    label_font = get_font(40, telugu=False)
    footer_font = get_font(38, telugu=True)
    labels = ["A.", "B.", "C.", "D."]
    footer_y = 1525

    # 1. ROYAL HERITAGE STYLE (Ornate Frosted Glass + Double Golden Borders)
    if design_style == "royal_heritage":
        q_font = get_font(54, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw_double_border_card(draw, [(220, 145), (860, 275)], radius=55, fill=card_bg, border_col=accent)
        draw.text((540, 210), "✦ QUIZ TIME ✦", fill=accent, font=title_font, anchor="mm")

        draw_double_border_card(draw, [(115, 325), (965, 1435)], radius=40, fill=card_bg, border_col=accent)
        draw.line([(360, 405), (720, 405)], fill=accent, width=3)
        draw.ellipse([(532, 397), (548, 413)], fill=accent)

        wrapped_q = textwrap.fill(question, width=21)
        draw.multiline_text((540, 560), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=18)

        for i in range(4):
            y1 = 770 + (i * 155)
            y2 = y1 + 122
            draw.rounded_rectangle([(175, y1), (905, y2)], radius=24, fill=opt_bg, outline=accent, width=3)
            draw.rounded_rectangle([(195, y1 + 20), (285, y2 - 20)], radius=18, fill=accent)
            draw.text((240, (y1 + y2) // 2), labels[i], fill=(15, 20, 30, 255), font=label_font, anchor="mm")
            draw.text((315, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=24, placeholder="..."), fill=(255, 255, 255, 255), font=opt_font, anchor="lm")
        footer_y = 1515

    # 2. TOP HERO SHOWCASE (Top 35% open for topic artwork + 2x2 Option Grid below)
    elif design_style == "top_hero_showcase":
        q_font = get_font(46, telugu=True)
        opt_font = get_font(35, telugu=True)
        draw.rounded_rectangle([(240, 145), (840, 245)], radius=32, fill=accent, outline=(255, 255, 255, 255), width=4)
        draw.text((540, 195), "QUIZ TIME", fill=(15, 20, 30, 255), font=get_font(54, False), anchor="mm")

        wrapped_q = textwrap.fill(question, width=25)
        draw.rounded_rectangle([(95, 665), (985, 945)], radius=36, fill=card_bg, outline=accent, width=6)
        draw.multiline_text((540, 805), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=14)

        grid_coords = [(95, 985, 520, 1160), (560, 985, 985, 1160), (95, 1190, 520, 1365), (560, 1190, 985, 1365)]
        for i in range(4):
            x1, y1, x2, y2 = grid_coords[i]
            draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=30, fill=opt_bg, outline=accent, width=5)
            draw.ellipse([(x1 + 16, y1 + 42), (x1 + 98, y1 + 124)], fill=accent)
            draw.text((x1 + 57, y1 + 83), labels[i], fill=(15, 20, 30, 255), font=get_font(38, False), anchor="mm")
            draw.multiline_text((x1 + 115, (y1 + y2) // 2 + 2), textwrap.fill(str(opts[i]), width=14), fill=(255, 255, 255, 255), font=opt_font, anchor="lm", spacing=6)
        footer_y = 1460

    # 3. BOTTOM HERO SHOWCASE (Question & 2x2 Grid at top + Call-to-action right below options + Bottom open for scenery)
    elif design_style == "bottom_hero_showcase":
        q_font = get_font(46, telugu=True)
        opt_font = get_font(34, telugu=True)
        draw.rounded_rectangle([(240, 140), (840, 235)], radius=30, fill=accent, outline=(255, 255, 255, 255), width=4)
        draw.text((540, 187), "QUIZ TIME", fill=(15, 20, 30, 255), font=get_font(52, False), anchor="mm")

        wrapped_q = textwrap.fill(question, width=25)
        draw.rounded_rectangle([(95, 270), (985, 550)], radius=36, fill=card_bg, outline=accent, width=6)
        draw.multiline_text((540, 410), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=14)

        grid_coords = [(95, 585, 520, 755), (560, 585, 985, 755), (95, 785, 520, 955), (560, 785, 985, 955)]
        for i in range(4):
            x1, y1, x2, y2 = grid_coords[i]
            draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=30, fill=opt_bg, outline=accent, width=5)
            draw.ellipse([(x1 + 16, y1 + 42), (x1 + 96, y1 + 122)], fill=accent)
            draw.text((x1 + 56, y1 + 82), labels[i], fill=(15, 20, 30, 255), font=get_font(38, False), anchor="mm")
            draw.multiline_text((x1 + 112, (y1 + y2) // 2 + 2), textwrap.fill(str(opts[i]), width=14), fill=(255, 255, 255, 255), font=opt_font, anchor="lm", spacing=6)
        footer_y = 1045

    # 4. NEON CYBER SPACE STYLE (Glowing Pill Options + Futuristic Frame)
    elif design_style == "neon_cyber_space":
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rounded_rectangle([(210, 165), (870, 285)], radius=60, fill=card_bg, outline=accent, width=6)
        draw.text((540, 225), "QUIZ TIME", fill=accent, font=title_font, anchor="mm")

        wrapped_q = textwrap.fill(question, width=23)
        draw.rounded_rectangle([(110, 340), (970, 700)], radius=45, fill=card_bg, outline=accent, width=6)
        draw.multiline_text((540, 520), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=16)

        for i in range(4):
            y1 = 755 + (i * 155)
            y2 = y1 + 125
            draw.rounded_rectangle([(130, y1), (950, y2)], radius=65, fill=opt_bg, outline=accent, width=5)
            draw.ellipse([(148, y1 + 14), (244, y2 - 14)], fill=accent)
            draw.text((196, (y1 + y2) // 2), labels[i], fill=(15, 20, 30, 255), font=label_font, anchor="mm")
            draw.text((275, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=24, placeholder="..."), fill=(255, 255, 255, 255), font=opt_font, anchor="lm")
        footer_y = 1465

    # 5. COMIC POP ARENA STYLE (Bold Hard-Shadow Geometric Blocks)
    elif design_style == "comic_pop_arena":
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rectangle([(215, 165), (865, 285)], fill=accent, outline=(255, 255, 255, 255), width=6)
        draw.text((540, 225), "QUIZ TIME!", fill=(15, 20, 30, 255), font=title_font, anchor="mm")

        wrapped_q = textwrap.fill(question, width=23)
        draw.rectangle([(122, 352), (982, 712)], fill=(0, 0, 0, 220))
        draw.rectangle([(110, 340), (970, 700)], fill=card_bg, outline=accent, width=7)
        draw.multiline_text((540, 520), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=16)

        for i in range(4):
            y1 = 755 + (i * 155)
            y2 = y1 + 122
            draw.rectangle([(140, y1 + 10), (960, y2 + 10)], fill=(0, 0, 0, 220))
            draw.rectangle([(130, y1), (950, y2)], fill=opt_bg, outline=accent, width=5)
            draw.rectangle([(130, y1), (235, y2)], fill=accent)
            draw.text((182, (y1 + y2) // 2), labels[i], fill=(15, 20, 30, 255), font=label_font, anchor="mm")
            draw.text((265, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=24, placeholder="..."), fill=(255, 255, 255, 255), font=opt_font, anchor="lm")
        footer_y = 1465

    # 6. STORYBOOK CLASSROOM STYLE (Dashed Playful Borders)
    else:
        q_font = get_font(50, telugu=True)
        opt_font = get_font(44, telugu=True)
        draw.rounded_rectangle([(210, 165), (870, 285)], radius=35, fill=accent, outline=(255, 255, 255, 255), width=5)
        draw.text((540, 225), "QUIZ TIME!", fill=(15, 20, 30, 255), font=title_font, anchor="mm")

        wrapped_q = textwrap.fill(question, width=23)
        draw_dashed_rounded_rect(draw, [(110, 340), (970, 700)], radius=40, fill=card_bg, outline=accent, width=7)
        draw.multiline_text((540, 520), wrapped_q, fill=(255, 255, 255, 255), font=q_font, anchor="mm", align="center", spacing=16)

        for i in range(4):
            y1 = 755 + (i * 155)
            y2 = y1 + 125
            draw.rounded_rectangle([(130, y1), (950, y2)], radius=30, fill=opt_bg, outline=accent, width=5)
            draw.rounded_rectangle([(148, y1 + 16), (242, y2 - 16)], radius=18, fill=accent)
            draw.text((195, (y1 + y2) // 2), labels[i], fill=(15, 20, 30, 255), font=label_font, anchor="mm")
            draw.text((270, (y1 + y2) // 2 + 4), textwrap.shorten(str(opts[i]), width=24, placeholder="..."), fill=(255, 255, 255, 255), font=opt_font, anchor="lm")
        footer_y = 1465

    # Prominent High-Contrast Pill Badge for Call-To-Action right below the options
    pill_box = [(165, footer_y - 44), (915, footer_y + 44)]
    draw.rounded_rectangle(pill_box, radius=44, fill=card_bg, outline=accent, width=4)
    draw.text((540, footer_y + 2), "సరైన సమాధానాన్ని కామెంట్ చేయండి!", fill=accent, font=footer_font, anchor="mm")

    img.convert("RGB").save(output_path)
    return bg_provider


async def generate_voice(text, out_audio="voice.mp3"):
    communicate = edge_tts.Communicate(text, "te-IN-ShrutiNeural")
    await communicate.save(out_audio)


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

        # 1. AI analyzes question topic & chooses best design_style, colors, image_prompt, caption & hashtags
        meta = get_ai_metadata(question, opts)
        full_caption = meta["caption"] + "\n\n.\n.\n" + meta["hashtags"]

        # 2. Generate Topic-Adapted Dynamic Template + AI Background + PIL Telugu Typography
        bg_provider = create_quiz_image(question, opts, meta, "quiz_card.png")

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
                f"🎨 డిజైన్: {meta.get('design_style', 'royal_heritage')}\n"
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

        # 6. Update State
        new_idx = current_idx + 1
        with open(STATE_FILE, "w") as f:
            json.dump({"last_row": new_idx}, f, indent=2)

        remaining = total_rows - new_idx
        msg = (
            "✅ Quiz Times Reel అప్‌లోడ్ అయింది!\n"
            f"📌 ప్రశ్న నంబర్: {new_idx}/{total_rows}\n"
            f"🤖 క్యాప్షన్ & డిజైన్ AI: {meta.get('ai_provider', 'AI')}\n"
            f"🖼️ ఇమేజ్ AI: {bg_provider}\n"
            f"📍 పబ్లిష్ మోడ్: {applied_mode}\n"
            f"🎵 మ్యూజిక్ స్టైల్: {music_style_name}\n"
            f"🎨 AI ఎంచుకున్న డిజైన్: {meta.get('design_style', 'royal_heritage')}\n"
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
