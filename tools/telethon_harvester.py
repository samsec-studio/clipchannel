"""Optional: new scene packs from public Telegram channels, for the shot library in the vault (user, 2026-12-31). fetch_vault.py calls run(); by hand:
   python tools/telethon_harvester.py            shows what it would take, downloads nothing
   python tools/telethon_harvester.py --yes
   python tools/telethon_harvester.py --login    makes TG_SESSION_STRING once, on this PC (your phone number and the code are asked by Telegram's own library and are not kept here)
It works only with TG_API_ID and TG_API_HASH (free, my.telegram.org) and TG_SESSION_STRING, in .env or as GitHub secrets, and only for the channels listed in config/vault_sources.json
("telegram_channels"). The session string is a full login to that Telegram account: treat it like a password, and better use a second account.
Every file passes the same gate as YouTube footage (tools/quality_gate.py) and is cut into single shots (tools/shot_slicer.py). It reads; it never writes, joins or forwards anything."""
import json, re, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, quality_gate, routing
KEYS = ("TG_API_ID", "TG_API_HASH", "TG_SESSION_STRING"); SEEN = ROOT / "state/telegram_seen.json"
GRADED = re.compile(r"(?i)(?<!no )(?<!without )(?:\bwith (?:4k )?cc\b|(?<!no )(?<!without )(?<!with )(?<!4k )\bcc\b)")      # "with cc": a colour grade of the uploader; the same pack mostly stands there without it
NEWEST, A_RUN, LARGEST, LONGEST = 100, 1, 2.1e9, 20 * 60                    # messages looked at in each channel, files a run, bytes, seconds (never a film or an episode)
REST = ROOT / "state/telegram_last.txt"                                     # gentle on a new account (user, 2026-12-31): once in 20 hours, one pack, one question for each channel, and nothing more when Telegram asks to wait
PART, BLOCK = 4e8, 524288                                                  # of a larger pack only the first 400 MB are fetched: over a minute of 4K, and the user pays for the data
ACCOUNTS = ("channel_lumacue", "channel_nearr")                            # drama footage; Doomroast has its own sources

def missing(): return [k for k in KEYS if not notify.setting(k)]
def channels():
    L = json.loads((ROOT / "config/vault_sources.json").read_text(encoding="utf-8")).get("telegram_channels", [])
    return [q for q in L if isinstance(q, dict) and re.fullmatch(r"@?\w{4,32}", str(q.get("name"))) and q.get("channel", ACCOUNTS[0]) in ACCOUNTS]
def seen(): return json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else []
def note(key): SEEN.parent.mkdir(exist_ok=True); SEEN.write_text(json.dumps([*seen(), key][-3000:]), encoding="utf-8")

def fits(f):
    """Why a file in a message is not worth its download, or "". f: what Telegram says about it (telethon's message.file)."""
    if (f.ext or "").lower() not in (".mp4", ".mov"): return "not a video file"
    if min(f.width or 0, f.height or 0) < quality_gate.rules()["min_height"]: return "under 1080 lines"
    if (f.width or 0) < (f.height or 0): return "somebody's finished tall edit"
    if not 8 <= (f.duration or 0) <= LONGEST: return "too short or too long"
    if (f.size or 0) > LARGEST: return "too large"
    kbps = (f.size or 0) * 8 / 1000 / f.duration; return quality_gate.poor({"width": f.width, "height": f.height, "kbps": round(kbps)})

def niches(): return json.loads((ROOT / "config/vault_sources.json").read_text(encoding="utf-8")).get("telegram_niches", [])
def home(text):
    """(account, kind of footage) of a pack by its title, or None when it is about nothing of ours."""
    return next(((n["channel"], n["kind"]) for n in niches() if n.get("channel") in ACCOUNTS and re.search(n["match"], text or "", re.I) and not routing.off_niche(text, n["channel"])), None)

def wanted(q, m):
    """A channel can hold everything: telegram_niches in the config says which packs are ours, "match" of the channel can narrow that, and the uploader's own colours are never wanted."""
    text = m.message or ""
    if q.get("match") and not re.search(q["match"], text, re.I) or not home(text): return "another subject"
    return "somebody's own colours are on it" if GRADED.search(text) else ""

def grab(c, m, to):
    """Fetches a pack, or the first part of a large one. The index of an mp4 often stands at its end, so the end comes first; then only the part that is there is kept."""
    size = m.file.size or 0
    if size <= PART * 1.25: c.download_media(m, str(to)); return to.exists()
    raw = to.with_name("raw_" + to.name); tail = int(size - 3e6) // BLOCK * BLOCK
    with open(raw, "wb") as f:
        f.seek(tail); [f.write(b) for b in c.iter_download(m.media, offset=tail, request_size=BLOCK, file_size=size)]; f.seek(0); got = 0
        for b in c.iter_download(m.media, request_size=BLOCK, file_size=size):
            f.write(b); got += len(b)
            if got >= PART: break
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-t", f"{m.file.duration * got / size * .93:.2f}", "-i", str(raw), "-map", "0:v:0", "-c", "copy", str(to)], capture_output=True); raw.unlink(missing_ok=True); return to.exists()

def client():
    from telethon.sessions import StringSession
    from telethon.sync import TelegramClient
    return TelegramClient(StringSession(notify.setting("TG_SESSION_STRING")), int(notify.setting("TG_API_ID")), notify.setting("TG_API_HASH"))

def run(yes=True, most=A_RUN):
    """How many packs were stored."""
    import hud, r2, shot_slicer
    if missing() or not channels(): return 0
    if yes and REST.exists() and time.time() - float(REST.read_text() or 0) < 20 * 3600: print("telegram: was asked today already", flush=True); return 0
    from telethon.errors import FloodError, RPCError
    if yes: REST.parent.mkdir(exist_ok=True); REST.write_text(str(time.time()))
    c = client(); c.connect(); got = tries = 0
    try:
        if not c.is_user_authorized(): print("telegram: the login is no longer valid (python tools/telethon_harvester.py --login)", flush=True); return 0
        for q in channels():
            if got >= most or tries >= most: break
            name = q["name"].lstrip("@"); done = set(seen())
            try: L = [m for m in c.iter_messages(name, limit=NEWEST) if m.file]
            except FloodError: print("telegram: asks for a pause, so that is all for today", flush=True); break
            except (RPCError, ValueError) as x: print(f"telegram: a channel could not be read ({type(x).__name__})", flush=True); continue
            time.sleep(3)
            for m in L:
                key = f"tg_{name.lower()}_{m.id}"[-40:]
                if tries >= most or got >= most or key in done: continue
                why = fits(m.file) or wanted(q, m)
                if why: note(key) if yes else None; continue
                if not yes: print(f"  {name} {m.id}: {m.file.width}x{m.file.height}, {m.file.duration:.0f} s, {m.file.size / 1e6:.0f} MB"); continue
                tries += 1; (ROOT / "temp").mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:
                    f = Path(d) / f"{key}{m.file.ext.lower()}"; grabbed = grab(c, m, f)      # our own file name: the sender's is not used
                    if not grabbed: continue
                    why = quality_gate.clean([f], check_file=True) or hud.logo(f); note(key)
                    if why: print("  telegram: passed over, " + why, flush=True); continue
                    title = " ".join(re.sub(r"https?://\S+|[@#]\w+", "", m.message or "").split())[:120]; got += bool(shot_slicer.store([f], home(m.message)[0], key, title, f"@{name} on Telegram", f"https://t.me/{name}/{m.id}", home(m.message)[1]))
    finally: c.disconnect()
    print(f"telegram: {got} packs stored", flush=True); return got

def login():
    """Asks for the phone number and the code, and writes the session into .env. It is not shown."""
    from telethon.sessions import StringSession
    from telethon.sync import TelegramClient
    if not notify.setting("TG_API_ID") or not notify.setting("TG_API_HASH"): sys.exit("First put TG_API_ID and TG_API_HASH (free, my.telegram.org) into .env.")
    with TelegramClient(StringSession(), int(notify.setting("TG_API_ID")), notify.setting("TG_API_HASH")) as c: s = c.session.save()
    f = ROOT / ".env"; L = [x for x in (f.read_text(encoding="utf-8").splitlines() if f.exists() else []) if not x.startswith("TG_SESSION_STRING=")]; f.write_text("\n".join([*L, f"TG_SESSION_STRING={s}"]) + "\n", encoding="utf-8")
    print("Done: TG_SESSION_STRING is in .env (never committed). For GitHub, copy it from there into a repository secret of the same name.")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--login" in sys.argv: login(); sys.exit(0)
    if missing(): sys.exit("Telegram is off. Missing: " + ", ".join(missing()))
    if not channels(): sys.exit('Telegram is off: "telegram_channels" in config/vault_sources.json is empty.')
    run("--yes" in sys.argv)
