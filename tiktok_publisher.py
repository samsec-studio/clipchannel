"""Schedule a finished Short to TikTok through LimeSocial, one of three per-channel API keys.

Flow (only ever reached after YOU tap approve in Telegram):
  1. upload the rendered winner to the private R2 vault under tiktok-queue/{channel}/
  2. make a short-lived presigned link to it (the bucket stays private)
  3. POST the post to LimeSocial

Keys live in GitHub secrets / .env, one per channel:
  LIMESOCIAL_KEY_DOOMROAST   LIMESOCIAL_KEY_LUMACUE   LIMESOCIAL_KEY_NEARR
A channel whose key is missing is SKIPPED (never an error). Any LimeSocial error is reported to Telegram.

From LimeSocial's own docs (doc.limesocial.io/docs/api-reference/post, read 2026-12-30): POST https://api.limesocial.io/v1/post,
header "Authorization: <key>" with nothing in front of the key (no "Bearer"), JSON body as below, answer 201.
  python tiktok_publisher.py --check          asks each key which accounts it may post to; posts nothing
"""
import argparse, json, sys, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify
r2 = __import__("r2")                                           # tools/r2.py (tools is on sys.path)

KEY_ENV = {"channel_doomroast": "LIMESOCIAL_KEY_DOOMROAST", "channel_lumacue": "LIMESOCIAL_KEY_LUMACUE", "channel_nearr": "LIMESOCIAL_KEY_NEARR"}
CHANNELS = ROOT / "config/channels.json"
API = "https://api.limesocial.io/v1"
PRESIGN_SECONDS = 604800                                        # 7 days: the S3v4 maximum, enough for any scheduled slot


def handle(channel):
    """The TikTok username for a channel, from config/channels.json, without the leading @."""
    try:
        h = json.loads(CHANNELS.read_text(encoding="utf-8"))[channel]["handle"]
        return h.lstrip("@")
    except (OSError, ValueError, KeyError):
        return channel


def key_for(channel):
    return notify.setting(KEY_ENV.get(channel, ""))


def _request(path, key, body=None):
    return urllib.request.Request(f"{API}/{path}", data=json.dumps(body).encode() if body else None, method="POST" if body else "GET",
                                  headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "clip-engine", "Authorization": key})


def check():
    """Whether each key works and holds its channel's TikTok account. Posts nothing, prints no key."""
    for channel in KEY_ENV:
        key = key_for(channel)
        if not key: print(f"{channel}: no key"); continue
        try:
            with urllib.request.urlopen(_request("me", key), timeout=60) as r: found = json.loads(r.read()).get("accounts", [])
        except urllib.error.HTTPError as x: print(f"{channel}: the key was refused (HTTP {x.code})"); continue
        except (OSError, ValueError) as x: print(f"{channel}: no answer ({type(x).__name__})"); continue
        mine = [a for a in found if a.get("platform") == "tiktok" and a.get("username", "").lstrip("@").lower() == handle(channel).lower()]
        print(f"{channel}: " + ("ready" if mine and mine[0].get("can_post", True) else f"the key works, but @{handle(channel)} on TikTok is not connected in LimeSocial"))


def _post(body, key):
    """POST the JSON body to LimeSocial with the channel's key. Returns (ok, detail)."""
    req = _request("post", key, body)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return True, (r.read(300).decode("utf-8", "replace") or f"HTTP {r.status}")
    except urllib.error.HTTPError as x:
        return False, f"HTTP {x.code}: {x.read(300).decode('utf-8', 'replace')}"
    except OSError as x:
        return False, f"no connection: {x}"


def schedule(video, caption, channel, at_iso):
    """Upload the clip to R2 and schedule it on TikTok via LimeSocial. Returns a short status string.
    'skipped' when no key or R2 is off; 'scheduled' on success; 'error ...' otherwise (also sent to Telegram)."""
    if notify.preview_only(): return "skipped (PREVIEW_ONLY is on)"
    key = key_for(channel)
    if not key:
        return "skipped (no LimeSocial key for this channel)"
    if not r2.ready():
        return "skipped (R2 is not set up, so TikTok has no media link)"
    video = Path(video)
    obj = f"tiktok-queue/{channel}/{video.name}"
    try: r2.put(obj, video); url = r2.presign(obj, PRESIGN_SECONDS)
    except (r2.R2Error, OSError): return "error (could not upload to R2)"
    body = {"title": caption[:150], "mediaUrl": url,
            "accounts": [{"platform": "tiktok", "username": handle(channel)}],
            "scheduled_date": at_iso}
    ok, detail = _post(body, key)
    if ok:
        return "scheduled"
    notify.message(f"TikTok via LimeSocial did not accept {channel}'s post: {detail[:300]}")
    return f"error ({detail[:120]})"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if sys.argv[1:] == ["--check"]: sys.exit(check())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--caption", required=True)
    ap.add_argument("--channel", required=True, choices=list(KEY_ENV))
    ap.add_argument("--at", required=True, help="ISO-8601 UTC time, e.g. 2026-12-31T08:00:00Z")
    a = ap.parse_args()
    print(schedule(a.video, a.caption, a.channel, a.at))
