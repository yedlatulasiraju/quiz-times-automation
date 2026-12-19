import os
import json
import time
import random
import asyncio
import textwrap
import subprocess
from datetime import datetime, timezone
import requests
import pandas as pd
import edge_tts
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# Environment Variables from GitHub Secrets
# ==========================================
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

EXCEL_FILE = "questions.xlsx"
STATE_FILE = "state.json"
WATERMARK_TEXT = "@quiz.time___"


def send_telegram(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message}, timeout=20)
    except Exception as e:
        print(f"Telegram Error: {e}")


def get_font(size, telugu=False, style_idx=0):
    if telugu:
        telugu_fonts = [
            "Baloo Tammudu 2",
            "Ramabhadra",
            "NTR",
            "Mallanna",
            "Mandali",
            "Noto Sans Telugu"
        ]
        chosen = telugu_fonts[style_idx % len(telugu_fonts)]
        try:
            out = subprocess.check_output(["fc-list", ":lang=te", "file"]).decode("utf-8").splitlines()
            for line in out:
                path = line.split(":")[0].strip()
                if chosen.replace(" ", "").lower() in path.replace(" ", "").lower() and path.endswith((".ttf", ".otf")):
                    return ImageFont.truetype(path, size)
            for line in out:
                path = line.split(":")[0].strip()
                if "Bold" in path and path.endswith((".ttf", ".otf")):
                    return ImageFont.truetype(path, size)
            if out:
                return ImageFont.truetype(out[0].split(":")[0].strip(), size)
        except Exception:
            pass
    default_font = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if os.path.exists(default_font):
        return ImageFont.truetype(default_font, size)
    return ImageFont.load_default()


# ==========================================
# 1. 3-Tier AI Caption, Category & Prompt
# ==========================================
def get_ai_metadata(question, opts):
    prompt = f"""
Analyze this Telugu MCQ question for an Instagram Quiz Reel:
Question: {question}
Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

Return ONLY a valid JSON object with these exact 4 keys:
1. "category": The subject category in English (e.g., Science, Geography, History, GK, Sports).
2. "image_prompt": A vivid, colorful vertical background illustration prompt in English matching the topic (no text inside image).
3. "caption": An engaging Instagram caption in Telugu with a strong hook, emojis, and call-to-action asking users to comment A, B, C, or D.
4. "hashtags": A string of 6 viral Telugu and English quiz hashtags relevant to the category.
"""
    # Tier 1: Google Gemini (gemini-2.5-flash)
    if GEMINI_API_KEY:
        try:
            gem_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
            res = requests.post(
                gem_url,
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json"}
                },
                timeout=30
            )
            if res.status_code == 200:
                text_out = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(text_out)
                data["ai_used"] = "Google Gemini"
                return data
        except Exception as e:
            print(f"Gemini failed, trying Groq: {e}")

    # Tier 2: Groq API
    if GROQ_API_KEY:
        try:
            res = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"}
                },
                timeout=30
            )
            if res.status_code == 200:
                data = json.loads(res.json()["choices"][0]["message"]["content"])
                data["ai_used"] = "Groq AI"
                return data
        except Exception as e:
            print(f"Groq failed, trying OpenRouter: {e}")

    # Tier 3: OpenRouter Free API
    if OPENROUTER_API_KEY:
        try:
            res = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "openrouter/free",
                    "messages": [{"role": "user", "content": prompt + " Respond ONLY with valid JSON."}]
                },
                timeout=45
            )
            if res.status_code == 200:
                content = res.json()["choices"][0]["message"]["content"]
                content = content.replace("```json", "").replace("```", "").strip()
                data = json.loads(content)
                data["ai_used"] = "OpenRouter AI"
                return data
        except Exception as e:
            print(f"OpenRouter failed: {e}")

    return {
        "category": "General Knowledge",
        "image_prompt": "Colorful vibrant 3D quiz game show studio background with glowing lights",
        "caption": "🧠 మీ మెదడుకు ఒక చిన్న పరీక్ష! 90% మంది దీనికి తప్పు సమాధానం చెబుతారు. సరైన ఆప్షన్ ఏదో కింద కామెంట్ చేయండి! 👇",
        "hashtags": "#TeluguQuiz #QuizTime #GKTelugu #BrainTeaser #DailyTrivia #TeluguFacts",
        "ai_used": "Fallback Template"
    }


# ==========================================
# 2. 4-Tier Dynamic Background Generator
# ==========================================
def generate_background_image(base_prompt, idx, bg_path="bg.jpg"):
    art_styles = [
        "3D Pixar cartoon style",
        "vibrant watercolor illustration",
        "cute claymation 3D art",
        "colorful pop-art illustration",
        "paper cut origami 3D art",
        "Studio Ghibli anime scenery",
        "low-poly geometric 3D art",
        "neon cyberpunk digital art",
        "storybook hand-painted illustration",
        "isometric 3D miniature world"
    ]
    chosen_style = art_styles[(idx * 3) % len(art_styles)]
    full_prompt = f"{base_prompt}, {chosen_style}, no text, no letters, vertical 9:16"

    # Tier 1: Pollinations.ai
    try:
        encoded = requests.utils.quote(full_prompt)
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&nologo=true&seed={idx + 100}"
        res = requests.get(url, timeout=45)
        if res.status_code == 200 and len(res.content) > 5000:
            with open(bg_path, "wb") as f:
                f.write(res.content)
            return f"Pollinations ({chosen_style})"
    except Exception as e:
        print(f"Pollinations failed: {e}")

    # Tier 2: Cloudflare Workers AI
    if CF_ACCOUNT_ID and CF_API_TOKEN:
        try:
            cf_url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
            res = requests.post(
                cf_url,
                headers={"Authorization": f"Bearer {CF_API_TOKEN}"},
                json={"prompt": full_prompt},
                timeout=45
            )
            if res.status_code == 200:
                result = res.json()
                if "result" in result and "image" in result["result"]:
                    import base64
                    with open(bg_path, "wb") as f:
                        f.write(base64.b64decode(result["result"]["image"]))
                    return f"Cloudflare AI ({chosen_style})"
        except Exception as e:
            print(f"Cloudflare AI failed: {e}")

    # Tier 3: Hugging Face Inference API
    if HF_TOKEN:
        try:
            hf_url = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"
            res = requests.post(
                hf_url,
                headers={"Authorization": f"Bearer {HF_TOKEN}"},
                json={"inputs": full_prompt},
                timeout=50
            )
            if res.status_code == 200 and len(res.content) > 5000:
                with open(bg_path, "wb") as f:
                    f.write(res.content)
                return f"HuggingFace AI ({chosen_style})"
        except Exception as e:
            print(f"HuggingFace failed: {e}")

    # Tier 4: Python Gradient & Geometric Fallback
    gradients = [
        [(20, 30, 80), (110, 40, 150)],
        [(15, 50, 90), (20, 130, 170)],
        [(70, 20, 90), (190, 60, 90)],
        [(25, 25, 60), (60, 90, 180)],
        [(90, 30, 40), (210, 110, 40)]
    ]
    c1, c2 = gradients[idx % len(gradients)]
    img = Image.new("RGB", (1080, 1920), c1)
    draw = ImageDraw.Draw(img)
    for y in range(1920):
        r = int(c1[0] + (c2[0] - c1[0]) * (y / 1920))
        g = int(c1[1] + (c2[1] - c1[1]) * (y / 1920))
        b = int(c1[2] + (c2[2] - c1[2]) * (y / 1920))
        draw.line([(0, y), (1080, y)], fill=(r, g, b))
    for _ in range(18):
        cx, cy = random.randint(0, 1080), random.randint(0, 1920)
        rad = random.randint(60, 220)
        draw.ellipse([(cx - rad, cy - rad), (cx + rad, cy + rad)], outline=(255, 255, 255), width=3)
    img.save(bg_path)
    return "Python Dynamic Gradient"


# ==========================================
# 3. Transparent Quiz Overlay Card (For Zoom BG)
# ==========================================
def create_quiz_overlay(question, opts, idx, overlay_path="quiz_overlay.png"):
    canvas = Image.new("RGBA", (1080, 1920), (0, 0, 0, 95))
    draw = ImageDraw.Draw(canvas)

    title_font = get_font(64, telugu=False)
    label_font = get_font(44, telugu=False)
    q_font = get_font(46, telugu=True, style_idx=idx)
    opt_font = get_font(40, telugu=True, style_idx=idx)
    footer_font = get_font(40, telugu=False)
    wm_font = get_font(32, telugu=False)

    # Non-Green Color Palettes
    palettes = [
        [(220, 38, 38), (29, 78, 216), (126, 34, 206), (234, 88, 12)],
        [(190, 18, 60), (3, 105, 161), (109, 40, 217), (217, 119, 6)],
        [(185, 28, 28), (30, 64, 175), (147, 51, 234), (194, 65, 12)],
        [(225, 29, 72), (37, 99, 235), (134, 25, 143), (245, 158, 11)]
    ]
    colors = palettes[idx % len(palettes)]
    labels = ["A", "B", "C", "D"]

    layout_type = idx % 3

    # Top Header Banner
    header_fill = (255, 204, 0, 255) if layout_type != 1 else (56, 189, 248, 255)
    draw.rounded_rectangle([(210, 170), (870, 285)], radius=35, fill=header_fill, outline=(255, 255, 255, 255), width=5)
    draw.text((540, 227), "QUIZ TIME!", fill=(15, 23, 42, 255), font=title_font, anchor="mm")

    # Page Watermark
    draw.text((540, 320), WATERMARK_TEXT, fill=(255, 255, 255, 220), font=wm_font, anchor="mm")

    # Question Box
    wrapped_q = textwrap.fill(question, width=26)
    q_bg = (255, 255, 255, 242) if layout_type != 2 else (15, 23, 42, 235)
    q_txt_color = (15, 23, 42, 255) if layout_type != 2 else (255, 255, 255, 255)
    q_border = (255, 140, 0, 255) if layout_type != 2 else (56, 189, 248, 255)

    draw.rounded_rectangle([(80, 360), (1000, 740)], radius=40, fill=q_bg, outline=q_border, width=7)
    draw.multiline_text((540, 550), wrapped_q, fill=q_txt_color, font=q_font, anchor="mm", align="center", spacing=14)

    # Options Layout (Safe Zone: left=85, right=930)
    if layout_type == 2:
        positions = [
            (85, 800, 495, 1020),
            (525, 800, 935, 1020),
            (85, 1055, 495, 1275),
            (525, 1055, 935, 1275)
        ]
        for i in range(4):
            x1, y1, x2, y2 = positions[i]
            draw.rounded_rectangle([(x1, y1), (x2, y2)], radius=35, fill=(255, 255, 255, 242), outline=colors[i], width=6)
            cx = (x1 + x2) // 2
            draw.ellipse([(cx - 34, y1 + 16), (cx + 34, y1 + 84)], fill=colors[i])
            draw.text((cx, y1 + 50), labels[i], fill=(255, 255, 255, 255), font=label_font, anchor="mm")
            opt_wrapped = textwrap.fill(str(opts[i]), width=14)
            draw.multiline_text((cx, y1 + 150), opt_wrapped, fill=(20, 20, 20, 255), font=opt_font, anchor="mm", align="center")
    else:
        y_start = 795
        for i in range(4):
            y1 = y_start + (i * 170)
            y2 = y1 + 135
            draw.rounded_rectangle([(95, y1), (925, y2)], radius=65, fill=(255, 255, 255, 245), outline=colors[i], width=6)
            draw.ellipse([(112, y1 + 14), (218, y2 - 14)], fill=colors[i])
            draw.text((165, (y1 + y2) // 2), labels[i], fill=(255, 255, 255, 255), font=label_font, anchor="mm")
            opt_text = textwrap.shorten(str(opts[i]), width=26, placeholder="...")
            draw.text((245, (y1 + y2) // 2), opt_text, fill=(20, 20, 20, 255), font=opt_font, anchor="lm")

    # Footer CTA
    draw.rounded_rectangle([(150, 1510), (930, 1615)], radius=35, fill=(255, 204, 0, 255), outline=(255, 255, 255, 255), width=4)
    draw.text((540, 1562), "Comment your answer!", fill=(15, 23, 42, 255), font=footer_font, anchor="mm")

    canvas.save(overlay_path)


# ==========================================
# 4. Unique Multi-Track Music & Clock Tick
# ==========================================
def generate_unique_bg_music(idx, midi_path="bg.mid", wav_path="bg_music.wav"):
    styles = [
        ("Upbeat Game Show", 132, 12, [60, 64, 67, 72, 71, 67, 64, 67]),
        ("Suspense Countdown", 118, 11, [57, 60, 64, 69, 68, 64, 60, 59]),
        ("Indian Classical Fusion", 124, 104, [60, 62, 65, 67, 70, 67, 65, 62]),
        ("Happy Acoustic Folk", 128, 24, [62, 66, 69, 74, 73, 69, 66, 69]),
        ("Future Synth Quiz", 136, 81, [55, 58, 62, 67, 65, 62, 58, 60]),
        ("Playful Music Box", 120, 10, [64, 67, 71, 76, 74, 71, 67, 69])
    ]
    style_name, bpm, instrument, scale = styles[idx % len(styles)]

    def varlen(val):
        buf = [val & 0x7F]
        val >>= 7
        while val:
            buf.append((val & 0x7F) | 0x80)
            val >>= 7
        return bytes(reversed(buf))

    tpq = 480
    tempo = int(60_000_000 / bpm)
    events = bytearray()
    events += b"\x00\xFF\x51\x03" + tempo.to_bytes(3, "big")
    events += bytes([0x00, 0xC0, instrument])

    for step in range(48):
        note = scale[(step + idx) % len(scale)]
        events += varlen(0) + bytes([0x90, note, 85])
        events += varlen(tpq // 2) + bytes([0x80, note, 0])

    events += b"\x00\xFF\x2F\x00"
    track = b"MTrk" + len(events).to_bytes(4, "big") + bytes(events)
    header = b"MThd\x00\x00\x00\x06\x00\x01\x00\x01" + tpq.to_bytes(2, "big")

    with open(midi_path, "wb") as f:
        f.write(header + track)

    sf2_candidates = [
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
        "/usr/share/sounds/sf2/TimGM6mb.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2"
    ]
    sf2 = next((p for p in sf2_candidates if os.path.exists(p)), None)
    if sf2:
        subprocess.run(
            ["fluidsynth", "-ni", "-g", "1.5", sf2, midi_path, "-F", wav_path, "-r", "44100"],
            check=False
        )
    return style_name


def generate_clock_tick_sound(tick_path="clock_tick.wav", duration=5.0):
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"aevalsrc='sin(2*PI*1100*t)*exp(-45*mod(t,1))*lt(mod(t,1),0.08)+sin(2*PI*800*t)*exp(-45*mod(t+0.5,1))*lt(mod(t+0.5,1),0.06)':s=44100:d={duration}",
        tick_path
    ]
    subprocess.run(cmd, check=False)


async def generate_voice(text, out_audio="voice.mp3"):
    communicate = edge_tts.Communicate(text, "te-IN-ShrutiNeural")
    await communicate.save(out_audio)


def get_audio_duration(audio_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", audio_path
    ]
    out = subprocess.check_output(cmd).decode("utf-8").strip()
    return float(out)


# ==========================================
# 5. TV Game-Show Video Renderer (Zoom + Countdown Bar + Clock Tick)
# ==========================================
def create_animated_video(
    bg_path="bg.jpg",
    overlay_path="quiz_overlay.png",
    voice_path="voice.mp3",
    music_path="bg_music.wav",
    tick_path="clock_tick.wav",
    video_path="final_reel.mp4"
):
    voice_dur = get_audio_duration(voice_path)
    countdown_dur = 5.0
    total_dur = round(voice_dur + countdown_dur, 2)
    fps = 30
    total_frames = int(total_dur * fps)

    generate_clock_tick_sound(tick_path, duration=countdown_dur)

    vf_filter = (
        f"[0:v]scale=2160:3840,zoompan=z='min(zoom+0.0005,1.18)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps={fps}[bg];"
        f"[bg][1:v]overlay=0:0[card];"
        f"[card]drawbox=x=140:y=1650:w=800:h=28:color=white@0.35:t=fill,"
        f"drawbox=x=140:y=1650:w='if(lt(t,{voice_dur}),800,max(0,800*(1-(t-{voice_dur})/{countdown_dur})))':h=28:color=0xFF3B30:t=fill[v]"
    )

    delay_ms = int(voice_dur * 1000)

    if os.path.exists(music_path):
        af_filter = (
            f"[2:a]volume=1.4[v_aud];"
            f"[3:a]volume=0.32[m_aud];"
            f"[4:a]adelay={delay_ms}|{delay_ms},volume=1.1[t_aud];"
            f"[v_aud][m_aud][t_aud]amix=inputs=3:duration=first:dropout_transition=2[a]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", bg_path,
            "-loop", "1", "-i", overlay_path,
            "-i", voice_path,
            "-stream_loop", "-1", "-i", music_path,
            "-i", tick_path,
            "-filter_complex", f"{vf_filter};{af_filter}",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-t", str(total_dur),
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-ar", "44100", "-ac", "2", "-movflags", "+faststart",
            video_path
        ]
    else:
        af_filter = (
            f"[2:a]volume=1.4[v_aud];"
            f"[3:a]adelay={delay_ms}|{delay_ms},volume=1.1[t_aud];"
            f"[v_aud][t_aud]amix=inputs=2:duration=first[a]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", bg_path,
            "-loop", "1", "-i", overlay_path,
            "-i", voice_path,
            "-i", tick_path,
            "-filter_complex", f"{vf_filter};{af_filter}",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-t", str(total_dur),
            "-pix_fmt", "yuv420p", "-r", str(fps),
            "-ar", "44100", "-ac", "2", "-movflags", "+faststart",
            video_path
        ]

    subprocess.run(cmd, check=True)


# ==========================================
# 6. GitHub Release Hosting & Instagram Trial Reel
# ==========================================
def upload_to_github_release(video_path="final_reel.mp4"):
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    tag_name = f"temp-reel-{int(time.time())}"
    rel_url = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"

    rel_res = requests.post(rel_url, headers=headers, json={"tag_name": tag_name, "name": tag_name}).json()
    if "id" not in rel_res:
        raise Exception(f"GitHub Release creation failed: {rel_res}")

    release_id = rel_res["id"]
    upload_url = rel_res["upload_url"].split("{")[0] + f"?name={video_path}"

    with open(video_path, "rb") as f:
        asset_res = requests.post(
            upload_url,
            headers={"Authorization": f"token {GITHUB_TOKEN}", "Content-Type": "video/mp4"},
            data=f.read()
        ).json()

    if "browser_download_url" not in asset_res:
        raise Exception(f"GitHub Release asset upload failed: {asset_res}")

    time.sleep(5)
    return asset_res["browser_download_url"], release_id, tag_name


def delete_github_release(release_id, tag_name):
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}", headers=headers)
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{tag_name}", headers=headers)


def get_telugu_location_id():
    cities = ["Hyderabad", "Vijayawada", "Visakhapatnam", "Warangal", "Tirupati", "Guntur"]
    city = random.choice(cities)
    try:
        res = requests.get(
            "https://graph.facebook.com/v21.0/pages/search",
            params={"q": city, "fields": "id,name,location", "access_token": IG_ACCESS_TOKEN},
            timeout=15
        ).json()
        if "data" in res and len(res["data"]) > 0:
            return res["data"][0]["id"], res["data"][0]["name"]
    except Exception:
        pass
    return None, None


def post_to_instagram(video_url, caption):
    base_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}"
    loc_id, loc_name = get_telugu_location_id()

    payloads = []
    if loc_id:
        payloads.append((
            f"Trial Reel + Location ({loc_name}) + Custom Audio",
            {
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "location_id": loc_id,
                "audio_name": "Quiz Times Telugu Challenge",
                "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
                "access_token": IG_ACCESS_TOKEN
            }
        ))
    payloads.append((
        "Trial Reel + Custom Audio",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "audio_name": "Quiz Times Telugu Challenge",
            "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
            "access_token": IG_ACCESS_TOKEN
        }
    ))
    payloads.append((
        "Trial Reel Standard",
        {
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "trial_params": json.dumps({"graduation_strategy": "SS_PERFORMANCE"}),
            "access_token": IG_ACCESS_TOKEN
        }
    ))

    container_id = None
    applied_mode = "Standard"
    last_err = None

    for mode_name, data_payload in payloads:
        res = requests.post(f"{base_url}/media", data=data_payload).json()
        if "id" in res:
            container_id = res["id"]
            applied_mode = mode_name
            break
        last_err = res

    if not container_id:
        raise Exception(f"Instagram container creation failed: {last_err}")

    for _ in range(20):
        time.sleep(10)
        status_res = requests.get(
            f"https://graph.facebook.com/v21.0/{container_id}",
            params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN}
        ).json()
        status = status_res.get("status_code")
        if status == "FINISHED":
            break
        elif status == "ERROR":
            raise Exception(f"Instagram video processing error: {status_res}")

    pub_res = requests.post(
        f"{base_url}/media_publish",
        data={"creation_id": container_id, "access_token": IG_ACCESS_TOKEN}
    ).json()

    if "id" not in pub_res:
        raise Exception(f"Publish failed: {pub_res}")

    return applied_mode


# ==========================================
# 7. 60-Day Instagram Token Expiry Alert
# ==========================================
def check_token_expiry(state):
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    token_start_str = state.get("token_start_date")

    if not token_start_str:
        state["token_start_date"] = today_str
        return state, ""

    try:
        start_dt = datetime.strptime(token_start_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        now_dt = datetime.now(timezone.utc)
        days_used = (now_dt - start_dt).days
        days_left = 60 - days_used

        if days_left <= 7:
            return state, (
                f"\n\n🔑 టోకెన్ ఎక్స్పైరీ అలర్ట్: మీ Instagram Access Token క్రియేట్ చేసి {days_used} రోజులు పూర్తయ్యాయి. "
                f"ఇంకా {max(0, days_left)} రోజుల్లో ఎక్స్పైర్ అవుతుంది! వెంటనే Meta Graph API Explorer లో రెన్యువల్ చేయండి."
            )
    except Exception:
        state["token_start_date"] = today_str

    return state, ""


# ==========================================
# 8. Main Automation Workflow
# ==========================================
def main():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)

        df = pd.read_excel(EXCEL_FILE)
        df.columns = df.columns.str.strip()
        total_rows = len(df)
        current_idx = state.get("last_row", 0)

        if current_idx >= total_rows:
            send_telegram("🛑 ఆటోమేషన్ ఆగిపోయింది: మీ Excel ఫైల్లోని అన్ని ప్రశ్నలు పూర్తయ్యాయి! దయచేసి కొత్త ప్రశ్నలు యాడ్ చేయండి.")
            return

        row = df.iloc[current_idx]
        question = str(row["Question"]).strip()
        opts = [
            str(row["A"]).strip(),
            str(row["B"]).strip(),
            str(row["C"]).strip(),
            str(row["D"]).strip()
        ]

        # 1. AI Metadata (Category, Image Prompt, Caption, Hashtags)
        meta = get_ai_metadata(question, opts)
        full_caption = f"{meta['caption']}\n\n.\n.\n{meta['hashtags']}"

        # 2. Generate Dynamic Background & Transparent Quiz Card
        bg_info = generate_background_image(meta["image_prompt"], current_idx)
        create_quiz_overlay(question, opts, current_idx)

        # 3. Generate Telugu Voiceover & Unique Background Music
        voice_text = (
            f"{question}. "
            f"ఆప్షన్ ఏ: {opts[0]}. "
            f"ఆప్షన్ బి: {opts[1]}. "
            f"ఆప్షన్ సి: {opts[2]}. "
            f"ఆప్షన్ డి: {opts[3]}. "
            f"మీ సమాధానాన్ని కామెంట్ చేయండి! మరిన్ని ఇలాంటి పోస్ట్ల కోసం మన పేజీని ఫాలో చేయండి మరియు మీ ఫ్రెండ్స్ కి షేర్ చేయండి!"
        )
        asyncio.run(generate_voice(voice_text))
        music_style = generate_unique_bg_music(current_idx)

        # 4. Create Animated TV Game-Show Reel (Slow Zoom + Countdown Bar + Clock Tick)
        create_animated_video()

        # 5. Upload via Temporary GitHub Release & Publish as Trial Reel
        video_url, release_id, tag_name = upload_to_github_release()
        try:
            post_mode = post_to_instagram(video_url, full_caption)
        finally:
            delete_github_release(release_id, tag_name)

        # 6. Update State & Check 60-Day Token Expiry
        new_idx = current_idx + 1
        state["last_row"] = new_idx
        state, token_warning = check_token_expiry(state)

        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

        remaining = total_rows - new_idx
        msg = (
            f"✅ Quiz Times TV-Style రీల్ విజయవంతంగా అప్లోడ్ అయింది!\n"
            f"📌 ప్రశ్న నంబర్: {new_idx}/{total_rows}\n"
            f"🏷️ కేటగిరీ: {meta.get('category', 'GK')}\n"
            f"🤖 క్యాప్షన్ AI: {meta.get('ai_used', 'AI')}\n"
            f"🎨 బ్యాక్గ్రౌండ్: {bg_info}\n"
            f"🎵 మ్యూజిక్ స్టైల్: {music_style} + Clock Tick\n"
            f"📲 మోడ్: {post_mode}\n"
            f"📊 మిగిలి ఉన్న ప్రశ్నలు: {remaining}"
        )

        if remaining <= 5:
            msg += f"\n\n⚠️ హెచ్చరిక: Excel ఫైల్లో కేవలం {remaining} ప్రశ్నలు మాత్రమే మిగిలి ఉన్నాయి! త్వరగా కొత్తవి యాడ్ చేయండి."

        if token_warning:
            msg += token_warning

        send_telegram(msg)

    except Exception as e:
        send_telegram(f"❌ Quiz Times ఆటోమేషన్ ఎర్రర్:\n{str(e)}")
        raise e


if __name__ == "__main__":
    main()
