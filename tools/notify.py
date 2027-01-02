"""Sends to your own Telegram chat when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set (.env here, or GitHub secrets). Neither is ever printed.
Only two things may ring there (user, 2026-12-31): a finished preview that passed every check (video, document) and a login that was refused (alert).
Everything else, such as an account without clips, a refused draft or a job that broke, goes to message(): that writes it into the log and sends nothing."""
import hmac, io, json, os, re, shutil, subprocess, tarfile, tempfile, time, urllib.request, uuid
from pathlib import Path

def setting(name):
    """The environment first (GitHub secrets), else the line NAME=value in .env."""
    v = os.environ.get(name, "").strip(); f = Path(__file__).resolve().parents[1] / ".env"
    if v or not f.exists(): return v
    return next((l.split("=", 1)[1].strip().strip("\"'") for l in f.read_text(encoding="utf-8").splitlines() if l.startswith(name + "=")), "")

def ready(): return bool(setting("TELEGRAM_BOT_TOKEN") and setting("TELEGRAM_CHAT_ID"))

def preview_only():
    """The big lock (user, 2026-12-31): while this is true, nothing is uploaded, scheduled or queued anywhere, whatever another switch says. It is true until PREVIEW_ONLY is exactly "false"."""
    return setting("PREVIEW_ONLY").lower() != "false"

class PreviewOnly(RuntimeError): pass
def stop_in_preview():
    """Every function that could make a video public calls this first."""
    if preview_only(): raise PreviewOnly("PREVIEW_ONLY is on: clips go to Telegram only, nothing is posted")

def _post(method, data, kind):
    """Sent in pieces (BytesIO): the time limit is for each piece, so slow internet can finish a big video."""
    url = f"https://api.telegram.org/bot{setting("TELEGRAM_BOT_TOKEN")}/{method}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, io.BytesIO(data), {"Content-Type": kind, "Content-Length": str(len(data))}), timeout=300) as r:
            got = json.loads(r.read()); return (got.get("result") or True) if got.get("ok") else False
    except Exception as x: print(f"Telegram: could not send ({type(x).__name__})"); return False      # the address holds the token, so the error text is not shown

def _json(body):
    """The same message to everyone in the team. Whether the owner got it."""
    sent = [_post("sendMessage", json.dumps({**body, "chat_id": chat}, ensure_ascii=False).encode(), "application/json") for chat in team()]
    return bool(sent[0])

def _text(text, silent=True):
    return ready() and _json({"text": text[:4000], "disable_web_page_preview": True, "disable_notification": silent})

def team():
    """The owner's chat, then the owner's helpers (state/helpers.json, added in the Mini App)."""
    mine = setting("TELEGRAM_CHAT_ID")
    try:
        import r2
        L = ((r2.get_json("state/helpers.json") if r2.ready() else None) or {}).get("list") or []
    except Exception: L = []                                 # noqa: BLE001  the owner is told even when the vault is silent
    return [mine] + [str(h["id"]) for h in L if h.get("id") and str(h["id"]) != mine]

def message(text):
    """Routine news: only into the log, never to Telegram. The build log of GitHub is public, so there it is only the first line, without links and names."""
    first = re.sub(r"https?://\S+|\bu/\S+", "...", str(text).strip().split("\n")[0])[:200]
    print("log: " + (first if os.environ.get("GITHUB_ACTIONS") else str(text)), flush=True); return False

def digest(text):
    """A summary with real numbers of posted videos: it lies in the chat, without a sound."""
    return _text(text)

def alert(what, text, hours=20):
    """A login or key was refused (401, 403, expired): the one trouble that rings. what: a short name for it; the same one is told once in 20 hours."""
    print("login trouble: " + what, flush=True); now = time.time()
    try:
        import r2
        told = (r2.get_json("state/alerts.json") if r2.ready() else None) or {}
        if now - told.get(what, 0) < hours * 3600: return False
        if r2.ready(): r2.put_json("state/alerts.json", {**{k: t for k, t in told.items() if now - t < 7 * 86400}, what: now})
    except (RuntimeError, OSError, ValueError, ImportError): pass      # the vault itself may be what is broken
    return _text(text, silent=False)

def fit(f, limit=47_000_000):
    """A copy under the bot limit that keeps the full picture size: only the bit rate comes down."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout)
    rate = int(limit * 8 / dur - 200_000); out = Path(tempfile.gettempdir()) / f"tg_{f.stem}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-c:v", "libx264", "-preset", "medium", "-b:v", str(rate), "-maxrate", str(int(rate * 1.15)), "-bufsize", str(rate * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)], check=True)
    return out

def note(path, channel, hook, source=""):
    """All that stands under a preview (user, 2027-01-01): three lines, "@handle | 31 s | 9.1/10", the hook and the source. The words for the platforms, the credits and the receipt lie with the clip in the vault (clips/<id>.json), for the Worker and the Studio; no second message follows."""
    import branding, golden
    one = lambda s, n: re.sub(r"\s*https?://\S+", "", " ".join(str(s or "").split()))[:n].strip()
    try: long = f"{float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)], capture_output=True, text=True, check=True).stdout):.0f} s"
    except (OSError, ValueError, subprocess.CalledProcessError): long = ""
    score = golden.said(path).get("score"); name = (branding.channels().get(channel) or {}).get("handle") or str(channel or "").replace("channel_", "")
    return "\n".join([" | ".join(x for x in (name, long, f"{score:g}/10" if isinstance(score, (int, float)) else "") if x), f"Hook: {one(hook, 120) or 'none on this one'}", f"Source: {one(source, 120) or 'not noted'}"])

RELEASE = "cloud-drop"                                  # where clips wait for approval, encrypted: a public repository's files can be downloaded by anyone

def gh(*args): return subprocess.run(["gh", "release", *args], capture_output=True, text=True, check=True).stdout

def crypt(src, dst, decrypt=False):
    subprocess.run(["openssl", "enc", *(["-d"] if decrypt else ["-salt"]), "-aes-256-cbc", "-pbkdf2", "-pass", "env:ARTIFACT_KEY", "-in", str(src), "-out", str(dst)], check=True, capture_output=True)

def cleared(path):
    """The lock on the way out (user, 2026-12-31): no video of any channel leaves without a passed protagonist check of this very file."""
    import sys; root = str(Path(__file__).resolve().parents[1]); sys.path[:0] = [] if root in sys.path else [root]
    import visual_director
    r = visual_director.cleared(path)
    if not r["passed"]: print("not sent: " + r["why"], flush=True)
    return r["passed"]

def shelve(path, vid, meta):
    """A clip and its words in the vault, in the shape of vault.deliver: clips/<id>.mp4 first, then the record that makes it count."""
    import cover_maker, hook_lab, instagram_publisher as insta, r2
    kind = meta.get("niche") or "couples_meme"; yt = {"title": meta.get("youtube_title") or meta.get("title", ""), "description": meta.get("description", ""), "tags": meta.get("tags") or [kind.split("_")[0], "shorts"], "niche": kind}
    if meta.get("channel") not in insta.channels(): raise ValueError("no app channel")
    with tempfile.TemporaryDirectory() as d: cover = cover_maker.lock(path); r2.put(f"clips/{vid}.mp4", insta.ready_copy(path, d))
    r2.put_json(f"clips/{vid}.json", {"id": vid, "channel": meta["channel"], "kind": kind, "title": meta.get("title", ""), "caption": hook_lab.caption(meta), "credit": "", **{k: meta[k] for k in ("youtube_title", "tiktok", "comment", "series", "search") if meta.get(k)}, "youtube": yt, "thumb_offset": cover, "features": {**(meta.get("features") or {}), "kind": kind}, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

def hold(path, post, meta):
    """Puts a clip and its caption in the release until it is approved. Its id (which says nothing about the post), or None when that is not possible here."""
    if not (shutil.which("gh") and shutil.which("openssl") and os.environ.get("ARTIFACT_KEY") and os.environ.get("GH_TOKEN")): return None
    if not cleared(path): return None
    import hook_lab, mixer; meta = hook_lab.add(path, meta); meta = {**meta, "description": mixer.with_credit(meta.get("description", ""), path), "music_tag": mixer.credit_of(path, short=True)}      # the song's credit goes with it
    vid = hmac.new(os.environ["ARTIFACT_KEY"].encode(), str(post).encode(), "sha256").hexdigest()[:16]
    import r2
    if r2.ready():                                          # since 2027-01-01 every clip waits in the vault, so that the Worker can schedule it the moment you tap
        try: shelve(path, vid, meta); return vid
        except (subprocess.CalledProcessError, RuntimeError, OSError, KeyError, ValueError) as x: print(f"the vault did not take the clip, so it waits in the release ({type(x).__name__})")
    try:
        with tempfile.TemporaryDirectory() as d:
            note, tar, locked = Path(d) / "meta.json", Path(d) / "clip.tar", Path(d) / f"pending_{vid}.enc"; note.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            with tarfile.open(tar, "w") as z: z.add(path, "video.mp4"); z.add(note, "meta.json")
            crypt(tar, locked)
            try: gh("view", RELEASE)
            except subprocess.CalledProcessError: gh("create", RELEASE, "--title", RELEASE, "--notes", "Encrypted clips waiting for approval.", "--latest=false")
            gh("upload", RELEASE, str(locked), "--clobber")
    except (subprocess.CalledProcessError, OSError) as x: print(f"the clip could not be held for approval ({type(x).__name__})"); return None
    return vid

def video(path, caption="", approve=None, skip=None):
    """caption: notify.note(). approve: an id from hold() (a NEARR Reddit clip), "one:<id>" for a held clip of any account, or "drip:<id>" for a clip in the vault, puts the Approve button under the video, "like:<id>" one that only says "good" (a clip that is never posted). skip: the id for the Reject button, which teaches the harvester (tools/patterns.py)."""
    if not ready() or not cleared(path): return False
    f = Path(path)
    for limit in (45_000_000, 36_000_000, 25_000_000):      # one pass can overshoot its size (2027-01-02: a clip came as text only)
        if f.stat().st_size <= 49_000_000: break
        f = fit(Path(path), limit)
    row = [{"text": "✅ Approve", "callback_data": approve if ":" in approve else f"approve:{approve}"}] if approve else []
    if skip: row.append({"text": "❌ Reject", "callback_data": f"reject:{skip}"})
    if f.stat().st_size > 49_000_000: return ready() and _json({"text": f"{caption}\nToo big for Telegram: watch it in Studio, Vault.", **({"reply_markup": {"inline_keyboard": [row]}} if row else {})})
    markup = [("reply_markup", json.dumps({"inline_keyboard": [row]}, ensure_ascii=False))] if row else []
    vid = (skip or (approve or "").split(":")[-1]) if row else ""
    return _upload("sendVideo", "video", f, "clip.mp4", [("caption", caption[:1000]), ("supports_streaming", "true"), ("width", "1440"), ("height", "2560"), *markup], vid)

def _upload(method, field, f, name, fields, vid=""):
    """The file goes up once, to the owner; the others get it by its file_id. Where each copy lies is noted (state/sent/<id>.json), so the Worker can settle them all on one tap."""
    everyone = team(); b = uuid.uuid4().hex
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in [("chat_id", everyone[0]), *fields])
    body += f'--{b}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\nContent-Type: video/mp4\r\n\r\n'.encode() + f.read_bytes() + f"\r\n--{b}--\r\n".encode()
    first = _post(method, body, f"multipart/form-data; boundary={b}")
    if not first or len(everyone) < 2 or not isinstance(first, dict): return bool(first)
    held = (first.get(field) or first.get("document") or first.get("video") or {}).get("file_id"); copies = [[everyone[0], first.get("message_id")]]
    for chat in everyone[1:]:
        got = held and _post(method, json.dumps({**dict(fields), "chat_id": chat, field: held}, ensure_ascii=False).encode(), "application/json")
        if isinstance(got, dict): copies.append([chat, got.get("message_id")])
    if vid and len(copies) > 1:
        try:
            import r2
            r2.put_json(f"state/sent/{vid}.json", {"copies": copies})
        except Exception as x: print(f"the copies were not noted ({type(x).__name__})")      # noqa: BLE001
    return True

def document(path, caption="", rate=None):
    """rate: an id for the buttons Approve and Reject, which here only teach (tools/patterns.py). The untouched file (Telegram shows it as a file, not as a compressed preview). Bots may send 50 MB."""
    if not ready() or not cleared(path): return False
    f = Path(path)
    if f.stat().st_size > 49_000_000: f = fit(f)
    markup = [("reply_markup", json.dumps({"inline_keyboard": [[{"text": "✅ Approve", "callback_data": f"like:{rate}"}, {"text": "❌ Reject", "callback_data": f"reject:{rate}"}]]}, ensure_ascii=False))] if rate else []
    return _upload("sendDocument", "document", f, Path(path).name, [("caption", caption[:1000]), ("disable_content_type_detection", "true"), *markup], rate or "")

def summary(text, batch_id):
    """One card for the whole day's batch, with a single "Approve & Schedule All" button (callback approve_all:<batch_id>)."""
    if not ready() or preview_only(): return False
    body = {"text": text[:4000], "disable_web_page_preview": True, "disable_notification": True,
            "reply_markup": {"inline_keyboard": [[{"text": "✅ Approve & Schedule All", "callback_data": f"approve_all:{batch_id}"}]]}}
    return _json(body)
