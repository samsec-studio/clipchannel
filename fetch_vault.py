"""Fills the vault from this PC, where YouTube answers: finds the moments, downloads only the seconds needed, checks them and stores them for GitHub's daily render.
   python fetch_vault.py                         shows what each account still needs; downloads nothing
   python fetch_vault.py --yes                   fills every account for one day
   python fetch_vault.py --yes --days 3          for three days (the vault stays under its free 10 GB)
   python fetch_vault.py --yes --only lumacue    one account: doomroast, lumacue or nearr
Doomroast: streamer moments. Lumacue: action K-drama and football aura, taking turns. NEARR: romance K-drama (its Reddit memes are found on GitHub).
Nothing is posted from here. The footage belongs to other people, who can mute, block or strike a post."""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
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

def drama(channel, n):
    """Action (Lumacue) or romance (NEARR) K-drama edits. Yields plan files."""
    import kdrama
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; made = 0; name = f"kdrama_used_{channel}"
    for v in kdrama.found(cfg, channel):
        if made >= n: return
        if v["id"] in memory(name): continue
        try: p, why = kdrama.plan(f"https://www.youtube.com/watch?v={v['id']}", cfg, channel)
        except SLOW as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}: {str(x)[:90]})"
        if not p: print("  skipped: " + why, flush=True); continue
        remember(name, v["id"]); made += 1; yield p

def aura(n):
    import auto_director as director
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["football_aura"]; made = 0; found, _ = director.aura_found(cfg)
    for v in fed() + found[:20]:
        if made >= n: return
        if v["id"] in memory("football_aura_used"): continue
        try: p, why = director.aura_plan(f"https://www.youtube.com/watch?v={v['id']}", cfg)
        except SLOW as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}: {str(x)[:90]})"
        remember("football_aura_used", v["id"])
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

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); ap.add_argument("--days", type=int, default=1); ap.add_argument("--only", choices=["doomroast", "lumacue", "nearr"]); a = ap.parse_args()
    if not r2.ready(): sys.exit("The vault is not set up yet. Missing in .env: " + ", ".join(r2.missing()) + "\nThe steps are in CLOUDFLARE_SETUP.md.")
    kept = 0
    for c in vault.CHANNELS:
        if a.only and c != f"channel_{a.only}": continue
        have = len(r2.listing(f"raw/{c}/")); need = max(0, vault.keep(c) * max(1, min(7, a.days)) - have); print(f"{c}: {have} waiting, {need} needed", flush=True)
        if not a.yes: continue
        before = kept; parts = ROOT / "temp/slices"; had = set(parts.glob("*")) if parts.exists() else set()
        for p in jobs(c, need) if need else ():
            try: kept += bool(send(p))
            except (*SLOW, r2.R2Error) as x: print(f"  could not be stored: {str(x)[:160]}", flush=True)
        for f in set(parts.glob("*")) - had: f.unlink(missing_ok=True)      # only what this run downloaded; the vault has its own copy
        if need and kept == before: print("  nothing good enough was found this time")
    print(f"{kept} packages added." if a.yes else "Run again with --yes to fetch them."); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
