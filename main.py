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
    AI స్వయంగా ప్రశ్నలోని అంశాన్ని (Topic) విశ్లేషించి, దానికి సరిపోయే పూర్తి గ్రాఫిక్ టెంప్లేట్ ఫ్రేమ్
    (ఖాళీ ప్రశ్న కార్డ్ + 4 ఖాళీ ఆప్షన్ బాక్సులు + చుట్టూ థీమ్ ఆర్ట్) కోసం ప్రాంప్ట్ రూపొందిస్తుంది.
    """
    prompt = f"""
    You are an expert Telugu Instagram Graphic Designer & Content Creator for "Quiz Times".
    Analyze this Telugu MCQ question:
    Question: {question}
    Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

    We are generating a full vertical 9:16 (1080x1920) blank graphic quiz template via AI image generation, and then our Python script will overlay the Telugu text transparently onto the blank card spaces without drawing any extra boxes.
    Design a bespoke, visually rich template theme tailored specifically to this question's topic (e.g., if about Andhra Pradesh history/culture: ornate golden heritage borders, Amaravati Stupa, temple gopuram, Kalamkari floral art, Kuchipudi silhouette; if about Space/Science: sleek glowing holographic sci-fi frame, planets, nebulae; if about Sports: dynamic stadium spotlight frame with athletic motifs; if about Geography/Nature: scenic mountains/rivers framing a frosted glass card; if about Literature/GK: ornate scroll or vibrant storybook frame).

    Return ONLY a valid JSON object with these exact 6 keys:
    1. "category": Subject category in English (e.g., History, Culture, Science, Geography, Sports, GK).
    2. "theme_name": A creative 2-3 word English name for the chosen visual design (e.g., "Andhra Heritage Gold", "Cosmic Hologram", "Royal Temple Scroll", "Stadium Neon Arena").
    3. "accent_hex": A bright, high-contrast hex color code for the footer call-to-action text that matches the theme (e.g., "#F5D061", "#38BDF8", "#FACC15", "#FB923C").
    4. "template_image_prompt": "Vertical 9:16 social media quiz graphic template design inspired by [specific topic elements]. Rich dark atmospheric background with detailed topic illustrations along the borders and corners. In the top center (around 10% height) is an ornate banner badge with 'QUIZ TIME' written in bold English. In the center (from 18% to 78% height) is a large, sleek, semi-transparent dark frosted glass card with decorative topic-matched borders: the upper part of the card is a clean empty dark area for the question text, and the lower part of the card contains 4 vertically stacked, uniform, empty dark rounded option bars with small decorative letter badges 'A.', 'B.', 'C.', 'D.' on the left of each bar. Keep the inside of the question area and the 4 option bars completely blank and dark so white text can be overlaid cleanly. Strictly NO other text, NO Telugu characters, NO random words."
    5. "caption": Write a highly engaging, catchy Instagram Reels caption in natural conversational Telugu (2-3 short lines). Start with an attention-grabbing hook/challenge, ask viewers to comment A, B, C, or D below and tag a smart friend. Use expressive emojis. Do NOT reveal the correct answer!
    6. "hashtags": A string of 6 viral Telugu and English quiz hashtags tailored to the category (3 Telugu hashtags + 3 English hashtags).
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
                    print(f"Metadata & Creative Template Prompt decided via Tier 1: Google Gemini ({g_model})")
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
                print("Metadata & Creative Template Prompt decided via Tier 2: Groq AI")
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
    print("Metadata & Creative Template Prompt decided via Tier 3: OpenRouter AI")
    return data


def hex_to_rgba(hex_str, alpha=255, fallback=(245, 208, 97, 255)):
    try:
        h = hex_str.lstrip("#")
        if len(h) == 6:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)
    except Exception:
        pass
    return fallback


def generate_gradient_template_fallback(output_path="bg.jpg"):
    """
    Pollinations, Cloudflare, HuggingFace అన్నీ విఫలమైనప్పుడు మాత్రమే ఈ స్థానిక హెరిటేజ్ టెంప్లేట్ తయారవుతుంది.
    """
    palettes = [
        ((24, 38, 52), (58, 24, 38)),
        ((18, 46, 56), (22, 28, 58)),
        ((48, 22, 34), (24, 36, 48)),
        ((28, 25, 58), (52, 24, 46))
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
    gold = (212, 175, 55, 255)
    gold_bright = (245, 208, 97, 255)

    # Top QUIZ TIME badge
    odraw.rounded_rectangle([(240, 145), (840, 265)], radius=55, fill=(20, 28, 38, 230), outline=gold, width=5)
    odraw.text((540, 205), "✦ QUIZ TIME ✦", fill=gold_bright, font=get_font(56, False), anchor="mm")

    # Main frosted card
    odraw.rounded_rectangle([(120, 325), (960, 1435)], radius=40, fill=(16, 24, 34, 215), outline=gold, width=5)
    odraw.rounded_rectangle([(134, 339), (946, 1421)], radius=30, outline=(212, 175, 55, 130), width=2)

    # 4 empty option slots matching the exact transparent text coordinates
    labels = ["A.", "B.", "C.", "D."]
    for i in range(4):
        y1 = 770 + (i * 155)
        y2 = y1 + 122
        odraw.rounded_rectangle([(175, y1), (905, y2)], radius=24, fill=(30, 42, 54, 225), outline=gold, width=3)
        odraw.rounded_rectangle([(195, y1 + 20), (285, y2 - 20)], radius=18, fill=gold_bright)
        odraw.text((240, (y1 + y2) // 2), labels[i], fill=(15, 20, 30, 255), font=get_font(40, False), anchor="mm")

    Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB").save(output_path)


def download_ai_template_image(template_prompt, output_path="bg.jpg"):
    """
    100% ఉచిత AI ఇమేజ్ ప్రొవైడర్ల (Pollinations -> Cloudflare Flux -> HuggingFace Flux) ద్వారా
    ప్రశ్న అంశానికి తగిన పూర్తి ఖాళీ టెంప్లేట్ డిజైన్‌ను జనరేట్ చేస్తుంది.
    """
    clean_prompt = template_prompt[:450]
    encoded_prompt = requests.utils.quote(clean_prompt)
    poll_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1080&height=1920&nologo=true"
    for _ in range(2):
        try:
            bg_res = requests.get(poll_url, timeout=30)
            if bg_res.status_code == 200 and len(bg_res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(bg_res.content)
                Image.open(output_path).verify()
                print("AI Creative Template generated via Tier 1: Pollinations.ai")
                return "Pollinations.ai (Full AI Template)"
        except Exception as e:
            print(f"Pollinations warning: {e}")
        time.sleep(2)

    if CF_ACCOUNT_ID and CF_API_TOKEN:
        try:
            cf_url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
            cf_res = requests.post(
                cf_url,
                headers={"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json"},
                json={"prompt": template_prompt, "num_steps": 4},
                timeout=45
            )
            if cf_res.status_code == 200:
                img_b64 = cf_res.json().get("result", {}).get("image")
                if img_b64:
                    with open(output_path, "wb") as f:
                        f.write(base64.b64decode(img_b64))
                    Image.open(output_path).verify()
                    print("AI Creative Template generated via Tier 2: Cloudflare Flux")
                    return "Cloudflare Flux (Full AI Template)"
        except Exception as e:
            print(f"Cloudflare Flux warning: {e}")

    if HF_TOKEN:
        try:
            hf_url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
            hf_res = requests.post(
                hf_url,
                headers={"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"},
                json={"inputs": template_prompt},
                timeout=45
            )
            if hf_res.status_code == 200 and len(hf_res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(hf_res.content)
                Image.open(output_path).verify()
                print("AI Creative Template generated via Tier 3: HuggingFace Flux")
                return "HuggingFace Flux (Full AI Template)"
        except Exception as e:
            print(f"HuggingFace Flux warning: {e}")

    generate_gradient_template_fallback(output_path)
    print("AI Template generated via Fallback: Local Heritage Template")
    return "Local Template Fallback"


def draw_text_with_shadow(draw, pos, text, font, fill=(255, 255, 255, 255), shadow=(0, 0, 0, 220), anchor="mm", align="center", spacing=16, is_multiline=False):
    x, y = pos
    # Soft drop shadow + subtle outline so Telugu text is crystal-clear over any AI artwork
    offsets = [(-2, 2), (2, 2), (0, 3), (-1, -1), (1, -1)]
    for ox, oy in offsets:
        if is_multiline:
            draw.multiline_text((x + ox, y + oy), text, fill=shadow, font=font, anchor=anchor, align=align, spacing=spacing)
        else:
            draw.text((x + ox, y + oy), text, fill=shadow, font=font, anchor=anchor)

    if is_multiline:
        draw.multiline_text((x, y), text, fill=fill, font=font, anchor=anchor, align=align, spacing=spacing)
    else:
        draw.text((x, y), text, fill=fill, font=font, anchor=anchor)


def create_quiz_image(question, opts, meta, output_path="quiz_card.png"):
    """
    AI గీసిన పూర్తి గ్రాఫిక్ టెంప్లేట్‌ను కప్పివేయకుండా (ఎటువంటి కొత్త బాక్సులు గీయకుండా),
    కేవలం పారదర్శకంగా (Transparent Text Only) తెలుగు ప్రశ్న మరియు ఆప్షన్లను ఖాళీ స్థలాలలో అచ్చువేస్తుంది.
    """
    template_prompt = meta.get(
        "template_image_prompt",
        "Vertical 9:16 ornate dark royal quiz template with golden borders, top QUIZ TIME header, large dark frosted center card with empty question space and 4 empty dark rounded option bars labeled A., B., C., D. Strictly no other text."
    )
    bg_provider = download_ai_template_image(template_prompt, "bg.jpg")

    img = Image.open("bg.jpg").convert("RGBA").resize((1080, 1920), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img)

    accent = hex_to_rgba(meta.get("accent_hex", "#F5D061"), 255, (245, 208, 97, 255))
    q_font = get_font(54, telugu=True)
    opt_font = get_font(44, telugu=True)
    footer_font = get_font(38, telugu=True)

    # 1. Transparent Telugu Question Text Overlay (Centered in the upper card zone)
    wrapped_q = textwrap.fill(question, width=21)
    draw_text_with_shadow(
        draw,
        (540, 560),
        wrapped_q,
        font=q_font,
        fill=(255, 255, 255, 255),
        shadow=(0, 0, 0, 235),
        anchor="mm",
        align="center",
        spacing=18,
        is_multiline=True
    )

    # 2. Transparent Telugu Options Text Overlay (Aligned inside the 4 AI-drawn option bars)
    for i in range(4):
        y1 = 770 + (i * 155)
        y2 = y1 + 122
        center_y = (y1 + y2) // 2 + 4
        opt_text = textwrap.shorten(str(opts[i]), width=23, placeholder="...")
        draw_text_with_shadow(
            draw,
            (315, center_y),
            opt_text,
            font=opt_font,
            fill=(255, 255, 255, 255),
            shadow=(0, 0, 0, 235),
            anchor="lm",
            is_multiline=False
        )

    # 3. Transparent Telugu Call-to-Action Footer (Right below the card, above Instagram UI)
    draw_text_with_shadow(
        draw,
        (540, 1510),
        "సరైన సమాధానాన్ని కామెంట్ చేయండి!",
        font=footer_font,
        fill=accent,
        shadow=(0, 0, 0, 240),
        anchor="mm",
        is_multiline=False
    )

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

        # 1. AI analyzes question topic & generates bespoke full graphic template prompt + caption
        meta = get_ai_metadata(question, opts)
        full_caption = meta["caption"] + "\n\n.\n.\n" + meta["hashtags"]

        # 2. Generate Full AI Creative Template + Transparent Telugu Text Overlay (No PIL Boxes)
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
                f"🎨 AI థీమ్: {meta.get('theme_name', 'Topic Custom Design')}\n"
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
            f"🤖 క్యాప్షన్ & థీమ్ AI: {meta.get('ai_provider', 'AI')}\n"
            f"🖼️ ఇమేజ్ AI: {bg_provider}\n"
            f"📍 పబ్లిష్ మోడ్: {applied_mode}\n"
            f"🎵 మ్యూజిక్ స్టైల్: {music_style_name}\n"
            f"🎨 AI థీమ్ డిజైన్: {meta.get('theme_name', 'Topic Custom Design')}\n"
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
