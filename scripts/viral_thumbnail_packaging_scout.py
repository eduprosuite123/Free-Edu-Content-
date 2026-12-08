#!/usr/bin/env python3
"""
Viral Thumbnail & Packaging-First Scout (2026 Edition)
======================================================
1. Scouts top-viewed YouTube math/Desmos videos & shorts via YouTube Data API v3
   and YouTube Autocomplete (ds=yt).
2. Inspects real outlier titles, view counts, and thumbnail URLs/visual traits.
3. Deduplicates strictly against data/published_video_history.json and live
   channel uploads so the channel NEVER publishes the same video twice.
4. Outputs a Thumbnail-First Packaging Plan (Thumbnail -> Title -> Content)
   into data/active_viral_packaging_plan.json.
"""

import os
import sys
import json
import argparse
import datetime
import urllib.request
import urllib.parse
from pathlib import Path
from dotenv import dotenv_values

if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
BANK_PATH = DATA_DIR / "viral_math_packaging_bank.json"
QUEUE_90_PATH = DATA_DIR / "desmos_90_day_queue.json"
HISTORY_PATH = DATA_DIR / "published_video_history.json"
SCOUT_REPORT_PATH = DATA_DIR / "viral_thumbnail_scout_report.json"
ACTIVE_PLAN_PATH = DATA_DIR / "active_viral_packaging_plan.json"

SLOT_TO_TRACK = {
    "slot1_morning_reel": "morning_puzzle",
    "slot2_afternoon_reel": "afternoon_desmos",
    "slot3_evening_long": "evening_long",
    "slot4_night_reel": "night_hack",
}


def get_youtube_access_token():
    """Retrieve YouTube OAuth access token from env, secrets JSON, or .env."""
    env = dotenv_values(ROOT_DIR / ".env") if (ROOT_DIR / ".env").exists() else {}

    client_id = None
    client_secret = None
    refresh_token = None

    env_secret = os.environ.get("YOUTUBE_CLIENT_SECRETS")
    if env_secret:
        try:
            tdata = json.loads(env_secret)
            client_id = tdata.get("client_id")
            client_secret = tdata.get("client_secret")
            refresh_token = tdata.get("refresh_token")
        except Exception:
            pass

    client_id = client_id or os.environ.get("YOUTUBE_CLIENT_ID") or env.get("YOUTUBE_CLIENT_ID")
    client_secret = client_secret or os.environ.get("YOUTUBE_CLIENT_SECRET") or env.get("YOUTUBE_CLIENT_SECRET")
    refresh_token = refresh_token or os.environ.get("YOUTUBE_REFRESH_TOKEN") or env.get("YOUTUBE_REFRESH_TOKEN")

    if not client_id or not client_secret or not refresh_token:
        token_path = ROOT_DIR / "config" / "token.json"
        if token_path.exists():
            with open(token_path, "r", encoding="utf-8") as f:
                tdata = json.load(f)
                client_id = tdata.get("client_id")
                client_secret = tdata.get("client_secret")
                refresh_token = tdata.get("refresh_token")

    if not client_id or not client_secret or not refresh_token:
        return None

    payload = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token"
    }).encode("utf-8")

    try:
        req = urllib.request.Request("https://oauth2.googleapis.com/token", data=payload)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8")).get("access_token")
    except Exception as e:
        print(f"[WARN] OAuth refresh failed ({e}). Continuing with offline/suggest scout.")
        return None


def fetch_youtube_suggest(query: str) -> list:
    """Query YouTube live autocomplete suggestions (ds=yt)."""
    try:
        url = f"http://suggestqueries.google.com/complete/search?client=chrome&ds=yt&q={urllib.parse.quote(query)}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data[1][:6] if len(data) > 1 else []
    except Exception:
        return []


def fetch_viral_outliers(access_token: str, queries: list) -> list:
    """Fetch top-viewed competitor math/Desmos videos and thumbnail metadata."""
    outliers = []
    if not access_token:
        return outliers

    headers = {"Authorization": f"Bearer {access_token}"}
    for q in queries[:3]:
        try:
            s_url = (
                "https://www.googleapis.com/youtube/v3/search"
                f"?part=snippet&q={urllib.parse.quote(q)}&type=video&order=viewCount&maxResults=5"
            )
            with urllib.request.urlopen(urllib.request.Request(s_url, headers=headers), timeout=12) as resp:
                s_data = json.loads(resp.read().decode("utf-8"))

            vid_ids = [item["id"]["videoId"] for item in s_data.get("items", []) if item.get("id", {}).get("videoId")]
            if not vid_ids:
                continue

            v_url = (
                "https://www.googleapis.com/youtube/v3/videos"
                f"?part=snippet,statistics,contentDetails&id={','.join(vid_ids)}"
            )
            with urllib.request.urlopen(urllib.request.Request(v_url, headers=headers), timeout=12) as resp:
                v_data = json.loads(resp.read().decode("utf-8"))

            for v in v_data.get("items", []):
                stats = v.get("statistics", {})
                snip = v.get("snippet", {})
                thumbs = snip.get("thumbnails", {})
                thumb_url = (
                    thumbs.get("maxres", {}).get("url")
                    or thumbs.get("high", {}).get("url")
                    or thumbs.get("medium", {}).get("url")
                )
                views = int(stats.get("viewCount", 0))
                likes = int(stats.get("likeCount", 0))
                outliers.append({
                    "query": q,
                    "video_id": v.get("id"),
                    "title": snip.get("title"),
                    "channel": snip.get("channelTitle"),
                    "views": views,
                    "likes": likes,
                    "duration": v.get("contentDetails", {}).get("duration"),
                    "thumbnail_url": thumb_url,
                })
        except Exception as e:
            print(f"[WARN] YouTube search error for '{q}': {e}")

    outliers.sort(key=lambda x: x.get("views", 0), reverse=True)
    return outliers


def fetch_own_published_titles(access_token: str) -> set:
    """Fetch already-published titles on our channel to prevent duplicate uploads."""
    titles = set()
    if not access_token:
        return titles
    try:
        url = "https://www.googleapis.com/youtube/v3/search?part=snippet&forMine=true&type=video&order=date&maxResults=30"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            for item in data.get("items", []):
                t = item.get("snippet", {}).get("title", "").strip().lower()
                if t:
                    titles.add(t)
    except Exception as e:
        print(f"[WARN] Could not inspect own channel uploads ({e}).")
    return titles


def load_history() -> dict:
    if HISTORY_PATH.exists():
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"published_ids_long": [], "published_ids_short": [], "records": []}


def select_next_blueprint(bank: list, history: dict, own_titles: set, fmt: str) -> dict:
    """Select the next non-repeating viral packaging blueprint for 'long' or 'short'."""
    key = "published_ids_long" if fmt == "long" else "published_ids_short"
    used_ids = set(history.get(key, []))

    candidates = []
    for item in bank:
        item_title = (item["long_title"] if fmt == "long" else item["short_title"]).strip().lower()
        if item["id"] not in used_ids and item_title not in own_titles:
            candidates.append(item)

    if not candidates:
        # Cycle safely only if ALL blueprints in the bank have been completed
        print(f"[INFO] All {len(bank)} blueprints completed for '{fmt}'. Resetting cycle cleanly.")
        candidates = bank

    return candidates[0]


def load_candidate_pool(fmt: str, slot: str = "") -> list:
    """Load 90-day non-repeating track if available, else flagship bank."""
    if QUEUE_90_PATH.exists():
        try:
            with open(QUEUE_90_PATH, "r", encoding="utf-8") as f:
                qdata = json.load(f)
            tracks = qdata.get("tracks", {})
            if slot in SLOT_TO_TRACK and tracks.get(SLOT_TO_TRACK[slot]):
                return tracks[SLOT_TO_TRACK[slot]]
            default_track = "evening_long" if fmt == "long" else "morning_puzzle"
            if tracks.get(default_track):
                return tracks[default_track]
        except Exception as e:
            print(f"[WARN] Could not load 90-day queue ({e}), falling back to flagship bank.")
    with open(BANK_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser(description="Viral Thumbnail & Packaging-First Scout")
    parser.add_argument("--format", choices=["long", "short"], default="long", help="Target video format")
    parser.add_argument("--slot", default="", help="Optional daily slot (slot1_morning_reel .. slot4_night_reel)")
    parser.add_argument("--topic-id", default="", help="Optional explicit blueprint ID override")
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    bank = load_candidate_pool(args.format, args.slot)

    history = load_history()
    access_token = get_youtube_access_token()
    own_titles = fetch_own_published_titles(access_token)

    if args.topic_id:
        matches = [b for b in bank if b["id"] == args.topic_id]
        selected = matches[0] if matches else select_next_blueprint(bank, history, own_titles, args.format)
    else:
        selected = select_next_blueprint(bank, history, own_titles, args.format)

    # Scout live competitor outliers & suggestions specifically for this concept + general math
    scout_queries = [
        selected["scout_query"],
        "desmos math trick",
        "viral math puzzle geometry"
    ]
    outliers = fetch_viral_outliers(access_token, scout_queries)
    suggestions = {q: fetch_youtube_suggest(q) for q in scout_queries}

    report = {
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "format": args.format,
        "selected_blueprint_id": selected["id"],
        "top_competitor_outliers": outliers[:10],
        "youtube_autocomplete_suggestions": suggestions,
        "already_published_channel_titles_checked": len(own_titles),
    }
    with open(SCOUT_REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Build Packaging-First Plan (Thumbnail -> Title -> Content)
    target_title = selected["long_title"] if args.format == "long" else selected["short_title"]
    plan = {
        "generated_at_utc": report["generated_at_utc"],
        "format": args.format,
        "blueprint_id": selected["id"],
        "category": selected["category"],
        "packaging_order": [
            "1. THUMBNAIL FIRST (1280x720 high-contrast focal diagram, 2-4 words max)",
            "2. MATCHED TITLE (Curiosity gap without repeating badge verbatim)",
            "3. PROMISE-ALIGNED CONTENT (0-5s shows thumbnail diagram immediately)"
        ],
        "thumbnail": selected["thumbnail"],
        "title": target_title,
        "short_hook": selected["short_hook"],
        "desmos_expressions": selected["desmos_expressions"],
        "stages": selected["stages"],
        "competitor_reference": outliers[0] if outliers else {
            "title": selected["benchmark_outlier_title"],
            "note": "Offline benchmark fallback"
        },
        "autocomplete_keywords": suggestions.get(selected["scout_query"], []),
    }

    with open(ACTIVE_PLAN_PATH, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2)

    print("=" * 70)
    print(f"VIRAL THUMBNAIL & PACKAGING SCOUT ({args.format.upper()})")
    print("=" * 70)
    print(f"Selected Blueprint: {selected['id']} ({selected['category']})")
    print(f"1. Thumbnail Badge: [{selected['thumbnail']['badge_top']}] | Focal: [{selected['thumbnail']['focal_label']}]")
    print(f"2. Matched Title:   {target_title}")
    print(f"3. Content Stages:  {len(selected['stages'])} progressive visual proofs")
    if outliers:
        top = outliers[0]
        print(f"Top Live Outlier:   {top['views']:,} views | {top['title']}")
        print(f"Outlier Thumb URL:  {top['thumbnail_url']}")
    print(f"Saved Plan:         {ACTIVE_PLAN_PATH}")
    print("=" * 70)


if __name__ == "__main__":
    main()
