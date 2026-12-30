"""Fills the vault from this PC, where YouTube answers: finds the moments, downloads only the seconds needed, checks them and stores them for GitHub's daily render.
   python fetch_vault.py                         shows what each account still needs; downloads nothing
   python fetch_vault.py --yes                   fills every account for one day
   python fetch_vault.py --yes --days 3          for three days (the vault stays under its free 10 GB)
   python fetch_vault.py --yes --only lumacue    one account: doomroast, lumacue or nearr
   python fetch_vault.py --yes --force           again on the same day
Once a day is enough: after footage was stored, the date (WAT) is written to logs/last_fetch_date.txt and later runs stop at once.
tools/fetch_task.ps1 lets Windows start it by itself, unseen, when you log in or unlock the PC; it then writes to logs/fetch_vault.log.
Doomroast: streamer moments. Lumacue: action K-drama and football aura, taking turns. NEARR: romance K-drama (its Reddit memes are found on GitHub).
Nothing is posted from here. The footage belongs to other people, who can mute, block or strike a post."""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; LOGS = ROOT / "logs"; DONE, TRIED, BUSY = LOGS / "last_fetch_date.txt", LOGS / "last_try.txt", LOGS / "fetch.lock"
UNSEEN = sys.stdout is None                                                # started by Windows with pythonw.exe: there is no window to write to
WAIT = 2 * 3600                                                            # after a run that found nothing, unlocking the PC does not start the search again for this long

def today(): return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3600))      # WAT = UTC + 1, all year

def not_now():
    """Why this run is not needed, or "". Looked at before anything heavy is loaded."""
    if DONE.exists() and DONE.read_text(encoding="utf-8").strip() == today(): return "Footage was already stored today. To fetch again: --force"
    if UNSEEN and TRIED.exists() and 0 <= time.time() - TRIED.stat().st_mtime < WAIT: return "tried a short time ago"
    return ""

if __name__ == "__main__" and "--yes" in sys.argv and "--force" not in sys.argv and not_now():
    if not UNSEEN: print(not_now())
    sys.exit(0)

import argparse, json, os, re, socket, subprocess
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
if UNSEEN and __name__ == "__main__":
    LOGS.mkdir(exist_ok=True); sys.stdout = sys.stderr = open(LOGS / "fetch_vault.log", "w", encoding="utf-8", errors="replace", buffering=1)      # only the last run
    class Hidden(subprocess.Popen):                                        # FFmpeg and yt-dlp would each open a black window
        def __init__(s, *a, creationflags=0, **k): super().__init__(*a, creationflags=creationflags | getattr(subprocess, "CREATE_NO_WINDOW", 0), **k)
    subprocess.Popen = Hidden
import outcome, r2, vault
SLOW = (RuntimeError, OSError, subprocess.CalledProcessError, ValueError, KeyError, SystemExit)
TAGS = {"channel_lumacue": "#kdrama #kdramaedit #edit #fyp", "channel_nearr": "#kdrama #couple #kdramaedit #fyp", "football": "#football #footballedits #aura #fyp"}

def memory(name): f = ROOT / f"state/{name}.json"; return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
def remember(name, vid): f = ROOT / f"state/{name}.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps([*memory(name), vid][-400:]), encoding="utf-8")

def words(plan):
    """(what kind of clip, title, caption for Instagram, whose footage) of a finished plan."""
    if plan.get("style") == "kdrama_velocity":
        t = plan["title"].rstrip(": "); who = plan.get("credit", ""); return "kdrama", t, "\n\n".join(x for x in (t.capitalize(), f"Footage collected by {who}" if who else "", TAGS[plan["channel"]]) if x), who
    if plan.get("preset") == "football_aura": t = plan.get("hook_banner") or "Aura"; return "football_aura", t, f"{t.capitalize()}\n\n{TAGS['football']}", ""
    return "streamers", plan.get("title", ""), plan.get("description") or plan.get("title", ""), ""

def held(plan_file, video, post):
    """A finished edit joins the "Approve & Schedule All" batch. Its id, or None where that is not possible (on this PC)."""
    import notify
    plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); kind, title, caption, _ = words(plan)
    return notify.hold(video, post, {"title": title, "description": caption.split("\n\n", 1)[-1], "tags": [t.strip("#") for t in caption.split() if t.startswith("#")], "niche": kind, "channel": plan["channel"]})

def send(plan_file):
    plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); kind, title, caption, credit = words(plan); return vault.pack(plan_file, plan["channel"], caption, kind, title, credit)

def fed(most=4):
    """The newest videos of the football channels listed in config/vault_sources.json, from their public feeds. Only the most replayed stretch of one is ever used."""
    import re, urllib.request
    out = []
    for c in sources().get("football_youtube_channels", []):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://www.youtube.com/feeds/videos.xml?channel_id={c['channel_id'] if isinstance(c, dict) else c}", headers={"User-Agent": "clip-engine"}), timeout=30) as r: out += [{"id": v} for v in dict.fromkeys(re.findall(r"<yt:videoId>([\w-]{11})</yt:videoId>", r.read().decode("utf-8", "replace")))][:most]
        except OSError: continue
    return out

def sources(): f = ROOT / "config/vault_sources.json"; return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

def connected():
    try: socket.create_connection(("www.youtube.com", 443), 8).close(); return True
    except OSError: return False

def online(wait=1800):
    """Waits for the internet to come back, half an hour at most."""
    end = time.time() + wait; told = False
    while not connected():
        if time.time() > end: return False
        if not told: print("  no internet: waiting for it to come back", flush=True); told = True
        time.sleep(20)
    return True

def tried(make):
    """(plan, why not) of one video. A try that failed while the internet was gone is made again when it is back."""
    for _ in range(2):
        if not online(): return None, "could not be used: no internet"
        try: p, why = make()
        except SLOW as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}: {str(x)[:90]})"
        if p or connected(): break
    return p, why

def for_good(why):
    """Whether a video will be refused for the same reason next time (a logo, a low score), so that it is not downloaded again."""
    return not re.search(r"did not describe|not a bot|too many requests|could not be|no vision model|nobody", why, re.I)

def drama(channel, n):
    """Action (Lumacue) or romance (NEARR) K-drama edits. Yields plan files."""
    import kdrama
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; made = 0; name = f"kdrama_used_{channel}"
    for v in kdrama.found(cfg, channel):
        if made >= n: return
        if v["id"] in memory(name): continue
        p, why = tried(lambda: kdrama.plan(f"https://www.youtube.com/watch?v={v['id']}", cfg, channel))
        if not p and for_good(why): remember(name, v["id"])
        if not p: print("  skipped: " + why, flush=True); continue
        remember(name, v["id"]); made += 1; yield p

def aura(n):
    import auto_director as director
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["football_aura"]; made = 0; found, _ = director.aura_found(cfg)
    for v in fed() + found[:20]:
        if made >= n: return
        if v["id"] in memory("football_aura_used"): continue
        p, why = tried(lambda: director.aura_plan(f"https://www.youtube.com/watch?v={v['id']}", cfg))
        if p or for_good(why): remember("football_aura_used", v["id"])
        if not p: print("  skipped: " + why, flush=True); continue
        made += 1; yield p

def streamers(n):
    """The best single moments of the streamers' newest streams, chosen in the same way as in the tournament."""
    import auto_director as director, promo, slices, time, viral_radar as radar, vod_miner, youtube_scheduler as yts
    cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); made = 0; h = yts.history()
    S = [s for s in radar.streams() if s["posted"] > time.time() - cfg["newest_days"] * 86400]
    for m in director.moments(S[:cfg["streams_to_check"] * 2], "streamers", h.get("used", []), (), 3 * n):
        if made >= n: return
        vid = f"{m['video']}_{int(m['start'])}"
        if not online(): return
        try: files = slices.fetch_all([(m["url"], m["start"], m["end"] + 30)], vod_miner.yt); r = director.plan([m], files, "streamers", f"output/vault/{vid}.mp4", promo.badge("streamers"), 1)
        except (*SLOW, director.Unresolved) as x: print(f"  skipped: {outcome.reason(x) or str(x)[:120]}", flush=True); continue
        if not r: print("  skipped: no complete story in this moment", flush=True); continue
        plan, _, meta = r; plan["fps"] = cfg.get("fps", 60); plan.update(title=meta["title"], description=f"{meta['title']}\n\n{meta['description']}")
        p = ROOT / f"plans/auto_vaultplan_{vid}.json"; p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        h = yts.history(); h.setdefault("used", []).append({"video": m["video"], "start": m["start"], "end": m["end"], "made": f"vault_{vid}"}); yts.save(h); made += 1; yield p

def jobs(channel, n):
    if channel == "channel_doomroast": yield from streamers(n)
    elif channel == "channel_nearr": yield from drama("nearr", n)
    else:                                                                  # Lumacue: half and half, and one makes up for what the other could not find
        got = 0
        for p in drama("lumacue", n - n // 2): got += 1; yield p
        for p in aura(n - got): yield p

def alone():
    """The open lock file, or None while another run is busy. Windows lets go of it when the program ends, however it ends."""
    LOGS.mkdir(exist_ok=True); f = open(BUSY, "a+")
    if os.name != "nt": return f
    import msvcrt
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); return f
    except OSError: f.close(); return None

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); ap.add_argument("--days", type=int, default=1); ap.add_argument("--only", choices=["doomroast", "lumacue", "nearr"]); ap.add_argument("--force", action="store_true", help="also when it already ran today"); a = ap.parse_args()
    if not r2.ready(): sys.exit("The vault is not set up yet. Missing in .env: " + ", ".join(r2.missing()) + "\nThe steps are in CLOUDFLARE_SETUP.md.")
    if a.yes:
        lock = alone()                                                     # held until this program ends
        if not lock: print("Another fetch is running already."); return 0
        TRIED.write_text(today(), encoding="utf-8")
    kept = short = 0
    for c in vault.CHANNELS:
        if a.only and c != f"channel_{a.only}": continue
        have = len(r2.listing(f"raw/{c}/")); need = max(0, vault.keep(c) * max(1, min(7, a.days)) - have); print(f"{c}: {have} waiting, {need} needed", flush=True)
        if not a.yes: continue
        short += need
        if need: online()                                                  # the search itself needs it too
        before = kept; parts = ROOT / "temp/slices"; had = set(parts.glob("*")) if parts.exists() else set()
        for p in jobs(c, need) if need else ():
            try: kept += bool(send(p))
            except (*SLOW, r2.R2Error) as x: print(f"  could not be stored: {str(x)[:160]}", flush=True)
        for f in set(parts.glob("*")) - had: f.unlink(missing_ok=True)      # only what this run downloaded; the vault has its own copy
        if need and kept == before: print("  nothing good enough was found this time")
    if a.yes and not a.only and (kept or not short): DONE.write_text(today(), encoding="utf-8")      # something was stored, or nothing was needed
    print(f"{kept} packages added." if a.yes else "Run again with --yes to fetch them."); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
