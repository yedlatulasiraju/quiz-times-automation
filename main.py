import os
import json
import time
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
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
IG_ACCESS_TOKEN = os.getenv("IG_ACCESS_TOKEN")
IG_USER_ID = os.getenv("IG_USER_ID")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY")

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


def get_font(size, telugu=False):
    if telugu:
        # 1. Try downloading stylish Baloo Tammudu 2 Bold Telugu font
        font_file = "BalooTammudu2-Bold.ttf"
        if not os.path.exists(font_file):
            font_urls = [
                "https://github.com/google/fonts/raw/main/ofl/balootammudu2/BalooTammudu2%5Bwght%5D.ttf",
                "https://github.com/google/fonts/raw/main/ofl/ramabhadra/Ramabhadra-Regular.ttf"
            ]
            for url in font_urls:
                try:
                    res = requests.get(url, timeout=20)
                    if res.status_code == 200 and len(res.content) > 10000:
                        with open(font_file, "wb") as f:
                            f.write(res.content)
                        break
                except Exception as e:
                    print(f"Font download warning: {e}")

        if os.path.exists(font_file):
            try:
                font = ImageFont.truetype(font_file, size)
                # Set bold variation if variable font
                try:
                    font.set_variation_by_axes([700])
                except Exception:
                    pass
                return font
            except Exception as e:
                print(f"Custom font load warning: {e}")

        # 2. Fallback to system Telugu font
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


def generate_unique_bg_music(out_wav="bg_music.wav", duration_sec=35):
    """Generates a unique, pleasant, copyright-free quiz background melody using FluidSynth."""
    midi_path = "temp_tune.mid"
    sf2_candidates = [
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
        "/usr/share/sounds/sf2/default-GM.sf2",
        "/usr/share/soundfonts/FluidR3_GM.sf2"
    ]
    sf2_path = next((p for p in sf2_candidates if os.path.exists(p)), None)
    if not sf2_path:
        print("No SoundFont found, skipping background music generation.")
        return None

    # Different musical scales and instruments for variety on every reel
    scales = [
        [60, 62, 64, 67, 69, 72, 74, 76],  # C Major Pentatonic (Upbeat)
        [62, 64, 66, 69, 71, 74, 76, 78],  # D Major Pentatonic (Bright)
        [57, 60, 62, 64, 67, 69, 72, 74],  # A Minor Pentatonic (Thoughtful Quiz)
        [65, 67, 69, 72, 74, 77, 79, 81],  # F Major Pentatonic (Warm)
        [64, 67, 69, 71, 74, 76, 79, 81]   # E Minor Pentatonic (Suspenseful)
    ]
    instruments = [12, 11, 0, 4, 13, 108]  # Marimba, Vibraphone, Piano, Electric Piano, Xylophone, Kalimba
    scale = random.choice(scales)
    instrument = random.choice(instruments)
    step_ticks = random.choice([240, 300, 360])  # Controls tempo

    def var_len(val):
        buf = [val & 0x7F]
        while val >> 7:
            val >>= 7
            buf.append((val & 0x7F) | 0x80)
        return bytes(reversed(buf))

    events = bytearray()
    # Program change (select instrument on channel 0)
    events += b"\x00\xC0" + bytes([instrument])

    # Generate rhythmic pattern (8-note motif repeated with slight variations)
    motif = [random.choice(scale) for _ in range(8)]
    total_notes = int((duration_sec * 480) / step_ticks) + 10

    for i in range(total_notes):
        if i % 8 == 0 and i > 0:
            # Slightly vary one note in motif for natural feel
            idx = random.randint(0, 7)
            motif[idx] = random.choice(scale)

        note = motif[i % 8]
        vel = random.randint(52, 75) if i % 4 == 0 else random.randint(38, 55)
        # Note ON
        events += b"\x00\x90" + bytes([note, vel])
        # Note OFF after step_ticks
        events += var_len(step_ticks - 20) + b"\x80" + bytes([note, 0])
        events += b"\x14"

    events += b"\x00\xFF\x2F\x00"  # End of track

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, 480)
    track = b"MTrk" + struct.pack(">I", len(events)) + bytes(events)

    with open(midi_path, "wb") as f:
        f.write(header + track)

    try:
        subprocess.run(
            ["fluidsynth", "-ni", sf2_path, midi_path, "-F", out_wav, "-r", "44100"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return out_wav
    except Exception as e:
        print(f"FluidSynth music generation warning: {e}")
        return None


def get_ai_metadata(question, opts):
    prompt = f"""
    Analyze this Telugu MCQ question:
    Question: {question}
    Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

    Return ONLY a valid JSON object with these exact 4 keys:
    1. "category": The subject category in English (e.g., Science, Geography, History, Sports, GK).
    2. "image_prompt": A vivid, colorful 3D cartoon style vertical background illustration prompt in English related to the question topic, NO text in image.
    3. "caption": An engaging Instagram caption in Telugu encouraging users to comment their answer, with emojis.
    4. "hashtags": A string of 6 viral Telugu and English quiz hashtags related to the category (e.g., "#TeluguQuiz #QuizTime #GKTelugu ...").
    """

    # 1. Try Groq API First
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
                return json.loads(res.json()["choices"][0]["message"]["content"])
            else:
                print(f"Groq HTTP {res.status_code}: {res.text}")
        except Exception as e:
            print(f"Groq failed, switching to OpenRouter: {e}")

    # 2. Fallback to OpenRouter Free API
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
        raise Exception(f"OpenRouter failed ({res.status_code}): {res.text}")

    content = res.json()["choices"][0]["message"]["content"]
    content = content.replace("```json", "").replace("```", "").strip()
    return json.loads(content)


def generate_gradient_fallback(output_path="bg.jpg"):
    palettes = [
        ((30, 58, 138), (124, 58, 237)),    # Royal Blue to Purple
        ((15, 118, 110), (3, 105, 161)),    # Teal to Ocean Blue
        ((153, 27, 27), (180, 83, 9)),      # Crimson to Amber
        ((67, 56, 202), (190, 24, 93)),     # Indigo to Magenta
        ((6, 95, 70), (21, 128, 61)),       # Emerald Forest
        ((88, 28, 135), (30, 27, 75))       # Deep Galaxy Purple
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
    for _ in range(14):
        rx = random.randint(-100, 1080)
        ry = random.randint(-100, 1920)
        radius = random.randint(80, 260)
        odraw.ellipse([(rx - radius, ry - radius), (rx + radius, ry + radius)], fill=(255, 255, 255, 25))

    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img.save(output_path)


def download_background_image(image_prompt, output_path="bg.jpg"):
    encoded_prompt = requests.utils.quote(image_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1080&height=1920&nologo=true"

    for _ in range(2):
        try:
            bg_res = requests.get(url, timeout=30)
            if bg_res.status_code == 200 and len(bg_res.content) > 5000:
                with open(output_path, "wb") as f:
                    f.write(bg_res.content)
                Image.open(output_path).verify()
                return
            print(f"Background URL returned {bg_res.status_code}, retrying...")
        except Exception as e:
            print(f"Background fetch warning: {e}")
        time.sleep(2)

    print("Using dynamic gradient background fallback.")
    generate_gradient_fallback(output_path)


def create_quiz_image(question, opts, image_prompt, output_path="quiz_card.png"):
    download_background_image(image_prompt, "bg.jpg")

    img = Image.open("bg.jpg").convert("RGBA").resize((1080, 1920))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 95))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    title_font = get_font(70, telugu=False)
    label_font = get_font(48, telugu=False)
    q_font = get_font(52, telugu=True)
    opt_font = get_font(46, telugu=True)
    footer_font = get_font(42, telugu=False)

    # Top Header Banner (Adjusted for Reels top safe-zone)
    draw.rounded_rectangle(
        [(180, 170), (860, 295)],
        radius=35,
        fill=(255, 204, 0, 255),
        outline=(255, 255, 255, 255),
        width=6
    )
    draw.text((520, 232), "QUIZ TIME!", fill=(20, 20, 20, 255), font=title_font, anchor="mm")

    # Question Box (Shifted slightly left so right-side Reels icons don't overlap)
    wrapped_q = textwrap.fill(question, width=23)
    draw.rounded_rectangle(
        [(65, 360), (935, 730)],
        radius=40,
        fill=(255, 255, 255, 248),
        outline=(255, 100, 0, 255),
        width=8
    )
    draw.multiline_text((500, 545), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=16)

    # Options A, B, C, D (Safe-zone aligned: x=75 to x=915 so Like/Comment icons stay clear)
    colors = [(220, 38, 38), (22, 163, 74), (147, 51, 234), (234, 88, 12)]
    labels = ["A", "B", "C", "D"]
    y_start = 795

    for i in range(4):
        y1 = y_start + (i * 165)
        y2 = y1 + 130
        draw.rounded_rectangle(
            [(75, y1), (915, y2)],
            radius=65,
            fill=(255, 255, 255, 248),
            outline=colors[i],
            width=6
        )
        draw.ellipse([(90, y1 + 12), (196, y2 - 12)], fill=colors[i])
        draw.text((143, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=label_font, anchor="mm")
        opt_text = textwrap.shorten(str(opts[i]), width=25, placeholder="...")
        draw.text((225, (y1 + y2) // 2 + 4), opt_text, fill=(20, 20, 20), font=opt_font, anchor="lm")

    # Footer CTA (Moved higher to stay above bottom Reels caption/profile bar)
    draw.rounded_rectangle([(120, 1500), (880, 1615)], radius=35, fill=(250, 204, 21, 255))
    draw.text((500, 1557), "Comment your answer!", fill=(0, 0, 0, 255), font=footer_font, anchor="mm")

    img.convert("RGB").save(output_path)


async def generate_voice(text, out_audio="voice.mp3"):
    communicate = edge_tts.Communicate(text, "te-IN-ShrutiNeural")
    await communicate.save(out_audio)


def create_video(image_path="quiz_card.png", audio_path="voice.mp3", bg_music_path=None, video_path="final_reel.mp4"):
    if bg_music_path and os.path.exists(bg_music_path):
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", image_path,
            "-i", audio_path, "-stream_loop", "-1", "-i", bg_music_path,
            "-filter_complex", "[1:a]volume=1.6[a1];[2:a]volume=0.22[a2];[a1][a2]amix=inputs=2:duration=first[a]",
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


def upload_to_github_release(video_path="final_reel.mp4"):
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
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

    download_url = asset_res["browser_download_url"]
    time.sleep(5)
    return download_url, release_id, tag_name


def delete_github_release(release_id, tag_name):
    if not release_id or not tag_name:
        return
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}", headers=headers)
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{tag_name}", headers=headers)


def post_to_instagram(video_url, caption):
    base_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}"

    container_res = requests.post(
        f"{base_url}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": IG_ACCESS_TOKEN
        }
    ).json()

    if "id" not in container_res:
        raise Exception(f"Container creation failed: {container_res}")

    creation_id = container_res["id"]

    for _ in range(18):
        time.sleep(10)
        status_res = requests.get(
            f"https://graph.facebook.com/v21.0/{creation_id}",
            params={"fields": "status_code,status", "access_token": IG_ACCESS_TOKEN}
        ).json()
        status = status_res.get("status_code")
        if status == "FINISHED":
            break
        elif status == "ERROR":
            raise Exception(f"Instagram video processing error: {status_res}")

    pub_res = requests.post(
        f"{base_url}/media_publish",
        data={"creation_id": creation_id, "access_token": IG_ACCESS_TOKEN}
    ).json()

    if "id" not in pub_res:
        raise Exception(f"Publish failed: {pub_res}")


def main():
    try:
        with open(STATE_FILE, "r") as f:
            state = json.load(f)

        df = pd.read_excel(EXCEL_FILE)
        df.columns = df.columns.str.strip()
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

        # 1. Get AI Category, Image Prompt, Caption & Hashtags
        meta = get_ai_metadata(question, opts)
        full_caption = meta["caption"] + "\n\n.\n.\n" + meta["hashtags"]

        # 2. Generate Dynamic Image with Stylish Telugu Font & Safe-Zone Alignment
        create_quiz_image(question, opts, meta["image_prompt"])

        # 3. Generate Telugu Voice (Without "Quiz Time!" intro) & Unique BG Music
        voice_text = (
            f"{question}. "
            f"ఆప్షన్ ఏ: {opts[0]}. "
            f"ఆప్షన్ బి: {opts[1]}. "
            f"ఆప్షన్ సి: {opts[2]}. "
            f"ఆప్షన్ డి: {opts[3]}. "
            f"మీ సమాధానాన్ని కామెంట్ చేయండి!"
        )
        asyncio.run(generate_voice(voice_text))
        bg_music_path = generate_unique_bg_music()
        create_video(bg_music_path=bg_music_path)

        # 4. Upload Video to Public GitHub Release & Post to Instagram
        video_url, release_id, tag_name = upload_to_github_release()
        try:
            post_to_instagram(video_url, full_caption)
        finally:
            delete_github_release(release_id, tag_name)

        # 5. Update State
        new_idx = current_idx + 1
        with open(STATE_FILE, "w") as f:
            json.dump({"last_row": new_idx}, f, indent=2)

        remaining = total_rows - new_idx
        msg = (
            "✅ Quiz Times పోస్ట్ విజయవంతంగా పబ్లిష్ అయింది!\n"
            f"📌 ప్రశ్న నంబర్: {new_idx}/{total_rows}\n"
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
