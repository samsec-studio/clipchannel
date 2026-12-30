"""Approve from your phone. A held clip waits, encrypted, in the repository's cloud-drop release; notify.hold() puts it there.
This reads the taps on its Telegram button (telegram_approvals.yml, every 15 minutes), schedules the tapped clip on YouTube and removes it.
It also posts on Instagram when that login is set up; TikTok is posted by hand. Nothing is uploaded unless the repository variable UPLOAD is true.
Build logs are public: nothing here prints a title, a link or a name."""
import json, os, re, subprocess, sys, tarfile, tempfile, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, notify, youtube_scheduler as yts
KEEP_DAYS = 14                                             # a clip nobody approved is removed after this

def api(method, **body):
    url = f"https://api.telegram.org/bot{notify.setting('TELEGRAM_BOT_TOKEN')}/{method}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=60) as r: return json.loads(r.read()).get("result")
    except Exception as x: print(f"Telegram: {method} did not work ({type(x).__name__})"); return None      # the address holds the token

def fetch(vid, folder):
    notify.gh("download", notify.RELEASE, "--pattern", f"pending_{vid}.enc", "--dir", str(folder))
    notify.crypt(folder / f"pending_{vid}.enc", folder / "clip.tar", decrypt=True)
    with tarfile.open(folder / "clip.tar") as t:                                              # only these two names are ever read
        (folder / "video.mp4").write_bytes(t.extractfile("video.mp4").read()); meta = json.loads(t.extractfile("meta.json").read())
    return folder / "video.mp4", meta

def remove(name):
    try: notify.gh("delete-asset", notify.RELEASE, name, "--yes")
    except (subprocess.CalledProcessError, OSError): print("a waiting clip could not be removed")

def approve(vid, message):
    """What happened: "queued", or why not (the button then stays, to be tapped again)."""
    chat = message["chat"]["id"]
    def say(text): api("sendMessage", chat_id=chat, text=text, reply_to_message_id=message["message_id"])
    if os.environ.get("UPLOAD") != "true": say("Got your approval, but uploading is switched off. Set the repository variable UPLOAD to true, then tap again."); return "uploading is off"
    if not yts.TOKEN.exists(): say("No YouTube login for @nearr.couples yet (secrets YT_CLIENT_SECRETS and YT_TOKEN_NEARR). Add them, then tap again."); return "no login"
    done = any(v.get("file") == vid for v in yts.history()["videos"]); ig = bool(insta.account("channel_nearr"))           # never the same clip twice
    if not done or (ig and not any(p["file"] == vid for p in yts.history().get("instagram", []))):
        with tempfile.TemporaryDirectory() as d:
            try:
                video, meta = fetch(vid, Path(d))
                if not done: yts.upload(video, meta["title"], meta["description"], ["couples", "shorts"], at="next", niche="couples_meme", extra={"file": vid}); done = True
                if ig: insta.post_once(video, f"{meta['title']}\n\n{meta['description']}", "channel_nearr", vid, yts)
            except (subprocess.CalledProcessError, RuntimeError, OSError, KeyError, AttributeError, ValueError, tarfile.TarError) as x:
                why = f": {str(x)[:200]}" if isinstance(x, RuntimeError) else " (it may have expired)"
                say(("YouTube is queued, but Instagram did not post" + why + ". Tap again to retry Instagram.") if done else ("This one could not be queued" + why + ".")); return f"failed ({type(x).__name__})"
    where = "YouTube queued, Instagram posted: post TikTok by hand." if ig else "YouTube only: post TikTok and Instagram by hand."
    api("editMessageCaption", chat_id=chat, message_id=message["message_id"], caption=(f"✅ Approved & Queued for Publishing\n{where}\n\n" + message.get("caption", ""))[:1024])
    remove(f"pending_{vid}.enc"); return "queued"

def prune():
    try: assets = json.loads(notify.gh("view", notify.RELEASE, "--json", "assets"))["assets"]
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError): return
    old = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
    for a in assets:
        if a["name"].startswith("pending_") and datetime.fromisoformat(a["createdAt"].replace("Z", "+00:00")) < old: remove(a["name"])

def poll():
    if not notify.ready(): print("Telegram is not set up."); return 0
    only = {"allowed_updates": ["callback_query"], "timeout": 0}; taps = 0
    for u in api("getUpdates", **only) or []:
        api("getUpdates", offset=u["update_id"] + 1, limit=1, **only)                          # marked as read first: never acted on twice
        q = u.get("callback_query") or {}; m = re.fullmatch(r"approve:([0-9a-f]{16})", q.get("data", "")); message = q.get("message") or {}
        if not m or str(message.get("chat", {}).get("id")) != notify.setting("TELEGRAM_CHAT_ID"): continue      # only your own chat can approve
        api("answerCallbackQuery", callback_query_id=q["id"], text="Received")
        print(approve(m[1], message), flush=True); taps += 1
    prune(); print(f"{taps} approvals handled"); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(poll())
