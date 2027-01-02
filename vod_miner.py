"""Finds the best moments of a long YouTube stream without downloading the video.
   python vod_miner.py "URL"              captions, chapters, replay heatmap, comments -> temp/candidates.json
   python vod_miner.py "URL" --allow-audio    no captions? also fetch the smallest audio (about 150 MB for 7 hours)
   python vod_miner.py "URL" --peaks 12      only the places viewers replayed most, 12 to 22 s each; fetch_vault.py --stream stores them in the vault
   python vod_miner.py --slices plans/a.json plans/b.json   fetch only those parts in 1080p, render to output/, clean up"""
import argparse, json, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools")); TEMP = ROOT / "temp"
sys.stdout.reconfigure(encoding="utf-8")
from common import ytdlp
hms = lambda t: f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{int(t % 60):02d}"

def yt(*a, timeout=900):
    c, o, e = ytdlp("--no-playlist", "--retries", "20", "--socket-timeout", "20", *a, timeout=timeout); return c, o + e

PEAKS, GAP, SHORT, LONG = 12, 90, 12, 22                                   # so many places of one stream, so far apart, each so long (user, 2027-01-01)
def video_id(url):
    m = re.search(r"(?:v=|youtu\.be/|live/|shorts/)([\w-]{11})(?![\w-])", str(url)) or re.fullmatch(r"([\w-]{11})", str(url)); return m and m[1]

def spot(segs, lo, hi):
    """The liveliest 12 to 22 s between lo and hi that start and end with a sentence of the captions: (start, end, its words), or None when hardly anybody speaks there."""
    import auto_director as director
    best = None
    for i, q in enumerate(segs):
        if not lo <= q["start"] <= hi - SHORT: continue
        W = [w for s in segs[i:i + 40] for w in s["words"] if q["start"] <= w["s"] < min(hi, q["start"] + LONG)]; ends = [s["start"] for s in segs[i + 1:i + 40] if q["start"] + SHORT <= s["start"] <= min(hi, q["start"] + LONG)]
        if len(W) < 12: continue
        b = ends[-1] if ends else min(hi, q["start"] + LONG); ws = [w for w in W if w["s"] < b]; tx = director.text(ws)
        if director.blocked(tx) or tx.count("[Music]") > 2: continue
        v = sum(director.react(w["w"]) for w in ws) + .15 * min(len(ws), 60)
        if best is None or v > best[0]: best = (v, q["start"], b, tx)
    return best and best[1:]

def peaks(info, segs, most=PEAKS, gap=GAP, used=()):
    """[(start, end, how strongly it was replayed, words)], the most replayed first, at least `gap` seconds apart. YouTube cuts every video into a hundred parts, so a part of a four-hour stream
    lasts over two minutes: the captions say where in it something happens. [] when YouTube shows no replay graph."""
    dur = float(info.get("duration") or 0); out = []
    for h in sorted(info.get("heatmap") or [], key=lambda h: -h["value"]):
        if len(out) >= most: break
        a, b = h["start_time"], h["end_time"]
        if b <= .03 * dur or h["value"] <= 0: continue                     # an opening is replayed whatever is in it
        free = [(a - 4, b + 4)]                                            # what lies too close to an earlier pick, or was used before, goes
        for x, y in [(p[0] - gap, p[1] + gap) for p in out] + [(u["start"] - 20, u["end"] + 20) for u in used]: free = [q for p, r in free for q in ((p, min(r, x)), (max(p, y), r)) if q[1] - q[0] >= SHORT]
        found = [s for s in (spot(segs, max(0, p), min(dur, r)) for p, r in free) if s] if segs else []
        if not found and not segs and free: p, r = max(free, key=lambda q: q[1] - q[0]); m = (p + r) / 2; n = min(LONG, r - p) / 2; found = [(max(0, m - n), m + n, "")]
        if found: s, e, t = max(found, key=lambda f: len(f[2])); out.append((round(s, 2), round(e, 2), round(h["value"], 3), t))
    return out

GONE = ((r"private video|is private|has been removed|no longer available|video unavailable|account.{0,40}terminated|not available", "the video is private or gone"), (r"members[- ]only|join this channel", "the video is for members only"),
        (r"confirm your age|age[- ]restricted|inappropriate for some", "the video has an age limit"), (r"will begin in|premieres in|has not started|live event has ended", "the stream is not there to watch yet"))
def silent(said):
    """Why YouTube gave no details, from what yt-dlp said: a reason that stays, the word that it refused this machine, or just that it gave none."""
    if re.search(r"(?i)not a bot|\b429\b|too many requests", said): return 'YouTube refused this machine ("confirm you\'re not a bot")'
    return next((w for p, w in GONE if re.search(p, said, re.I)), "YouTube did not describe this stream")

def stream(url, most=PEAKS, used=()):
    """(moments of one stream in the form auto_director.plan takes, where they come from: "most replayed" or "captions")."""
    import score_windows as sw, viral_radar as radar
    vid = video_id(url)
    if not vid: sys.exit("That is not a link to one video.")
    segs = radar.captions(vid) or []; f = TEMP / f"radar/{vid}.info.json"
    if not f.exists(): raise RuntimeError(silent(radar.SAID.get(vid) or ""))
    info = json.loads(f.read_text(encoding="utf-8")); used = [u for u in used if u["video"] == vid]
    import tube_proxy
    if tube_proxy.on(): import fastslice; fastslice.seed(f"https://www.youtube.com/watch?v={vid}", info)
    elif not info.get("heatmap"):                                            # a graph may have appeared since the details were kept
        import fastslice
        new = fastslice.info(f"https://www.youtube.com/watch?v={vid}").get("heatmap")
        if new: info["heatmap"] = new; f.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    got = peaks(info, segs, most, used=used); how = "most replayed"
    if not got and segs:                                                   # no graph: shouting, reactions and fast talk in the captions
        how = "captions"
        for c in sw.score(3 * most, vid)["candidates"]:
            s = spot(segs, max(0, c["hot"][0] - 10), c["hot"][1] + 10)
            if s and len(got) < most and all(s[0] - p[1] >= GAP or p[0] - s[1] >= GAP for p in got) and not any(u["start"] - 20 < s[1] and s[0] < u["end"] + 20 for u in used): got.append((round(s[0], 2), round(s[1], 2), c["score"], s[2]))
    q = next((q for q in radar.config()["original_streams"] if (info.get("uploader_id") or "-").lower() in q["channel"].lower()), {}); name = info.get("channel") or info.get("uploader") or ""
    return [{"video": vid, "who": q.get("name") or name, "full": q.get("full_name") or name, "stream": info.get("title") or "", "posted": info.get("timestamp") or 0, "url": f"https://www.youtube.com/watch?v={vid}", "start": a, "end": b, "score": v, "text": t, "why": {how: v}} for a, b, v, t in got], how

def fetch(url, audio, comments):
    TEMP.mkdir(exist_ok=True); vid = re.search(r"(?:v=|youtu\.be/|live/|shorts/)([\w-]{11})", url)
    if not vid: sys.exit("That is not a link to one video. It should look like https://www.youtube.com/watch?v=XXXXXXXXXXX")
    old = TEMP / "vod.info.json"
    if old.exists() and json.loads(old.read_text(encoding="utf-8")).get("id") != vid[1]:
        for f in [*TEMP.glob("vod*"), *TEMP.glob("com.*"), TEMP / "transcript.json", TEMP / "candidates.json"]: f.unlink(missing_ok=True)
    if not old.exists():
        c, o = yt("--write-auto-subs", "--write-subs", "--sub-lang", "en", "--sub-format", "vtt", "--write-info-json", "--skip-download", "-o", "temp/vod", url)
        if not old.exists(): sys.exit("YouTube did not return the video details:\n" + o[-800:])
    info = json.loads(old.read_text(encoding="utf-8"))
    if comments and not (TEMP / "com.info.json").exists():                 # viewers often post times of funny moments
        c, _ = yt("--skip-download", "--write-comments", "--write-info-json", "--extractor-args", f"youtube:max_comments={comments},{comments},0,0;comment_sort=top", "-o", "temp/com", url, timeout=300)
        if c is None: print("Comments took too long, going on without them.")
    import score_windows as sw
    vtt = TEMP / "vod.en.vtt"
    if vtt.exists():
        segs = sw.parse_vtt(vtt); (TEMP / "transcript.json").write_text(json.dumps({"source": "youtube captions", "segments": segs}, ensure_ascii=False), encoding="utf-8"); (TEMP / "captions").mkdir(exist_ok=True); shutil.copyfile(TEMP / "transcript.json", TEMP / f"captions/{info['id']}.json")
    elif not (TEMP / "transcript.json").exists():
        sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in info["formats"] if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
        if not audio: sys.exit(f"No English captions on this video. The smallest audio is about {min([s for s in sizes if s] or [0]) / 1e6:.0f} MB. Add --allow-audio to download it.")
        c, o = yt("-f", "worstaudio", "-o", "temp/vod_audio.m4a", url, timeout=7200)
        if c: sys.exit(o[-800:])
        subprocess.run([sys.executable, "tools/transcribe.py", "temp/vod_audio.m4a", "--lang", "en"], cwd=ROOT, check=True); (ROOT / "work/vod_audio.json").replace(TEMP / "transcript.json")
    used = sum(f.stat().st_size for f in TEMP.iterdir() if f.is_file() and f.suffix in (".vtt", ".m4a") or f.name.endswith("info.json"))
    return sw.score(), used

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("url", nargs="?"); ap.add_argument("--allow-audio", action="store_true"); ap.add_argument("--comments", type=int, default=300); ap.add_argument("--slices", nargs="+"); ap.add_argument("--preview", action="store_true", help="also save a small 480p copy"); ap.add_argument("--keep", action="store_true", help="keep the downloaded parts")
    ap.add_argument("--peaks", type=int, nargs="?", const=PEAKS, help="only the most replayed places, at most 12"); a = ap.parse_args(); t0 = time.time()
    if a.url and a.peaks:
        M, how = stream(a.url, max(1, min(PEAKS, a.peaks))); print(f"{len(M)} places, chosen by: {how}")
        for m in M: print(f"{hms(m['start'])}-{hms(m['end'])}  {m['score']:5.2f}  {m['text'][:90]}")
        sys.exit()
    if a.url and Path(a.url).is_file():                                    # a video file on this PC: look for silent action and emotion
        import visual_emotion_miner; visual_emotion_miner.run(a.url); sys.exit()
    if a.slices:
        import slices; slices.run(a.slices, yt, a.keep, a.preview)
    elif a.url:
        r, used = fetch(a.url, a.allow_audio, a.comments)
        print(f"{r['title']}  ({hms(r['duration'])})\nsignals used: {', '.join(r['signals'])}\n")
        for c in r["candidates"]: print(f"{c['rank']:2d}. {hms(c['start'])}-{hms(c['end'])}  score {c['score']:5.2f}  {c['chapter']}  | {', '.join(c['why'])} | {', '.join(c['reactions'][:7])}")
        print(f"\nSaved temp/candidates.json. About {used / 1e6:.1f} MB of data kept, {time.time() - t0:.0f}s.")
    else: ap.print_help()
