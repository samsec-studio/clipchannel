"""Fills the vault from this PC, where YouTube answers: finds the moments, downloads only the seconds needed, checks them and stores them for GitHub's daily render.
   python fetch_vault.py                         shows what each account still needs; downloads nothing
   python fetch_vault.py --yes                   fills every account for one day
   python fetch_vault.py --yes --days 3          for three days (the vault stays under its free 10 GB)
   python fetch_vault.py --yes --only lumacue    one account: doomroast, lumacue or nearr
   python fetch_vault.py --yes --force           again on the same day
Once a day is enough: after footage was stored, the date (WAT) is written to logs/last_fetch_date.txt and later runs stop at once.
tools/fetch_task.ps1 lets Windows start it by itself, unseen, when you log in or unlock the PC; it then writes to logs/fetch_vault.log.
What each account is made of (its "pillars") is in config/vault_sources.json. They take turns, so no account shows the same kind of clip every day;
the Reddit pillars are made on GitHub. Whole scenes are 14 to 58 seconds long, as long as their story needs (tools/scenes.py).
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
import outcome, quality_gate, r2, vault
SLOW = (RuntimeError, OSError, subprocess.CalledProcessError, ValueError, KeyError, SystemExit)
TAGS = {"channel_lumacue": "#kdrama #kdramaedit #edit #fyp", "channel_nearr": "#kdrama #couple #kdramaedit #fyp", "football": "#football #footballedits #aura #fyp", "sport": "#sports #aura #edit #fyp",
        "movie_action": "#movie #moviescenes #action #fyp", "skit": "#funny #comedy #skit #fyp", "romance": "#romance #love #lovestory #fyp", "cinema": "#cinema #moviescenes #aura #fyp", "anime": "#anime #animeedit #fyp"}

def memory(name): f = ROOT / f"state/{name}.json"; return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
def remember(name, vid): f = ROOT / f"state/{name}.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps([*memory(name), vid][-400:]), encoding="utf-8")

def words(plan):
    """(what kind of clip, title, caption for Instagram, whose footage) of a finished plan."""
    if plan.get("style") == "kdrama_velocity":
        t = plan["title"].rstrip(": "); who = plan.get("credit", ""); TAG = TAGS.get(plan.get("world_kind"), TAGS[plan["channel"]]); return "kdrama", t, "\n\n".join(x for x in (t.capitalize(), f"Footage collected by {who}" if who else "", TAG) if x), who
    if plan.get("style") == "cinema_landscape_90": t = plan.get("title") or "AURA"; who = plan.get("credit", ""); return "football_aura", t, "\n\n".join(x for x in (f"{t.title()} 🥶 Turn your phone 📱", f"Footage collected by {who}" if who else "", TAGS[plan.get("scene") or "football"]) if x), who
    if plan.get("scene"):
        t = plan.get("title") or "Wait for it"; who = plan.get("credit", ""); return "streamers" if plan["scene"] == "skit" else "scene", t, "\n\n".join(x for x in (t[:1].upper() + t[1:], f"Footage collected by {who}" if who else "", TAGS[plan["scene"]]) if x), who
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

def music(count=3):
    """A few new songs a day, new sound effects, their vibes, and all of it copied to the vault."""
    try: subprocess.run([sys.executable, str(ROOT / "sound_harvester.py"), "--count", str(count)], cwd=ROOT, timeout=2400)
    except (OSError, subprocess.TimeoutExpired) as x: print(f"  music: {type(x).__name__}")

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

WHY = []                                                                   # why candidates were passed over, for the message when an account gets nothing
def skipped(why): WHY.append(str(why)[:140]); print("  skipped: " + str(why), flush=True)

def tried(make):
    """(plan, why not) of one video. A try that failed while the internet was gone is made again when it is back."""
    for _ in range(2):
        if not online(): return None, "could not be used: no internet"
        try: p, why = make()
        except quality_gate.TooPoor as x: return None, str(x)
        except SLOW as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}: {str(x)[:90]})"
        if p or connected(): break
    return p, why

def for_good(why):
    """Whether a video will be refused for the same reason next time (a logo, a low score), so that it is not downloaded again."""
    return not re.search(r"did not describe|not a bot|too many requests|could not be|no vision model|nobody", why, re.I)

def pillars(channel): return [p for p in sources().get("pillars", {}).get(channel, []) if not p.get("off")]

def drama(channel, n, p=None):
    """Fast two-act K-drama edits. p: the pillar, which can bring its own shows, sounds and kind of edit ("world": lumacue is power and revenge, nearr is romance). Yields plan files."""
    import kdrama
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; made = 0; tries = 0; name = f"kdrama_used_{channel}"; p = p or {}; c = cfg["channels"][channel]; world = p.get("world", channel); most = sources().get("tries", 5) * 2
    cfg["channels"][channel] = {**c, **{k: p[k] for k in ("queries", "match", "moods", "titles") if k in p}, **({"shows": []} if "queries" in p else {}), **{k: [*c[k], *p[f"extra_{k}"]] for k in ("queries", "match") if f"extra_{k}" in p}}
    for v in kdrama.found(cfg, channel):
        if made >= n: return
        if v["id"] in memory(name): continue
        if tries >= most: break                                            # the next pillar gets its chance, after a look into the shot library
        tries += 1; q, why = tried(lambda: kdrama.plan(f"https://www.youtube.com/watch?v={v['id']}", cfg, channel, world=world))
        if not q and for_good(why): remember(name, v["id"])
        if not q: skipped(why); continue
        remember(name, v["id"]); made += 1; yield q
    while made < n:                                                        # YouTube gave nothing: an edit from single shots that wait in the vault
        q, why, pack = kdrama.from_library(cfg, channel, world, memory(f"library_used_{channel}"))
        if pack: remember(f"library_used_{channel}", pack)
        if not q: print("  the shot library: " + why, flush=True)
        if not pack: return
        if q: made += 1; yield q

def shelve(channel):
    """The clean single shots of the packs and match clips this run downloaded go into the vault as well (tools/shot_slicer.py)."""
    import kdrama, shot_slicer
    while kdrama.FETCHED:
        p = kdrama.FETCHED.pop(0); files = [f for f in p["files"] if Path(f).exists()]
        try: files and shot_slicer.store(files, channel, p["vid"], p["title"], p["credit"], p["url"], p.get("kind", "kdrama"))
        except (*SLOW, r2.R2Error) as x: print(f"  single shots: {type(x).__name__}", flush=True)

def scene(channel, n, p):
    """Whole scenes of one pillar. Yields plan files."""
    import scenes
    made = tries = 0; name = f"scene_used_{channel}"
    for v in scenes.found(p):
        if made >= n or tries >= sources().get("tries", 5): return
        if v["id"] in memory(name): continue
        tries += 1; q, why = tried(lambda: scenes.plan(f"https://www.youtube.com/watch?v={v['id']}", p, channel))
        if q or for_good(why): remember(name, v["id"])
        if not q: skipped(why); continue
        made += 1; yield q

def aura(n, p=None):
    """One athlete as the full widescreen edit: football, or what the pillar names."""
    import auto_director as director
    cfg = {**json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["football_aura"], **{k: v for k, v in (p or {}).items() if k in ("queries", "match", "never", "judge", "seconds", "max_seconds")}}; made = 0; found, _ = director.aura_found(cfg)
    for v in ([] if "queries" in (p or {}) else fed()) + found[:sources().get("tries", 5) * 2]:
        if made >= n: return
        if v["id"] in memory("football_aura_used"): continue
        p, why = tried(lambda: director.aura_plan(f"https://www.youtube.com/watch?v={v['id']}", cfg))
        if p or for_good(why): remember("football_aura_used", v["id"])
        if not p: skipped(why); continue
        made += 1; yield p
    import landscape, shot_slicer
    for pack in shot_slicer.library("channel_lumacue", "sport") if made < n else ():      # YouTube gave nothing: single shots of one athlete that wait in the vault
        if pack["id"] in memory("library_used_sport") or not re.search(cfg["match"], pack.get("title") or "", re.I): continue
        p, why = tried(lambda: landscape.moment(files=shot_slicer.bring(pack), title=pack.get("title") or "", credit=pack.get("credit") or "")); remember("library_used_sport", pack["id"])
        if not p: skipped(why); continue
        yield p; return

STREAMS = {}
def good_stream(m):
    """Why a stream is not sharp or popular enough (tools/quality_gate.py), or "". Asked once for each stream."""
    import fastslice, quality_gate
    if m["video"] not in STREAMS:
        try: info = fastslice.info(m["url"]); STREAMS[m["video"]] = quality_gate.source(info) or quality_gate.proof(info)
        except SLOW as x: return outcome.reason(x) or "YouTube did not describe it"
    return STREAMS[m["video"]]

def streamers(n):
    """The best single moments of the streamers' newest streams (no stream graphics over the picture, no mere talk: quality_gate.creator), chosen in the same way as in the tournament."""
    import auto_director as director, promo, slices, time, viral_radar as radar, vod_miner, youtube_scheduler as yts
    cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); made = 0; h = yts.history()
    S = [s for s in radar.streams() if s["posted"] > time.time() - cfg["newest_days"] * 86400]; nth = {}
    for s in S: nth[s["who"]] = nth.get(s["who"], -1) + 1; s["nth"] = nth[s["who"]]
    S.sort(key=lambda s: s["nth"])                                         # everybody's newest first, so that one busy creator does not fill the list
    for m in director.moments(S[:max(6, cfg["streams_to_check"] * 2)], "streamers", h.get("used", []), (), 3 * n):
        if made >= n: return
        vid = f"{m['video']}_{int(m['start'])}"
        if not online(): return
        weak = good_stream(m)
        if weak: skipped(weak); continue
        try: files = slices.fetch_all([(m["url"], max(0, m["start"] - 15), m["end"] + 45)], vod_miner.yt); r = director.plan([m], files, "streamers", f"output/vault/{vid}.mp4", promo.badge("streamers"), 1)
        except (*SLOW, director.Unresolved) as x: skipped(outcome.reason(x) or str(x)[:120]); continue
        if not r: skipped("no complete story in this moment"); continue
        dull = quality_gate.creator([f for f, _ in files], {f: (max(0.0, m["start"] - o), m["end"] - o + 4) for f, o in files})
        if dull: skipped(dull); continue
        plan, _, meta = r; plan["fps"] = cfg.get("fps", 60); plan.update(title=meta["title"], description=f"{meta['title']}\n\n{meta['description']}")
        p = ROOT / f"plans/auto_vaultplan_{vid}.json"; p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        h = yts.history(); h.setdefault("used", []).append({"video": m["video"], "start": m["start"], "end": m["end"], "made": f"vault_{vid}"}); yts.save(h); made += 1; yield p

def make(channel, p, n):
    """Up to n plans of one pillar."""
    kind = p["engine"]; short = channel.removeprefix("channel_")
    if kind == "streamers": yield from streamers(n)
    elif kind == "scene": yield from scene(channel, n, p)
    elif kind == "velocity": yield from drama(short, n, p)
    elif kind == "football": yield from aura(n, p)

def in_turn(channel):
    """The account's pillars for this PC, the one used longest ago first."""
    f = ROOT / "state/pillar_turns.json"; last = (json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).get(channel, {})
    return sorted((p for p in pillars(channel) if p["engine"] != "reddit"), key=lambda p: last.get(p["name"], 0))

def took(channel, name):
    f = ROOT / "state/pillar_turns.json"; D = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    D.setdefault(channel, {})[name] = time.time(); f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(D, indent=1), encoding="utf-8")

def jobs(channel, n):
    """n plans, one from each pillar in turn. A pillar that finds nothing makes room for the next one."""
    got = 0; P = in_turn(channel)
    while P and got < n:
        for p in list(P):
            if got >= n: return
            print(f"  looking for: {p['name']}", flush=True); q = next(make(channel, p, 1), None)
            if q is None: P.remove(p); continue
            took(channel, p["name"]); got += 1; yield q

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
        import reference_learner
        reference_learner.sync()
        try: reference_learner.work(links=True)                            # links you sent to the bot with /learn
        except (*SLOW, r2.R2Error) as x: print(f"  references: {type(x).__name__}")
        music()
    kept = short = 0
    for c in vault.CHANNELS:
        if a.only and c != f"channel_{a.only}": continue
        have = len(vault.waiting(c)); need = max(0, vault.keep(c) * max(1, min(7, a.days)) - have); print(f"{c}: {have} waiting, {need} needed", flush=True)
        if not a.yes: continue
        short += need
        if need: online()                                                  # the search itself needs it too
        before = kept; WHY.clear(); parts = ROOT / "temp/slices"; had = set(parts.glob("*")) if parts.exists() else set()
        for p in jobs(c, need) if need else ():
            try: kept += bool(send(p))
            except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
        shelve(c)
        for f in set(parts.glob("*")) - had:                               # only what this run downloaded; the vault has its own copy
            try: f.unlink(missing_ok=True)
            except OSError: pass                                           # another program is using it: it stays
        if need and kept == before:
            print("  nothing good enough was found this time"); import notify
            if not have and notify.ready(): notify.message(outcome.report(vault.handle(c), WHY))      # no simpler video instead: the owner hears of it
    if a.yes:
        import telethon_harvester
        try: telethon_harvester.run()                                      # public Telegram channels with scene packs; does nothing without its three keys
        except (*SLOW, r2.R2Error) as x: print(f"  telegram: {type(x).__name__}")
    if a.yes and not a.only and online():
        import landscape
        try: landscape.prepare()                                           # Saturday's widescreen edit, when none is waiting
        except (*SLOW, r2.R2Error) as x: print(f"  weekly masterpiece: {type(x).__name__}")
    if a.yes and not a.only and (kept or not short): DONE.write_text(today(), encoding="utf-8")      # something was stored, or nothing was needed
    print(f"{kept} packages added." if a.yes else "Run again with --yes to fetch them."); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
