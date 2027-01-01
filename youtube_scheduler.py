"""Uploads finished Shorts to YouTube and posts one comment after each goes public. Uses only the official YouTube API, no extra packages.
   python youtube_scheduler.py login                       once, on your own PC: opens the browser and saves credentials/token.json
   python youtube_scheduler.py login --channel doomroast   one login per channel: credentials/token_doomroast.json (also lumacue, nearr)
   python youtube_scheduler.py check                       is the login still good? (never opens a browser)
   python youtube_scheduler.py upload output/x.mp4 --title "..." [--description ".."] [--tags a,b] [--at next|2026-12-30T17:00] [--niche football] [--comment ["your own text"]]
   python youtube_scheduler.py comments                    post the waiting comments for videos that are public now
Without --at the video stays private. A comment can only be posted on a public video, so it waits in state/history.json until then."""
import argparse, http.server, json, os, secrets, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import notify, promo
CLIENT, TOKEN, HISTORY, CONFIG = ROOT / "credentials/client_secrets.json", ROOT / "credentials/token.json", ROOT / "state/history.json", ROOT / "config/auto.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl", "https://www.googleapis.com/auth/yt-analytics.readonly"]          # upload; read own videos and comment; how long people watched (tools/analytics_loop.py)
API = "https://www.googleapis.com"
MAX_SECONDS = 58                        # nothing longer is posted

def shorts_title(t):
    """At most 100 characters, #Shorts included."""
    t = " ".join(t.replace("<", "").replace(">", "").split())
    return t[:100] if "#shorts" in t.lower() else f"{t[:92].rstrip()} #Shorts"

def length(file):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(file)], capture_output=True, text=True, check=True).stdout)

def call(url, data=None, headers=None, method=None, timeout=60, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers or {}, method=method), timeout=timeout) as r: b = r.read(); return r.status, dict(r.headers), json.loads(b) if b[:1] in b"{[" and b else {}
        except urllib.error.HTTPError as x:
            t = x.read().decode("utf-8", "replace")
            if x.code == 308: return 308, dict(x.headers), {}
            if x.code < 500 or i == tries - 1:
                try: j = json.loads(t); e = j.get("error", {}); t = e.get("message") or t if isinstance(e, dict) else f"{e}: {j.get('error_description', '')}"
                except ValueError: pass
                raise RuntimeError(f"YouTube said {x.code}: {t[:300]}") from None
        except OSError as x:
            if i == tries - 1: raise RuntimeError(f"no connection: {x}") from None
        time.sleep(2 ** i * 2)

def history(): return json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {"videos": []}
def save(h): HISTORY.parent.mkdir(exist_ok=True); t = HISTORY.with_suffix(".tmp"); t.write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8"); t.replace(HISTORY)
def use(channel):
    """Work with one channel's own login file."""
    global TOKEN; TOKEN = ROOT / f"credentials/token_{channel}.json"
def client(): c = json.loads(CLIENT.read_text(encoding="utf-8")); return c.get("installed") or c.get("web") or c

def store(t):
    """Written beside the old file, then swapped in, so a stopped run cannot leave half a login."""
    TOKEN.parent.mkdir(exist_ok=True); new = TOKEN.with_suffix(".tmp.json"); new.write_text(json.dumps(t, indent=1), encoding="utf-8")
    if os.name != "nt": os.chmod(new, 0o600)
    new.replace(TOKEN)
def access():
    """A working access key. Refreshes and saves token.json by itself; never opens a browser."""
    if not TOKEN.exists(): raise RuntimeError(f"No credentials/{TOKEN.name}. Run 'python youtube_scheduler.py login' once on your own PC.")
    t = json.loads(TOKEN.read_text(encoding="utf-8")); exp = t.get("expiry")
    if t.get("token") and exp and datetime.fromisoformat(exp.replace("Z", "+00:00")).astimezone(timezone.utc) > datetime.now(timezone.utc) + timedelta(minutes=5): return t["token"]
    c = {**(client() if CLIENT.exists() else {}), **{k: t[k] for k in ("client_id", "client_secret") if t.get(k)}}
    if not (t.get("refresh_token") and c.get("client_id") and c.get("client_secret")): raise RuntimeError(f"{TOKEN.name} is not a complete login. Run 'python youtube_scheduler.py login' again and update the secret.")
    try: _, _, r = call(t.get("token_uri") or "https://oauth2.googleapis.com/token", urllib.parse.urlencode({"client_id": c["client_id"], "client_secret": c["client_secret"], "refresh_token": t["refresh_token"], "grant_type": "refresh_token"}).encode())
    except RuntimeError as x:
        if "invalid_grant" in str(x): raise RuntimeError("The YouTube login has expired or was removed. Run 'python youtube_scheduler.py login' on your PC and update the YT_TOKEN_JSON secret. If this happens every 7 days, your Google app is still in 'Testing': see GITHUB_CLOUD_SETUP.md.") from None
        raise
    if os.environ.get("GITHUB_ACTIONS"): print(f"::add-mask::{r['access_token']}", flush=True)
    t.update(token=r["access_token"], expiry=(datetime.now(timezone.utc) + timedelta(seconds=r.get("expires_in", 3600))).strftime("%Y-%m-%dT%H:%M:%SZ"), **({"refresh_token": r["refresh_token"]} if r.get("refresh_token") else {})); store(t); return t["token"]
def auth(): return {"Authorization": "Bearer " + access()}

def login():
    import base64, hashlib, webbrowser
    if not CLIENT.exists(): sys.exit("Put your Google client file at credentials/client_secrets.json first (steps are in GITHUB_CLOUD_SETUP.md).")
    c = client(); got = {}; state, verify = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(s):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(s.path).query)); ok = q.get("state") == state and "code" in q
            if q.get("state") == state: got.update(q)
            s.send_response(200 if ok else 400); s.send_header("Content-Type", "text/plain; charset=utf-8"); s.end_headers(); s.wfile.write(("Done. You can close this page." if ok else "Not finished.").encode())
        def log_message(s, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Page); srv.timeout = 5; back = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({"client_id": c["client_id"], "redirect_uri": back, "response_type": "code", "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent", "state": state, "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verify.encode()).digest()).rstrip(b"=").decode(), "code_challenge_method": "S256"})
    print("Opening your browser. If nothing opens, copy this link into it:\n" + url); webbrowser.open(url); end = time.time() + 300
    while not got and time.time() < end: srv.handle_request()
    if "code" not in got: sys.exit("Login was not finished" + (f": {got['error']}" if "error" in got else "."))
    _, _, r = call("https://oauth2.googleapis.com/token", urllib.parse.urlencode({"client_id": c["client_id"], "client_secret": c["client_secret"], "code": got["code"], "code_verifier": verify, "redirect_uri": back, "grant_type": "authorization_code"}).encode())
    if "refresh_token" not in r: sys.exit("Google did not give a lasting login. Try again.")
    store({"token": r["access_token"], "refresh_token": r["refresh_token"], "token_uri": "https://oauth2.googleapis.com/token", "client_id": c["client_id"], "client_secret": c["client_secret"], "scopes": SCOPES, "expiry": (datetime.now(timezone.utc) + timedelta(seconds=r.get("expires_in", 3600))).strftime("%Y-%m-%dT%H:%M:%SZ")}); print(f"Saved credentials/{TOKEN.name}. Keep it secret: it can post to your channel.")
    try:                                                              # picking the wrong channel on Google's page is easy
        _, _, me = call(API + "/youtube/v3/channels?part=snippet&mine=true", headers=auth()); n = me["items"][0]["snippet"]; print(f"This login posts to: {n['title']} {n.get('customUrl', '')}  <- if that is the wrong channel, run the login again")
    except (RuntimeError, KeyError, IndexError): print("The channel's name could not be read: check that this Google account has a YouTube channel.")

def uk(d):
    """UK clock for a UTC time: summer time runs from the last Sunday of March to the last Sunday of October, 01:00 UTC."""
    last = lambda m: (lambda x: x - timedelta(days=(x.weekday() + 1) % 7))(datetime(d.year, m, 31, 1, tzinfo=timezone.utc)); return d + timedelta(hours=1) if last(3) <= d < last(10) else d
def next_slot(h, now=None):
    """The next free posting time from config/auto.json (UK time), at least 30 minutes away."""
    now = now or datetime.now(timezone.utc); taken = {v.get("publish_at") for v in h["videos"]}; slots = json.loads(CONFIG.read_text(encoding="utf-8"))["post_times_uk"]
    for day in range(30):
        for s in sorted(slots):
            hh, mm = map(int, s.split(":")); base = (now + timedelta(days=day)).replace(hour=hh, minute=mm, second=0, microsecond=0); t = base - (uk(base) - base); z = t.strftime("%Y-%m-%dT%H:%M:%SZ")
            if t >= now + timedelta(minutes=30) and z not in taken: return z
    raise RuntimeError("No free posting time in the next 30 days.")

def localized(body, channel, own=None):
    """The request with a Spanish and a Portuguese title and description for Lumacue and NEARR (tools/localize.py), or as it was."""
    import localize
    try: L = localize.words(body["snippet"]["title"], body["snippet"]["description"], channel)
    except Exception as x: print(f"no translations this time ({type(x).__name__})"); L = {}      # no upload is lost because of them
    L = localize.titled(L, body["snippet"]["title"], body["snippet"]["description"], channel, own)
    return {**body, "snippet": {**body["snippet"], "defaultLanguage": "en"}, "localizations": L} if L else body
def plain_body(body): return {"snippet": {k: v for k, v in body["snippet"].items() if k != "defaultLanguage"}, "status": body["status"]}

def upload(file, title, description="", tags=(), at=None, niche="mixed", comment=None, extra=None, privacy="private", features=None):
    """at: None = private, 'next' = next free time, or a UK time. comment: True = from promo_comments.json, or your own text. Returns the history entry."""
    notify.stop_in_preview()
    file = Path(file); h = history(); size = file.stat().st_size; import mixer; description = mixer.with_credit(description, file)      # the song's credit
    if length(file) > MAX_SECONDS + .05: raise RuntimeError(f"the video is longer than {MAX_SECONDS} seconds, so it was not uploaded")
    when = next_slot(h) if at == "next" else None
    if at and not when: d = datetime.fromisoformat(at); d = d.astimezone(timezone.utc) if d.tzinfo else (lambda q: q - (uk(q) - q))(d.replace(tzinfo=timezone.utc)); when = d.strftime("%Y-%m-%dT%H:%M:%SZ")
    import occasion; live = datetime.fromisoformat(when.replace("Z", "+00:00")) if when else None; description = occasion.settle(description, live); comment = occasion.settle(comment, live) if isinstance(comment, str) else comment      # New Year lines only while they are true
    clean = lambda s: s.replace("<", "").replace(">", ""); own = comment if isinstance(comment, str) else None; text = promo.comment(niche, len(h["videos"]), own) if own or comment and notify.setting("PROMO_CTA_ENABLED").lower() == "true" else None      # no app offer while training
    body = {"snippet": {"title": shorts_title(title), "description": clean(description)[:4900], "tags": list(tags)[:30], "categoryId": "17" if niche.startswith("football") else "24"}, "status": {"privacyStatus": "private" if when else privacy, "selfDeclaredMadeForKids": False, **({"publishAt": when} if when else {})}}
    body = localized(body, (extra or {}).get("channel"), features)
    def start(b): return call(API + f"/upload/youtube/v3/videos?uploadType=resumable&part={','.join(b)}", json.dumps(b).encode(), {**auth(), "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})[1]
    try: hd = start(body)
    except RuntimeError as x:
        if "localizations" not in body or "said 400" not in str(x): raise
        print("YouTube did not take the translations: it goes up in English alone"); hd = start(plain_body(body))
    link = {k.lower(): v for k, v in hd.items()}["location"]; step = 8 * 1024 * 1024; pos = 0; r = {}; stuck = 0
    with open(file, "rb") as f:
        while not r.get("id"):
            f.seek(pos); b = f.read(step)
            try: code, hd, r = call(link, b, {"Content-Length": str(len(b)), "Content-Range": f"bytes {pos}-{pos + len(b) - 1}/{size}"}, "PUT", 300, 1); pos += len(b)
            except RuntimeError:
                stuck += 1
                if stuck > 5: raise
                time.sleep(5 * stuck); code, hd, r = call(link, b"", {"Content-Length": "0", "Content-Range": f"bytes */{size}"}, "PUT")          # ask how much arrived, then go on from there
                if code == 308: g = {k.lower(): v for k, v in hd.items()}.get("range"); pos = int(g.split("-")[1]) + 1 if g else 0
    v = {"youtube_id": r["id"], "title": body["snippet"]["title"], "niche": niche, "uploaded": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "publish_at": when, "comment": text, "comment_state": "waiting" if text else None, **(extra or {})}; h["videos"].append(v); save(h); written(v, features, privacy)
    print(("Uploaded" if os.environ.get("GITHUB_ACTIONS") else f"Uploaded https://youtu.be/{r['id']}") + (f", goes public {when} (UTC)" if when else ", private")); return v

def written(v, features, privacy):
    """Notes a video that people will see in the vault, for tools/analytics_loop.py. A failure here never spoils the upload."""
    import r2
    if not v.get("channel") or not (v["publish_at"] or privacy == "public") or not r2.ready(): return
    try:
        r2.put_json(f"published/youtube/{v['channel']}/{v['youtube_id']}.json", {"id": v["youtube_id"], "posted": v["publish_at"] or v["uploaded"], "features": features or {}, **{b: v[a] for a, b in (("file", "clip"), ("launch", "launch"), ("search", "search")) if v.get(a)}})
        # the short list the Worker looks at for replies and for the views of the first hour (cloudflare/drip-publisher/src/engage.js)
        live = f"state/live_youtube_{v['channel']}.json"; old = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r2.put_json(live, [q for q in r2.get_json(live) or [] if q["at"] > old and q["id"] != v["youtube_id"]] + [{"id": v["youtube_id"], "at": v["publish_at"] or v["uploaded"], "hook": str((features or {}).get("hook") or "")[:120]}])
    except (r2.R2Error, OSError) as x: print(f"the upload is done, but it could not be noted in the vault ({type(x).__name__})")

def shown(v): return "a video" if os.environ.get("GITHUB_ACTIONS") else v["youtube_id"]          # public build logs do not name videos
def comments(channel=None):
    """channel: only its videos. Post waiting comments on videos that are public now. Videos that are still private stay in the queue."""
    if notify.preview_only(): print("PREVIEW_ONLY is on: no comment is posted."); return 0
    import occasion; h = history(); wait = [v for v in h["videos"] if v.get("comment_state") == "waiting" and channel in (None, v.get("channel", "channel_nearr"))][-50:]; done = 0
    if not wait: print("No comments waiting."); return 0
    a = auth(); _, _, r = call(f"{API}/youtube/v3/videos?part=status,snippet&id=" + ",".join(v["youtube_id"] for v in wait), headers=a); live = {x["id"]: x for x in r.get("items", [])}; now = datetime.now(timezone.utc)
    for v in wait:
        x = live.get(v["youtube_id"])
        if not x: v["comment_state"] = "video removed"; continue
        if x["status"]["privacyStatus"] != "public":
            if v.get("publish_at") and datetime.fromisoformat(v["publish_at"].replace("Z", "+00:00")) < now - timedelta(hours=6): print(f"NOTE: {shown(v)} should be public by now but YouTube still keeps it private. Look at it in YouTube Studio: it may have been blocked, or your account's upload default is private.")
            continue
        try: call(API + "/youtube/v3/commentThreads?part=snippet", json.dumps({"snippet": {"videoId": v["youtube_id"], "topLevelComment": {"snippet": {"textOriginal": occasion.settle(v["comment"], now)}}}}).encode(), {**a, "Content-Type": "application/json"}, tries=1); v["comment_state"] = "posted"; done += 1; print(f"Comment posted on {shown(v)}. YouTube has no way for programs to pin it: pin it by hand in the app.")
        except RuntimeError as e: v["comment_tries"] = v.get("comment_tries", 0) + 1; print(f"Comment on {shown(v)} failed: {e}"); v["comment_state"] = "failed" if v["comment_tries"] >= 3 else "waiting"
    save(h); return done

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = ap.add_subparsers(dest="do", required=True); li, ck = s.add_parser("login"), s.add_parser("check"); [q.add_argument("--channel", choices=["doomroast", "lumacue", "nearr"]) for q in (li, ck)]; s.add_parser("comments"); u = s.add_parser("upload")
    u.add_argument("file"); u.add_argument("--title", required=True); u.add_argument("--description", default=""); u.add_argument("--tags", default=""); u.add_argument("--at"); u.add_argument("--niche", default="mixed", choices=["football", "streamers", "mixed", "streamer_hype", "football_aura", "cinematic_drama", "wasted_meme", "couples_meme"]); u.add_argument("--comment", nargs="?", const=True)
    a = ap.parse_args()
    if getattr(a, "channel", None): use(a.channel)
    try:
        if a.do == "login": login()
        elif a.do == "check": access(); print("The YouTube login works.")
        elif a.do == "comments": comments()
        else: upload(a.file, a.title, a.description, [t.strip() for t in a.tags.split(",") if t.strip()], a.at, a.niche, a.comment)
    except RuntimeError as x: sys.exit(str(x))
