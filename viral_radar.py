"""Finds a viral moment in the streamer's own original stream, so we can cut it ourselves. Never downloads the viral video.
   python viral_radar.py                          match the viral list (temp/viral_all.json, from scout_viral.py) to original streams
   python viral_radar.py --words "sepak takraw"     you saw what the clip shows? Give the words, it finds the place
   python viral_radar.py --streams                  list the newest original streams
Result: temp/radar_matches.json. Matching uses the date, the place in the stream title, and the words and hashtags of the post (captions only, a few MB)."""
import argparse, concurrent.futures as cf, difflib, json, math, re, shutil, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools")); TEMP = ROOT / "temp"; RADAR = TEMP / "radar"
from common import ytdlp
import score_windows as sw
WEAK = set("""the and for with this that they them then than there theres their when what who his her him hes shes you your was were are have has had not but just from into out over about after before
 first time ever never now today got get gets getting goes going gone did does dont cant his its too very really like more most best funny crazy insane moment moments viral video videos clip clips live stream streams streamer
 speed ishowspeed kai cenat kaicenat fanum fyp foryou foryoupage trending shorts short sports sport football soccer futbol realized levels bro via love look watch wait gained much aura""".split())
hms = lambda t: f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{int(t % 60):02d}"

def config(): return json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))
def streams(limit=12, only=None):
    """Newest finished streams on the streamers' own channels, newest first."""
    def one(q):
        c, o, e = ytdlp("--flat-playlist", "--playlist-end", limit, "--no-warnings", "--socket-timeout", "20", "--extractor-args", "youtubetab:approximate_date", "--dump-json", q["channel"], timeout=70); r = []
        for l in o.splitlines():
            try: d = json.loads(l)
            except ValueError: continue
            if d.get("live_status") in (None, "was_live", "not_live") and (d.get("duration") or 0) > 1200: r.append({"id": d["id"], "title": d["title"], "duration": d["duration"], "posted": d.get("timestamp") or 0, "who": q["name"], "full": q["full_name"]})
        if not r: print(f"No streams read from {q['channel']}: {(e.strip().splitlines() or ['empty'])[-1][:160]}", flush=True)
        return r
    qs = [q for q in config()["original_streams"] if not only or q["name"] in only]
    with cf.ThreadPoolExecutor(3) as ex: return sorted((s for r in ex.map(one, qs) for s in r), key=lambda s: -s["posted"])

SAID = {}                                                                  # what yt-dlp said last about a video that gave no details; never printed by others
def captions(vid):
    """Words with times, or None when the stream has no English captions (yet)."""
    out = TEMP / f"captions/{vid}.json"; info = RADAR / f"{vid}.info.json"; vtt = RADAR / f"{vid}.en.vtt"; none = RADAR / f"{vid}.none"      # .none: asked within the hour, no captions
    if not (out.exists() and info.exists()):
        if none.exists() and time.time() - none.stat().st_mtime < 3600: return None
        RADAR.mkdir(parents=True, exist_ok=True); out.parent.mkdir(exist_ok=True)
        import open_video, os
        if os.environ.get("GITHUB_ACTIONS") and (had := open_video.known(vid)): info.write_text(json.dumps(had[0], ensure_ascii=False), encoding="utf-8"); out.write_text(json.dumps({"source": "youtube captions", "segments": had[1]}, ensure_ascii=False), encoding="utf-8"); return had[1]      # asked once, kept in the vault
        c = e = ""
        if not (info.exists() and vtt.exists()): c, _, e = ytdlp("--no-playlist", "--no-warnings", "--socket-timeout", "20", "--write-auto-subs", "--write-subs", "--sub-lang", "en", "--sub-format", "vtt", "--write-info-json", "--skip-download", "-o", "temp/radar/%(id)s", f"https://www.youtube.com/watch?v={vid}", timeout=150)
        if not (info.exists() and vtt.exists()):
            SAID[vid] = e
            if e.strip(): print(f"  captions of {vid}: {e.strip().splitlines()[-1][:160]}", flush=True)
            none.touch(); return None
        out.write_text(json.dumps({"source": "youtube captions", "segments": sw.parse_vtt(vtt)}, ensure_ascii=False), encoding="utf-8")
        if os.environ.get("GITHUB_ACTIONS"): open_video.keep(vid, json.loads(info.read_text(encoding="utf-8")), json.loads(out.read_text(encoding="utf-8"))["segments"])
    return json.loads(out.read_text(encoding="utf-8"))["segments"]

def keywords(text):
    text = re.sub(r"\(via [^)]*\)|@\w+", " ", text); return [w for w in dict.fromkeys(re.findall(r"[a-z]{4,}", text.lower().replace("’", "'").replace("'", ""))) if w not in WEAK]

def locate(segs, want):
    """Where the wanted words are said close together. Captions misspell names, so near matches count. Returns (time, confidence, words found)."""
    N = {}; hits = {}
    for s in segs:
        for w in s["words"]: N.setdefault(sw.norm(w["w"]).replace("'", ""), []).append(w["s"])
    for q in want:
        for v, ts in N.items():
            r = 1.0 if v == q else difflib.SequenceMatcher(None, v, q).ratio() if len(v) >= 4 and v[:1] == q[:1] and abs(len(v) - len(q)) <= 2 else 0
            if r >= .78 and len(ts) <= 60: hits.setdefault(q, []).extend((t, r / (1 + math.log1p(len(ts)))) for t in ts)
    best = (0, 0, [])
    for t0 in sorted({t for h in hits.values() for t, _ in h}):
        got = {q: max((v for t, v in h if t0 <= t < t0 + 90), default=0) for q, h in hits.items()}; sc = sum(got.values()); n = sum(t0 <= t < t0 + 90 for h in hits.values() for t, _ in h); sc += .04 * min(n, 10)
        if sc > best[1]: best = (t0, sc, [q for q, v in got.items() if v])
    return best

def match(posts, all_streams, words=None, most=4):
    """posts: viral entries about a streamer. Returns the places in original streams, surest first."""
    out = []; tried = {}
    for p in posts:
        text = f"{p.get('title', '')} {p.get('description', '')}"; want = keywords(words or text)
        if not want: continue
        near = [s for s in all_streams if s["who"] == p["who"] and (words or -86400 * 1.5 < p["posted"] - s["posted"] < 86400 * 7)]
        near.sort(key=lambda s: (-sum(k in s["title"].lower() for k in want), abs(p["posted"] - s["posted"])))
        for s in near[:most if words else 2]:
            if s["id"] not in tried: tried[s["id"]] = captions(s["id"])
            segs = tried[s["id"]]
            if not segs: continue
            place = [k for k in want if k in s["title"].lower()]; inside = [k for k in want if k not in place]
            if not inside: continue
            t, c, found = locate(segs, inside)
            if c > .3: out.append({"post": p.get("url"), "views_per_hour": p.get("views_per_hour"), "stream": s, "url": f"https://www.youtube.com/watch?v={s['id']}&t={int(t)}s", "time": round(t, 1), "confidence": round(c + .5 * bool(place), 2), "words": found + place})
            if words and c > .3: break
    return sorted(out, key=lambda m: -m["confidence"])

def posts_about(niche="mixed", days=10):
    f = TEMP / "viral_all.json"; pool = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []; r = []
    for p in pool:
        for q in config()["original_streams"]:
            if (p.get("creator") in q["profiles"] or re.search(q["words"], f"{p['title']} {p['description']}")) and p["hours_old"] < 24 * days and niche in ("mixed", p.get("niche"), None): r.append({**p, "who": q["name"]}); break
    return r[:25]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(); ap.add_argument("--words"); ap.add_argument("--who", default="Speed"); ap.add_argument("--streams", action="store_true"); a = ap.parse_args(); t0 = time.time(); S = streams(only=[a.who] if a.words else None)
    if a.streams:
        for s in S: print(f"{s['id']}  {s['who']:10s} {hms(s['duration'])}  {(time.time() - s['posted']) / 86400:4.0f} days  {s['title'][:80]}")
        sys.exit()
    P = [{"who": a.who, "posted": time.time(), "url": None}] if a.words else posts_about(); print(f"{len(P)} viral posts about these streamers, {len(S)} original streams"); M = match(P, S, a.words); TEMP.mkdir(exist_ok=True); (TEMP / "radar_matches.json").write_text(json.dumps(M, ensure_ascii=False, indent=1), encoding="utf-8")
    for m in M: print(f"confidence {m['confidence']:.2f}  {hms(m['time'])} in \"{m['stream']['title'][:60]}\"  words: {', '.join(m['words'])}\n    {m['url']}\n    viral post: {m['post']}")
    print(f"{len(M)} matches ({time.time() - t0:.0f}s) -> temp/radar_matches.json")
