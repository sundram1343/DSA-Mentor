import yt_dlp
import csv
import json
import time
import os
from datetime import date
from groq import Groq
from dotenv import load_dotenv
load_dotenv()
client = Groq(api_key=os.getenv("API_KEY"))
DAILY_TOKEN_LIMIT = 200000  
USAGE_FILE = "groq_usage.json"
groq_headers = {}
daily_tokens_used = 0
remaining_rpd = None

def load_usage():
    global daily_tokens_used
    today = date.today().isoformat()
    if os.path.exists(USAGE_FILE):
        try:
            with open(USAGE_FILE, "r") as file:
                data = json.load(file)
            if data.get("date") == today:
                daily_tokens_used = data.get("tokens_used", 0)
                return
        except (json.JSONDecodeError, OSError):
            pass
    daily_tokens_used = 0
    save_usage()
def save_usage():
    data = {
        "date": date.today().isoformat(),
        "tokens_used": daily_tokens_used
    }
    with open(USAGE_FILE, "w") as file:
        json.dump(data, file, indent=4)

def update_headers(raw_response):
    global remaining_rpd
    groq_headers.update(dict(raw_response.headers))
    value = groq_headers.get("x-ratelimit-remaining-requests")
    if value is not None:
        remaining_rpd = int(value)
def update_token_usage(response):
    global daily_tokens_used
    if response.usage:
        daily_tokens_used += response.usage.total_tokens
        save_usage()
def generate_keywords(title):
    prompt = f"""
        Generate meaningful and relevant keywords
        for this educational YouTube video.
        Video Title: {title}
        Requirements:
        - Identify the main concepts.
        - Include technical terms.
        - Avoid generic keywords.
        - Do not generate unrelated keywords.
        - Return keywords as a JSON array.
    """
    try:
        raw_response = client.chat.completions.with_raw_response.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert in educational video classification. Return relevant keywords."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            temperature=0.3,
            max_completion_tokens=2048,
            reasoning_effort="medium",
            stream=False,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "video_keywords",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "keywords": {
                                "type": "array",
                                "items": {
                                    "type": "string"
                                }
                            }
                        },
                        "required": ["keywords"],
                        "additionalProperties": False
                    }
                }
            }
        )
        update_headers(raw_response)
        response = raw_response.parse()
        update_token_usage(response)
        result = response.choices[0].message.content
        if not result:
            print("Empty response received from Groq")
            return []
        data = json.loads(result)
        return data["keywords"]
    except Exception as e:
        print(f"Keyword generation failed for '{title}': {e}")
        return []
def refresh_limits():
    try:
        raw = client.chat.completions.with_raw_response.create(
            model="openai/gpt-oss-120b",
            messages=[
                {
                    "role": "user",
                    "content": "Reply OK"
                }
            ],
            max_completion_tokens=5
        )
        update_headers(raw)
        response = raw.parse()
        update_token_usage(response)
        print("Groq limits refreshed successfully!")
    except Exception as e:
        print("Unable to refresh Groq limits:", e)
def can_generate():
    remaining_tpd = DAILY_TOKEN_LIMIT - daily_tokens_used
    print("\n========== GROQ DAILY LIMITS ==========")
    print("Daily Token Limit:", DAILY_TOKEN_LIMIT)
    print("Tokens Used Today:", daily_tokens_used)
    print("Remaining TPD:", remaining_tpd)
    print("Remaining RPD:", remaining_rpd)
    print("=======================================\n")
    if ( remaining_tpd >= 4000 and remaining_rpd is not None and remaining_rpd >= 10 ):
        return True
    print("Daily quota insufficient!")
    return False
playlist_urls = [
    "https://www.youtube.com/playlist?list=PLfqMhTWNBTe137I_EPQd34TsgV6IO55pt",
    "https://www.youtube.com/playlist?list=PLDzeHZWIZsTryvtXdMr6rPh4IDexB5NIA",
    "https://www.youtube.com/playlist?list=PLgUwDviBIf0oF6QL8m22w1hIDC1vJ_BHz"
]
# 1. Apna College
# 2. Love Babbar
# 3. Striver
if DAILY_TOKEN_LIMIT <= 0:
    raise ValueError("Set your actual DAILY_TOKEN_LIMIT before running.")
load_usage()
refresh_limits()
ydl_opts = {
    "extract_flat": False,
    "quiet": True
}
with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    with open("Dsa_Video.csv","w",newline="",encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow([
            "Channel_id",
            "Channel_name",
            "Video_id",
            "Video_name",
            "Video_url",
            "Keywords"
        ])
        for i in range(len(playlist_urls)):
            url = playlist_urls[i]
            info = ydl.extract_info(url, download=False)
            videos = info.get("entries", [])
            Channel_id = i + 1
            for video in videos:
                try:
                    availability=video.get("availability")
                    if video is None or availability == "private":
                        print("Skipping private/unavailable video")
                        continue
                    while not can_generate():
                        print("Sleeping for 1 hour...")
                        time.sleep(3600)
                        refresh_limits()
                    keywords = generate_keywords(
                        video.get("title")
                    )
                    writer.writerow([
                        f"{Channel_id}",
                        f"{video.get('uploader', '')}",
                        f"{video.get('id', '')}",
                        f"{video.get('title', '')}",
                        f"{video.get('webpage_url') or video.get('url', '')}",
                        json.dumps(keywords)
                    ])
                    file.flush()
                    time.sleep(10)
                except Exception as e:
                    print("Skipping Video")
                    continue
            print(f"{Channel_id} is Done")
print("CSV file created successfully!")
