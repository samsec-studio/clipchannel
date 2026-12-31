"""TikTok through Zernio (user, 2026-12-31): https://api.zernio.com/v2, "Authorization: Bearer <key>", read in docs.zernio.com the same day.
Everyday way: your tap puts a clip into tiktok/<channel>/ in the vault (tools/approvals.py) and the Worker clip-drip posts it in the next free slot.
This file holds what both share (which key and account belongs to which channel, the words) and posts one clip by hand:
  python tiktok_publisher.py --check                                       health of the three accounts; posts nothing
  python tiktok_publisher.py clip.mp4 --caption "..." --channel channel_doomroast     posts it now (refused while PREVIEW_ONLY is on)
Doomroast and Lumacue share ZERNIO_API_KEY, NEARR has ZERNIO_API_KEY_NEARR; the account ids are ZERNIO_TIKTOK_ID_<NAME>. tools/sync_zernio.py fills all five on GitHub and in the Worker.

LimeSocial is asleep: it is used only while the setting TIKTOK_FALLBACK is exactly "limesocial", and then instead of Zernio, never after it, so that no clip goes out twice. Its flow:
  1. upload the rendered winner to the private R2 vault under tiktok-queue/{channel}/
  2. make a short-lived presigned link to it (the bucket stays private)
  3. POST the post to LimeSocial

Keys live in GitHub secrets / .env, one per channel:
  LIMESOCIAL_KEY_DOOMROAST   LIMESOCIAL_KEY_LUMACUE   LIMESOCIAL_KEY_NEARR
A channel whose key is missing is SKIPPED (never an error). Any LimeSocial error is reported to Telegram.

From LimeSocial's own docs (doc.limesocial.io/docs/api-reference/post, read 2026-12-30): POST https://api.limesocial.io/v1/post,
header "Authorization: <key>" with nothing in front of the key (no "Bearer"), JSON body as below, answer 201.
"""
import argparse, hashlib, json, re, sys, time, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify
r2 = __import__("r2")                                           # tools/r2.py (tools is on sys.path)

KEY_ENV = {"channel_doomroast": "LIMESOCIAL_KEY_DOOMROAST", "channel_lumacue": "LIMESOCIAL_KEY_LUMACUE", "channel_nearr": "LIMESOCIAL_KEY_NEARR"}
CHANNELS = ROOT / "config/channels.json"
API = "https://api.limesocial.io/v1"
PRESIGN_SECONDS = 604800                                        # 7 days: the S3v4 maximum, enough for any scheduled slot
ZERNIO = "https://api.zernio.com/v2"
ZERNIO_ENV = {"channel_doomroast": ("ZERNIO_API_KEY", "ZERNIO_TIKTOK_ID_DOOMROAST"), "channel_lumacue": ("ZERNIO_API_KEY", "ZERNIO_TIKTOK_ID_LUMACUE"), "channel_nearr": ("ZERNIO_API_KEY_NEARR", "ZERNIO_TIKTOK_ID_NEARR")}
MOST_LETTERS = 2200                                             # TikTok's limit for the text of a video


class ZernioError(RuntimeError):
    """unsure: the post may exist already, so nobody may simply send it again under a new key."""
    def __init__(self, text, status=0, unsure=False): super().__init__(text); self.status, self.unsure = status, unsure


def fallback():
    return notify.setting("TIKTOK_FALLBACK").lower() == "limesocial"


def login(channel):
    """(key, account id) of exactly this channel at Zernio, or None. Never another channel's."""
    names = ZERNIO_ENV.get(channel); key, account = (notify.setting(n) for n in names) if names else ("", "")
    return (key, account) if key and re.fullmatch(r"[0-9a-f]{24}", account) else None


def ready(channel):
    """Whether the Worker posts this channel's clips on TikTok."""
    return bool(login(channel)) and not fallback()


def zernio(path, key, body=None, once=None):
    """One request to Zernio; the key never stands in a message. once: the Idempotency-Key, the same for every repeat of the same post."""
    head = {"Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "clip-engine", **({"Content-Type": "application/json"} if body else {}), **({"Idempotency-Key": once} if once else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{ZERNIO}/{path}", data=json.dumps(body).encode() if body else None, method="POST" if body else "GET", headers=head), timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as x:
        try: e = json.loads(x.read()).get("error") or {}
        except (ValueError, AttributeError, OSError): e = {}
        raise ZernioError(f"Zernio said {x.code} {e.get('code', '')}: {str(e.get('message', 'no reason given'))[:200]}".replace(key, "***"), x.code, x.code >= 500 or e.get("code") in ("idempotency_conflict", "duplicate_content", "idempotency_key_reused")) from None
    except (OSError, ValueError) as x: raise ZernioError(f"Zernio did not answer ({type(x).__name__})", unsure=True) from None


def words(hook, caption):
    """TikTok's own first line, then everything that stands under the Instagram one (the take, whose footage, the song's credit)."""
    _, *rest = str(caption or "").split("\n\n")
    return "\n\n".join(x for x in ([hook, *rest] if hook else [str(caption or "")]) if x)[:MOST_LETTERS]


def post_body(account, caption, url, cover=0):
    """The request of a post that goes out now. The two consents are true because a clip only comes this far after the owner saw it in Telegram and tapped Approve. src/index.js of the Worker builds the same one."""
    options = {"privacyLevel": "PUBLIC_TO_EVERYONE", "allowComment": True, "allowDuet": True, "allowStitch": True, "videoCoverTimestampMs": int(cover or 0) or 1000, "contentPreviewConfirmed": True, "expressConsentGiven": True}
    if re.search(r"#ad\b", caption, re.I): options["commercialContentType"] = "brand_organic"      # our own apps: TikTok wants that said
    return {"content": caption[:MOST_LETTERS], "mediaItems": [{"type": "video", "url": url}], "platforms": [{"platform": "tiktok", "accountId": account, "platformOptions": options}], "publishNow": True}


def health():
    """{channel: (works, a few words)}. Reads only; no key and no id is shown."""
    out = {}
    for channel in ZERNIO_ENV:
        own = login(channel)
        if not own: out[channel] = (False, "no Zernio key or account id"); continue
        try: h = zernio(f"accounts/{own[1]}/health", own[0])
        except ZernioError as x: out[channel] = (False, str(x)); continue
        right = h.get("platform") == "tiktok" and str(h.get("username", "")).lstrip("@").lower() == handle(channel).lower()
        out[channel] = (True, f"@{handle(channel)} is {h.get('status')} and can post") if right and h.get("canPost") is True and not h.get("needsReconnect") else (False, f"the id belongs to @{h.get('username')}, not to @{handle(channel)}" if not right else f"@{handle(channel)} cannot post: {h.get('status')}" + (", connect it again in Zernio" if h.get("needsReconnect") else ""))
    return out


def post_now(video, caption, channel, cover=0):
    """One clip, by hand, straight to TikTok. Returns Zernio's id of the post. ZernioError says why not."""
    notify.stop_in_preview()
    own = login(channel)
    if not own: raise ZernioError(f"no Zernio key or account id for {channel}")
    if not r2.ready(): raise ZernioError("the vault is not set up, and Zernio collects the video there")
    video = Path(video); vid = hashlib.sha256(video.read_bytes()).hexdigest()[:16]; done = f"published/tiktok/{channel}/{vid}.json"
    if r2.exists(done): raise ZernioError("this clip was posted there before")
    obj = f"tiktok-queue/{channel}/{vid}.mp4"; r2.put(obj, video)
    got = zernio("posts", own[0], post_body(own[1], caption, r2.presign(obj, 21600), cover), f"hand-{channel}-{vid}")
    r2.put_json(done, {"id": vid, "post": got.get("id"), "posted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "features": {}}); return got.get("id")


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


def check_limesocial():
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
    if sys.argv[1:] == ["--check"]:
        if fallback(): sys.exit(check_limesocial())
        found = health(); [print(f"{c}: {said}") for c, (_, said) in found.items()]; sys.exit(not all(good for good, _ in found.values()))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--caption", required=True)
    ap.add_argument("--channel", required=True, choices=list(KEY_ENV))
    ap.add_argument("--at", help="only for LimeSocial: ISO-8601 UTC time, e.g. 2026-12-31T08:00:00Z")
    a = ap.parse_args()
    if fallback(): sys.exit("LimeSocial needs --at") if not a.at else print(schedule(a.video, a.caption, a.channel, a.at)); sys.exit()
    try: post_now(a.video, a.caption, a.channel); print("sent: TikTok shows it in a few minutes")
    except (ZernioError, r2.R2Error, notify.PreviewOnly) as x: sys.exit(f"not posted: {x}" + (" It may be on TikTok already: look at the account first." if getattr(x, "unsure", False) else ""))
