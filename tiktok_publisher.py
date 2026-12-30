"""Schedule a finished Short to TikTok through LimeSocial, one of three per-channel API keys.

Flow (only ever reached after YOU tap approve in Telegram):
  1. upload the rendered winner to the private R2 vault under tiktok-queue/{channel}/
  2. make a short-lived presigned link to it (the bucket stays private)
  3. POST the post to LimeSocial

Keys live in GitHub secrets / .env, one per channel:
  LIMESOCIAL_KEY_DOOMROAST   LIMESOCIAL_KEY_LUMACUE   LIMESOCIAL_KEY_NEARR
A channel whose key is missing is SKIPPED (never an error). Any LimeSocial error is reported to Telegram.

LimeSocial's exact endpoint and auth header are not public, so they are configurable and default to the
values given in the request. CONFIRM them against LimeSocial's own docs before the first live run:
  LIMESOCIAL_API_URL      (default https://limesocial.io)
  LIMESOCIAL_AUTH_HEADER  (default "Authorization"; value sent as "Bearer <key>")
"""
import argparse, json, sys, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify
r2 = __import__("r2")                                           # tools/r2.py (tools is on sys.path)

KEY_ENV = {"channel_doomroast": "LIMESOCIAL_KEY_DOOMROAST", "channel_lumacue": "LIMESOCIAL_KEY_LUMACUE", "channel_nearr": "LIMESOCIAL_KEY_NEARR"}
CHANNELS = ROOT / "config/channels.json"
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


def _endpoint():
    return (notify.setting("LIMESOCIAL_API_URL") or "https://limesocial.io").rstrip("/")


def _post(body, key):
    """POST the JSON body to LimeSocial with the channel's key. Returns (ok, detail)."""
    header = notify.setting("LIMESOCIAL_AUTH_HEADER") or "Authorization"
    value = f"Bearer {key}" if header.lower() == "authorization" else key
    req = urllib.request.Request(_endpoint(), data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json", header: value})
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
    key = key_for(channel)
    if not key:
        return "skipped (no LimeSocial key for this channel)"
    if not r2.configured():
        return "skipped (R2 is not set up, so TikTok has no media link)"
    video = Path(video)
    obj = f"tiktok-queue/{channel}/{video.name}"
    if not r2.upload(video, obj):
        return "error (could not upload to R2)"
    url = r2.presign(obj, PRESIGN_SECONDS)
    if not url:
        return "error (could not make a media link)"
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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--caption", required=True)
    ap.add_argument("--channel", required=True, choices=list(KEY_ENV))
    ap.add_argument("--at", required=True, help="ISO-8601 UTC time, e.g. 2026-12-31T08:00:00Z")
    a = ap.parse_args()
    print(schedule(a.video, a.caption, a.channel, a.at))
