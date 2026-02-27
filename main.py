import requests
import hashlib
import time
import os
import re
import random
from collections import defaultdict
from dotenv import load_dotenv
from colorama import init, Fore, Style

init(autoreset=True)
load_dotenv()

LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
LASTFM_API_SECRET = os.getenv("LASTFM_API_SECRET")
LASTFM_USERNAME = os.getenv("LASTFM_USERNAME")
LASTFM_PASSWORD = os.getenv("LASTFM_PASSWORD")

LASTFM_API_URL = "https://ws.audioscrobbler.com/2.0/"

BANNER = f"""{Fore.CYAN}{Style.BRIGHT}
  ╔══════════════════════════════════════╗
  ║        Last.fm Scrobble Bot          ║
  ╚══════════════════════════════════════╝{Style.RESET_ALL}
"""


def info(msg):
    print(f"  {Fore.YELLOW}[*]{Style.RESET_ALL} {msg}")


def success(msg):
    print(f"  {Fore.GREEN}[+]{Style.RESET_ALL} {msg}")


def error(msg):
    print(f"  {Fore.RED}[!]{Style.RESET_ALL} {msg}")


def dim(msg):
    print(f"  {Style.DIM}{msg}{Style.RESET_ALL}")


def generate_api_sig(params, secret):
    sig_string = "".join(f"{k}{v}" for k, v in sorted(params.items()))
    sig_string += secret
    return hashlib.md5(sig_string.encode("utf-8")).hexdigest()


def get_lastfm_session():
    params = {
        "method": "auth.getMobileSession",
        "api_key": LASTFM_API_KEY,
        "username": LASTFM_USERNAME,
        "password": LASTFM_PASSWORD,
    }
    params["api_sig"] = generate_api_sig(params, LASTFM_API_SECRET)
    params["format"] = "json"

    r = requests.post(LASTFM_API_URL, data=params)
    data = r.json()

    if "session" in data:
        return data["session"]["key"]

    error(f"Last.fm auth failed: {data.get('message', data)}")
    return None


def resolve_spotify_track(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    r = requests.get(url, headers=headers)

    og_title = re.search(r'<meta property="og:title" content="(.+?)"', r.text)
    og_desc = re.search(r'<meta property="og:description" content="(.+?)"', r.text)

    if not og_title or not og_desc:
        error("Could not parse track info from Spotify page.")
        return None

    track_name = og_title.group(1)
    artist_name = og_desc.group(1).split(" \u00b7 ")[0]

    return {
        "artist": artist_name,
        "track": track_name,
        "album": "",
        "duration_s": 210,
    }


def search_track(query):
    r = requests.get(LASTFM_API_URL, params={
        "method": "track.search",
        "track": query,
        "api_key": LASTFM_API_KEY,
        "format": "json",
        "limit": 10,
    })
    results = r.json().get("results", {}).get("trackmatches", {}).get("track", [])
    if not results:
        error(f"No results for '{query}'.")
    return results


def get_last_scrobble_timestamp():
    r = requests.get(LASTFM_API_URL, params={
        "method": "user.getRecentTracks",
        "user": LASTFM_USERNAME,
        "api_key": LASTFM_API_KEY,
        "format": "json",
        "limit": 1,
    })
    data = r.json()
    tracks = data.get("recenttracks", {}).get("track", [])
    for t in tracks:
        uts = t.get("date", {}).get("uts")
        if uts:
            return int(uts)
    return 0


def build_scrobble_timeline(tracks, count, spread_days):
    now = int(time.time())
    max_past = now - (14 * 86400)
    window = spread_days * 86400
    earliest = now - window

    last_scrobble = get_last_scrobble_timestamp()
    if last_scrobble and last_scrobble >= earliest:
        earliest = last_scrobble + 31

    if earliest < max_past:
        earliest = max_past

    window = now - earliest

    if window < 60:
        error("No room for new scrobbles — try again later or use a shorter spread.")
        return []

    entries = []
    for _ in range(count):
        for t in tracks:
            entries.append({
                "artist": t["artist"],
                "track": t["track"],
                "album": t["album"],
                "duration_s": t["duration_s"],
            })

    if not entries:
        return []

    avg_gap = window / len(entries)
    ts = earliest

    for entry in entries:
        base = min(entry["duration_s"], avg_gap) if avg_gap > 0 else entry["duration_s"]
        jitter = random.randint(-15, 15)
        ts += max(int(base) + jitter, 30)
        if ts >= now:
            ts = now - 1
        entry["timestamp"] = ts

    days = defaultdict(list)
    for e in entries:
        days[e["timestamp"] // 86400].append(e)

    shuffled = []
    for day_key in sorted(days.keys()):
        group = days[day_key]
        random.shuffle(group)
        if len(group) > 1:
            t_min = min(x["timestamp"] for x in group)
            t_max = max(x["timestamp"] for x in group)
            step = max((t_max - t_min) // len(group), 30)
            for i, e in enumerate(group):
                e["timestamp"] = t_min + i * step + random.randint(0, 10)
        shuffled.extend(group)

    shuffled.sort(key=lambda x: x["timestamp"])
    return shuffled


def scrobble_batch(batch, session_key):
    params = {
        "method": "track.scrobble",
        "api_key": LASTFM_API_KEY,
        "sk": session_key,
    }

    for i, entry in enumerate(batch):
        params[f"artist[{i}]"] = entry["artist"]
        params[f"track[{i}]"] = entry["track"]
        params[f"timestamp[{i}]"] = str(entry["timestamp"])
        if entry.get("album"):
            params[f"album[{i}]"] = entry["album"]

    params["api_sig"] = generate_api_sig(params, LASTFM_API_SECRET)
    params["format"] = "json"

    return requests.post(LASTFM_API_URL, data=params).json()


def submit_scrobbles(timeline, session_key):
    total = len(timeline)
    submitted = 0
    max_retries = 5

    for i in range(0, total, 50):
        batch = timeline[i : i + 50]
        wait = 30

        for attempt in range(max_retries):
            result = scrobble_batch(batch, session_key)

            if "error" not in result:
                break

            msg = result.get("message", "")
            if "rate" in msg.lower():
                print(f"      {Fore.YELLOW}Rate limited — waiting {wait}s ({attempt + 1}/{max_retries}){Style.RESET_ALL}")
                time.sleep(wait)
                wait *= 2
            else:
                error(f"API error: {msg}")
                return submitted
        else:
            error("Max retries hit — try again later.")
            return submitted

        accepted = int(result.get("scrobbles", {}).get("@attr", {}).get("accepted", 0))
        ignored = int(result.get("scrobbles", {}).get("@attr", {}).get("ignored", 0))
        submitted += accepted

        batch_num = i // 50 + 1
        bar_pct = submitted / total
        bar_filled = int(bar_pct * 20)
        bar = f"{Fore.GREEN}{'█' * bar_filled}{Style.DIM}{'░' * (20 - bar_filled)}{Style.RESET_ALL}"
        print(f"      {bar}  {Fore.WHITE}Batch {batch_num}: {Fore.GREEN}{accepted} accepted{Style.RESET_ALL}, {Fore.RED}{ignored} ignored{Style.RESET_ALL}  ({submitted}/{total})")
        time.sleep(1)

    return submitted


def mode_spotify():
    url = input(f"  {Fore.CYAN}Spotify track URL:{Style.RESET_ALL} ").strip()
    track = resolve_spotify_track(url)
    if not track:
        return []
    return [track]


def mode_track_search():
    query = input(f"  {Fore.CYAN}Search for a track:{Style.RESET_ALL} ").strip()
    if not query:
        return []

    results = search_track(query)
    if not results:
        return []

    print()
    for i, r in enumerate(results, 1):
        print(f"      {Fore.WHITE}[{Fore.CYAN}{i:>2}{Fore.WHITE}]{Style.RESET_ALL} {r['artist']} {Style.DIM}\u2014{Style.RESET_ALL} {Fore.MAGENTA}{r['name']}{Style.RESET_ALL}")

    choice = input(f"\n  {Fore.CYAN}Pick a track (number):{Style.RESET_ALL} ").strip()
    if not choice.isdigit() or int(choice) < 1 or int(choice) > len(results):
        error("Invalid selection.")
        return []

    picked = results[int(choice) - 1]
    return [{
        "artist": picked["artist"],
        "track": picked["name"],
        "album": "",
        "duration_s": 210,
    }]


def main():
    print(BANNER)
    print(f"  {Fore.WHITE}[{Fore.CYAN}1{Fore.WHITE}]{Style.RESET_ALL} Spotify track URL")
    print(f"  {Fore.WHITE}[{Fore.CYAN}2{Fore.WHITE}]{Style.RESET_ALL} Search for a track\n")

    mode = input(f"  {Fore.CYAN}Pick a mode:{Style.RESET_ALL} ").strip()
    handler = {"1": mode_spotify, "2": mode_track_search}.get(mode)

    if not handler:
        error("Invalid mode.")
        return

    tracks = handler()
    if not tracks:
        error("No tracks to scrobble.")
        return

    print()
    success("Scrobbling:")
    for t in tracks:
        print(f"      {Fore.WHITE}{t['artist']} {Style.DIM}\u2014{Style.RESET_ALL} {Fore.MAGENTA}{t['track']}{Style.RESET_ALL}")

    print()
    count = int(input(f"  {Fore.CYAN}Scrobbles per track:{Style.RESET_ALL} ").strip())
    days_input = input(f"  {Fore.CYAN}Spread over how many days? [{Fore.WHITE}default: 7{Fore.CYAN}]:{Style.RESET_ALL} ").strip()
    spread = int(days_input) if days_input else 7

    print()
    info("Authenticating with Last.fm...")
    session_key = get_lastfm_session()
    if not session_key:
        return
    success("Session key acquired.\n")

    total = count * len(tracks)
    info(f"Building timeline: {Fore.WHITE}{total}{Style.RESET_ALL} scrobbles over {Fore.WHITE}{spread}{Style.RESET_ALL} day(s)...\n")
    timeline = build_scrobble_timeline(tracks, count, spread)

    submitted = submit_scrobbles(timeline, session_key)

    print()
    if submitted == total:
        success(f"Done \u2014 {Fore.GREEN}{submitted}/{total}{Style.RESET_ALL} scrobbles landed on Last.fm.")
    elif submitted > 0:
        info(f"Done \u2014 {Fore.YELLOW}{submitted}/{total}{Style.RESET_ALL} scrobbles landed on Last.fm.")
    else:
        error(f"Done \u2014 {Fore.RED}0/{total}{Style.RESET_ALL} scrobbles landed.")


if __name__ == "__main__":
    main()
