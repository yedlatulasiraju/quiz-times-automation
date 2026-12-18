import os
import json
import time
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


def get_ai_metadata(question, opts):
    prompt = f"""
    Analyze this MCQ question:
    Question: {question}
    Options: A) {opts[0]}, B) {opts[1]}, C) {opts[2]}, D) {opts[3]}

    Return ONLY a valid JSON object with these exact 4 keys:
    1. "category": The subject category (e.g., Science, Geography, History, Sports, GK).
    2. "image_prompt": A vivid, colorful 3D cartoon style vertical background illustration prompt related to the question topic, NO text in image.
    3. "caption": An engaging Instagram caption encouraging users to comment their answer, with emojis.
    4. "hashtags": A string of 6 viral and category-specific hashtags (e.g., "#QuizTime #GeographyQuiz ...").
    """

    # 1. Try Groq API First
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


def create_quiz_image(question, opts, image_prompt, output_path="quiz_card.png"):
    # Download dynamic AI background from Pollinations.ai
    encoded_prompt = requests.utils.quote(image_prompt)
    bg_url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1080&height=1920&nologo=true"
    bg_res = requests.get(bg_url, timeout=60)
    if bg_res.status_code != 200:
        raise Exception(f"Pollinations image generation failed: HTTP {bg_res.status_code}")

    with open("bg.jpg", "wb") as f:
        f.write(bg_res.content)

    img = Image.open("bg.jpg").convert("RGBA").resize((1080, 1920))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 110))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    # Load default system font on Ubuntu
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    title_font = ImageFont.truetype(font_path, 75)
    q_font = ImageFont.truetype(font_path, 52)
    opt_font = ImageFont.truetype(font_path, 44)
    footer_font = ImageFont.truetype(font_path, 48)

    # Top Header Banner
    draw.rounded_rectangle(
        [(190, 180), (890, 310)],
        radius=35,
        fill=(255, 204, 0, 255),
        outline=(255, 255, 255, 255),
        width=6
    )
    draw.text((540, 245), "QUIZ TIME!", fill=(20, 20, 20, 255), font=title_font, anchor="mm")

    # Question Box
    wrapped_q = textwrap.fill(question, width=28)
    draw.rounded_rectangle(
        [(80, 380), (1000, 760)],
        radius=40,
        fill=(255, 255, 255, 245),
        outline=(255, 100, 0, 255),
        width=8
    )
    draw.multiline_text((540, 570), wrapped_q, fill=(15, 23, 42, 255), font=q_font, anchor="mm", align="center", spacing=15)

    # Options A, B, C, D
    colors = [(220, 38, 38), (22, 163, 74), (147, 51, 234), (234, 88, 12)]
    labels = ["A", "B", "C", "D"]
    y_start = 830

    for i in range(4):
        y1 = y_start + (i * 175)
        y2 = y1 + 135
        # White pill box
        draw.rounded_rectangle(
            [(100, y1), (980, y2)],
            radius=65,
            fill=(255, 255, 255, 245),
            outline=colors[i],
            width=6
        )
        # Colored circle badge
        draw.ellipse([(115, y1 + 12), (225, y2 - 12)], fill=colors[i])
        draw.text((170, (y1 + y2) // 2), labels[i], fill=(255, 255, 255), font=q_font, anchor="mm")
        # Option text
        opt_text = textwrap.shorten(str(opts[i]), width=26, placeholder="...")
        draw.text((260, (y1 + y2) // 2), opt_text, fill=(20, 20, 20), font=opt_font, anchor="lm")

    # Footer CTA
    draw.rounded_rectangle([(160, 1590), (920, 1710)], radius=35, fill=(250, 204, 21, 255))
    draw.text((540, 1650), "Comment your answer!", fill=(0, 0, 0, 255), font=footer_font, anchor="mm")

    img.convert("RGB").save(output_path)


async def generate_voice(text, out_audio="voice.mp3"):
    communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
    await communicate.save(out_audio)


def create_video(image_path="quiz_card.png", audio_path="voice.mp3", video_path="final_reel.mp4"):
    # Create MP4 video matching voice duration (minimum 10s, maximum 25s) using FFmpeg
    if os.path.exists("bg_music.mp3"):
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", image_path,
            "-i", audio_path, "-stream_loop", "-1", "-i", "bg_music.mp3",
            "-filter_complex", "[1:a]volume=1.5[a1];[2:a]volume=0.2[a2];[a1][a2]amix=inputs=2:duration=first[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-shortest",
            "-pix_fmt", "yuv420p", "-r", "30", video_path
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", image_path, "-i", audio_path,
            "-c:v", "libx264", "-shortest", "-pix_fmt", "yuv420p", "-r", "30", video_path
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

    return asset_res["browser_download_url"], release_id, tag_name


def delete_github_release(release_id, tag_name):
    headers = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/{release_id}", headers=headers)
    requests.delete(f"https://api.github.com/repos/{GITHUB_REPOSITORY}/git/refs/tags/{tag_name}", headers=headers)


def post_to_instagram(video_url, caption):
    base_url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}"

    # Step 1: Create Media Container (Reels + Feed Grid)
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

    # Step 2: Wait for Instagram video processing
    for _ in range(18):
        time.sleep(10)
        status_res = requests.get(
            f"https://graph.facebook.com/v21.0/{creation_id}",
            params={"fields": "status_code", "access_token": IG_ACCESS_TOKEN}
        ).json()
        status = status_res.get("status_code")
        if status == "FINISHED":
            break
        elif status == "ERROR":
            raise Exception(f"Instagram video processing error: {status_res}")

    # Step 3: Publish Reel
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
        total_rows = len(df)
        current_idx = state.get("last_row", 0)

        # Alert if Excel questions are finished
        if current_idx >= total_rows:
            send_telegram("🛑 ఆటోమేషన్ ఆగిపోయింది: మీ Excel ఫైల్‌లోని అన్ని ప్రశ్నలు పూర్తయ్యాయి! దయచేసి కొత్త ప్రశ్నలు యాడ్ చేయండి.")
            return

        row = df.iloc[current_idx]
        question = str(row["Question"]).strip()
        opts = [
            str(row["OptionA"]).strip(),
            str(row["OptionB"]).strip(),
            str(row["OptionC"]).strip(),
            str(row["OptionD"]).strip()
        ]

        # 1. Get AI Category, Image Prompt, Caption & Hashtags
        meta = get_ai_metadata(question, opts)
        full_caption = f"{meta['caption']}\n\n.\n.\n{meta['hashtags']}"

        # 2. Generate Dynamic Image
        create_quiz_image(question, opts, meta["image_prompt"])

        # 3. Generate Voice & Video
        voice_text = (
            f"Quiz Time! {question}. "
            f"Option A: {opts[0]}. "
            f"Option B: {opts[1]}. "
            f"Option C: {opts[2]}. "
            f"Option D: {opts[3]}. "
            f"Comment your answer below!"
        )
        asyncio.run(generate_voice(voice_text))
        create_video()

        # 4. Upload to Temporary GitHub Release & Post to Instagram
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
            f"✅ Quiz Times పోస్ట్ విజయవంతంగా పబ్లిష్ అయింది!\n"
            f"📌 ప్రశ్న నంబర్: {new_idx}/{total_rows}\n"
            f"🏷️ కేటగిరీ: {meta['category']}\n"
            f"📊 మిగిలి ఉన్న ప్రశ్నలు: {remaining}"
        )

        if remaining <= 5:
            msg += f"\n\n⚠️ హెచ్చరిక: Excel ఫైల్‌లో కేవలం {remaining} ప్రశ్నలు మాత్రమే మిగిలి ఉన్నాయి! త్వరగా కొత్తవి యాడ్ చేయండి."

        send_telegram(msg)

    except Exception as e:
        send_telegram(f"❌ Quiz Times ఆటోమేషన్ ఎర్రర్:\n{str(e)}")
        raise e


if __name__ == "__main__":
    main()
