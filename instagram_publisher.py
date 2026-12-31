"""Posts finished clips as Instagram Reels through Meta's official API. No extra packages.
   python instagram_publisher.py connect     once, on your own PC: finds your three accounts and saves credentials/instagram.json
   python instagram_publisher.py check       are the logins still good?
   python instagram_publisher.py post output/x.mp4 --channel doomroast --caption "..."
Each account must be a professional (Creator or Business) account linked to its own Facebook Page: GITHUB_CLOUD_SETUP.md.
A post is public at once (Instagram's API has no "later"), so this file never decides to post: its callers check UPLOAD."""
import argparse, getpass, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
FILE = ROOT / "credentials/instagram.json"
API, BYTES = "https://graph.facebook.com/v27.0", "https://rupload.facebook.com/"
MOST_BITS = 24_000_000                  # Instagram takes video up to 25 Mbps
MAX_SECONDS = 58                        # nothing longer is posted

def send(url, data=None, headers=None, timeout=60):
    """The address can hold a secret, so no error text ever shows it."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers or {}), timeout=timeout) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as x:
        try: said = json.loads(x.read())["error"]; said = said.get("error_user_msg") or said.get("message")
        except (ValueError, KeyError, TypeError, AttributeError): said = "no reason given"
        raise RuntimeError(f"Instagram said {x.code}: {str(said)[:300]}") from None
    except (OSError, ValueError) as x: raise RuntimeError(f"Instagram did not answer ({type(x).__name__})") from None

def graph(path, token, data=None):
    return send(f"{API}/{path}", urllib.parse.urlencode(data).encode() if data else None, {"Authorization": f"OAuth {token}"})

def channels(): return {k: v for k, v in json.loads((ROOT / "config/channels.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}   # not branding.py: it needs numpy
def channel_for(kind): return next((name for name, c in channels().items() if kind in c["kinds"]), None)

def accounts(): return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
def account(channel): return accounts().get(channel)

def connect():
    print("You need, from developers.facebook.com (GITHUB_CLOUD_SETUP.md, Part 4):\n  the app's ID, its secret, and a user token from the Graph API Explorer.\nWhat you paste is not shown on screen.")
    app = input("App ID: ").strip(); secret = getpass.getpass("App secret: ").strip(); short = getpass.getpass("Token from the Graph API Explorer: ").strip()
    build(app, secret, short)

def build(app, secret, short):
    """Trades a user token for the lasting Page logins of our accounts and writes them to credentials/instagram.json. An account that is not found keeps its old entry. Returns the accounts that were found."""
    long = send(f"{API}/oauth/access_token?" + urllib.parse.urlencode({"grant_type": "fb_exchange_token", "client_id": app, "client_secret": secret, "fb_exchange_token": short}))["access_token"]
    pages = graph("me/accounts?fields=name,access_token,instagram_business_account%7Bid,username%7D&limit=100", long).get("data", [])
    wanted = {c["handle"].lstrip("@").lower(): name for name, c in channels().items()}; got = {}
    for page in pages:
        ig = page.get("instagram_business_account") or {}; name = wanted.get(str(ig.get("username", "")).lower())
        if name: got[name] = {"username": ig["username"], "ig_id": ig["id"], "token": page["access_token"]}      # a Page token from a long login does not run out
    if got:
        FILE.parent.mkdir(exist_ok=True); FILE.write_text(json.dumps({**accounts(), **got}, indent=1), encoding="utf-8")
        if os.name != "nt": os.chmod(FILE, 0o600)
    for user, name in wanted.items(): print(f"  @{user}: " + ("connected" if name in got else "NOT found (is it linked to a Page, and was that Page ticked when you made the token?)"))
    if got: print("Saved credentials/instagram.json. Keep it secret. To bring it to GitHub and Cloudflare: python tools/sync_instagram.py")
    return got

def check():
    if not accounts(): sys.exit("No Instagram login yet: run 'python instagram_publisher.py connect'.")
    for a in accounts().values():
        try: print(f"  @{graph(a['ig_id'] + '?fields=username', a['token'])['username']}: the login works")
        except RuntimeError as x: print(f"  @{a['username']}: {x}")

def ready_copy(video, folder):
    """Instagram's shape: index at the front, no edit lists, AAC 128k. The picture is only re-encoded when it is over the bit rate limit."""
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,bit_rate", "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["format"]
    if float(info["duration"]) > MAX_SECONDS + .05: raise RuntimeError(f"the video is longer than {MAX_SECONDS} seconds, so it was not posted")
    rate = int(info["bit_rate"])
    out = Path(folder) / "reel.mp4"
    picture = ["-c:v", "copy"] if rate <= MOST_BITS else ["-c:v", "libx264", "-preset", "medium", "-b:v", "18M", "-maxrate", "22M", "-bufsize", "36M", "-pix_fmt", "yuv420p"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), *picture, "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-use_editlist", "0", "-movflags", "+faststart", str(out)], check=True)
    return out

def post(video, caption, channel, wait=600, cover=None):
    """Uploads and publishes one Reel on the channel's account. cover: the frame for its cover, in milliseconds. Returns its id. RuntimeError says why not."""
    import notify; notify.stop_in_preview()
    a = account(channel)
    if not a: raise RuntimeError(f"no Instagram login for {channel}")
    token, me = a["token"], a["ig_id"]
    with tempfile.TemporaryDirectory() as d:
        data = ready_copy(video, d).read_bytes()
    box = graph(f"{me}/media", token, {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200], **({"thumb_offset": int(cover)} if cover is not None else {})})
    cid, to = box["id"], box.get("uri") or f"{BYTES}ig-api-upload/v27.0/{box['id']}"
    if not to.startswith(BYTES): raise RuntimeError("Instagram gave an upload address this program does not trust")
    send(to, data, {"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data))}, 600)
    end, missed, state = time.time() + wait, 0, "IN_PROGRESS"
    while True:
        try: state, missed = graph(f"{cid}?fields=status_code", token).get("status_code"), 0
        except RuntimeError:
            missed += 1
            if missed >= 5: raise
        if state == "FINISHED": break
        if state in ("ERROR", "EXPIRED") or time.time() > end: raise RuntimeError(f"Instagram could not process the video ({state})")
        time.sleep(10)
    return graph(f"{me}/media_publish", token, {"creation_id": cid})["id"]          # never retried: a second try could post twice

def post_once(video, caption, channel, key, history, cover=None, comment=None):
    """Posts unless `key` is already in the history. history: youtube_scheduler (it keeps the file both use). Returns "posted" or "already"."""
    if any(p["file"] == key and p["channel"] == channel for p in history.history().get("instagram", [])): return "already"
    import occasion; caption, comment = occasion.settle(caption), occasion.settle(comment)      # New Year lines only while they are true
    got = post(video, caption, channel, cover=cover)
    h = history.history(); h.setdefault("instagram", []).append({"file": key, "channel": channel, "id": got, "posted": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}); history.save(h)
    if comment:                                                            # the clip is public already, so a comment that fails changes nothing
        try: graph(f"{got}/comments", account(channel)["token"], {"message": comment[:300]})
        except RuntimeError: print("The first comment could not be posted (does the login have the permission instagram_manage_comments?)")
    return "posted"

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=["connect", "check", "post"]); ap.add_argument("file", nargs="?"); ap.add_argument("--channel", choices=["doomroast", "lumacue", "nearr"]); ap.add_argument("--caption", default=""); a = ap.parse_args()
    try:
        if a.do == "connect": connect()
        elif a.do == "check": check()
        else:
            if not (a.file and a.channel): sys.exit("Say which video and which --channel.")
            post(a.file, a.caption, "channel_" + a.channel); print("Posted: it is public now.")
    except RuntimeError as x: sys.exit(str(x))
