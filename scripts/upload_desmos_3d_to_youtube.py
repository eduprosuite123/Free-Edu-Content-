#!/usr/bin/env python3
"""
Official YouTube Uploader for Desmos 3D Masterclass Series
=========================================================
Publishes 1080p Desmos 3D Masterclass episodes with 100% SEO-optimized Metadata
(Title, Mathematical Description, High-Intent Search Tags, Category 27).
"""

import os
import sys
import json
from pathlib import Path
import requests

# Ensure console supports UTF-8
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT_DIR / "output"
DATA_DIR = ROOT_DIR / "data"

METADATA_FILE = DATA_DIR / "desmos_3d_active_metadata.json"
RECEIPT_FILE = DATA_DIR / "youtube_last_published_desmos_3d.json"

def get_valid_access_token():
    env_secret = os.environ.get("YOUTUBE_CLIENT_SECRETS")
    token_data = {}
    if env_secret:
        try:
            token_data = json.loads(env_secret)
        except Exception as e:
            print(f"[!] Warning parsing YOUTUBE_CLIENT_SECRETS: {e}")
            
    if not token_data:
        token_path = ROOT_DIR / "config" / "token.json"
        if token_path.exists():
            with open(token_path, "r", encoding="utf-8") as f:
                token_data = json.load(f)
                
    refresh_token = token_data.get("refresh_token") or os.environ.get("YOUTUBE_REFRESH_TOKEN")
    client_id = token_data.get("client_id") or os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = token_data.get("client_secret") or os.environ.get("YOUTUBE_CLIENT_SECRET")
    
    if not refresh_token:
        print("[ERROR] No refresh_token found in credentials.")
        sys.exit(1)
        
    url = "https://oauth2.googleapis.com/token"
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token"
    }
    
    resp = requests.post(url, data=payload, timeout=20)
    if resp.status_code == 200:
        access_token = resp.json().get("access_token")
        return access_token
    else:
        print(f"[ERROR] Failed to refresh OAuth token: {resp.status_code} - {resp.text}")
        sys.exit(1)

def upload_desmos_video(privacy_status: str = "public"):
    if not METADATA_FILE.exists():
        print(f"[ERROR] Metadata file not found at {METADATA_FILE}")
        sys.exit(1)
        
    with open(METADATA_FILE, "r", encoding="utf-8") as f:
        meta = json.load(f)
        
    video_path = Path(meta["file"])
    if not video_path.exists():
        print(f"[ERROR] Video file not found at {video_path}")
        sys.exit(1)
        
    title = meta["title"]
    description = meta["description"]
    tags = meta["tags"]
    
    file_size = video_path.stat().st_size
    print(f"\n================================================================================")
    print(f"PUBLISHING DESMOS 3D MASTERCLASS TO YOUTUBE")
    print(f"Video File: {video_path.name} ({file_size / 1024 / 1024:.2f} MB)")
    print(f"Title: {title}")
    print(f"Privacy Status: {privacy_status}")
    print(f"Category: 27 (Education)")
    print(f"Tags Count: {len(tags)}")
    print(f"================================================================================")
    
    access_token = get_valid_access_token()
    
    # Resumable session init
    init_url = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": str(file_size),
        "X-Upload-Content-Type": "video/mp4"
    }
    
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "27",
            "defaultLanguage": "en"
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False
        }
    }
    
    init_resp = requests.post(init_url, headers=headers, json=body, timeout=30)
    if init_resp.status_code != 200:
        print(f"[ERROR] Failed to start resumable upload: {init_resp.status_code} - {init_resp.text}")
        sys.exit(1)
        
    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        print("[ERROR] No upload Location header in response.")
        sys.exit(1)
        
    print("[+] Resumable session established. Uploading video binary data...")
    with open(video_path, "rb") as f:
        video_bytes = f.read()
        
    upload_headers = {
        "Content-Type": "video/mp4",
        "Content-Length": str(file_size)
    }
    
    up_resp = requests.put(upload_url, headers=upload_headers, data=video_bytes, timeout=180)
    if up_resp.status_code in (200, 201):
        res_data = up_resp.json()
        video_id = res_data.get("id")
        watch_url = f"https://youtu.be/{video_id}"

        # Generate and upload high-CTR 1280x720 custom thumbnail for Desmos 3D episode
        try:
            from PIL import Image, ImageDraw, ImageFont
            thumb_path = OUTPUT_DIR / f"thumb_desmos_3d_{video_id}.jpg"
            img = Image.new("RGB", (1280, 720), (9, 14, 26))
            draw = ImageDraw.Draw(img)
            try:
                f_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 72)
                f_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40)
            except Exception:
                f_big = ImageFont.load_default()
                f_badge = ImageFont.load_default()
            draw.rounded_rectangle([(50, 60), (540, 145)], radius=16, fill=(220, 38, 38), outline=(255, 255, 255), width=4)
            draw.text((295, 102), "DESMOS 3D HACK", font=f_badge, fill=(255, 255, 255), anchor="mm")
            short_t = title.split(":")[0][:18].upper()
            draw.text((640, 360), short_t, font=f_big, fill=(250, 204, 21), anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0))
            draw.rounded_rectangle([(50, 560), (620, 645)], radius=16, fill=(56, 189, 248), outline=(255, 255, 255), width=3)
            draw.text((335, 602), "PURE MATH VISUALIZED", font=f_badge, fill=(9, 14, 26), anchor="mm")
            img.save(str(thumb_path), quality=95)
            with open(thumb_path, "rb") as tf:
                t_resp = requests.post(
                    f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}&uploadType=media",
                    headers={"Authorization": f"Bearer {access_token}", "Content-Type": "image/jpeg"},
                    data=tf.read(),
                    timeout=30
                )
            print(f"[+] Custom Desmos 3D Thumbnail upload HTTP {t_resp.status_code}")
        except Exception as te:
            print(f"[WARN] Custom Desmos 3D Thumbnail skipped: {te}")
        print(f"\n================================================================================")
        print(f"🎉 [SUCCESS] DESMOS 3D MASTERCLASS IS LIVE ON YOUTUBE!")
        print(f"================================================================================")
        print(f"YouTube Video ID: {video_id}")
        print(f"Watch URL: {watch_url}")
        print(f"Studio Edit URL: https://studio.youtube.com/video/{video_id}/edit")
        print(f"================================================================================\n")
        
        receipt = {
            "episode_number": meta.get("episode_number"),
            "video_id": video_id,
            "url": watch_url,
            "title": title,
            "privacy": privacy_status,
            "file": video_path.name
        }
        with open(RECEIPT_FILE, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2)
            
        return receipt
    else:
        print(f"[ERROR] Upload failed with HTTP {up_resp.status_code}: {up_resp.text}")
        sys.exit(1)

if __name__ == "__main__":
    privacy = sys.argv[1] if len(sys.argv) > 1 else "public"
    upload_desmos_video(privacy)
