"""Fetches only the parts of a stream that the plans need, renders them, then deletes the parts. Used by vod_miner.py --slices."""
import concurrent.futures as cf, difflib, json, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "tools")); TMP = ROOT / "temp/slices"; PAD = 2
import quality_gate

def whole(f, seconds):
    """Did the part arrive? A broken download leaves a file with almost nothing in it."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.replace(",", " ").split()
    t = [float(x) for x in r if re.fullmatch(r"-?\d+(\.\d+)?", x)]; return len(t) > 12 and max(t) - min(t) >= .6 * seconds

def fetch(url, a, b, yt, height=1440, strict=True, easy=False):
    """(file, second of the video at its start). strict: a stream too thin for its size raises TooPoor (tools/quality_gate.py); off only for a small copy that is looked at and not used. easy: a clip of a streamer or a skit for Doomroast, for which 720 lines are enough (quality_gate.relaxed); the largest version is still the one that is taken."""
    height = quality_gate.cap(height); f, at = _fetch(url, a, b, yt, height, quality_gate.rules()["chaos_lines" if easy else "min_height"]); poor = quality_gate.poor(quality_gate.source_of(f), **quality_gate.ease(easy)) if strict else ""
    if poor: f.unlink(missing_ok=True); quality_gate.side(f).unlink(missing_ok=True); raise quality_gate.TooPoor(poor)
    return f, at

def _fetch(url, a, b, yt, height, least=1080):
    vid = re.search(r"(?:v=|youtu\.be/|live/|shorts/)([\w-]{11})", url)[1]; a, b = max(0, a - PAD), b + PAD; a = int(a); b = int(b + .99); big = height > 1440; f = TMP / f"{vid}_{a}_{b}{'_4k' if big else ''}_hd.mp4"; TMP.mkdir(parents=True, exist_ok=True)
    for g in TMP.glob(f"{vid}_*_hd.mp4"):                                   # a part we already have may cover this one
        m = re.fullmatch(r"(\d+)_(\d+)(_4k)?_hd", g.stem[12:])
        if not m or big and not m[3]: continue                             # an older, smaller copy will not do when 4K is asked for
        x, y = int(m[1]), int(m[2])
        if not quality_gate.source_of(g): continue                         # fetched before its stream was measured
        if x <= max(0, a + PAD - .5) and x <= a + 1 and y >= b - 1 and whole(g, 1.5): return g, x
    if shutil.disk_usage(ROOT).free < 5e9: sys.exit("Less than 5 GB free on this disk, so I stopped before downloading.")
    if f.exists() and not quality_gate.source_of(f): f.unlink()              # nobody measured its stream: fetched again
    if not f.exists():
        t = time.time()
        import fastslice
        try:
            fastslice.fetch(url, a, b, f, height, least)
            if not whole(f, b - a - 2 * PAD): raise RuntimeError("the part arrived broken")
        except (RuntimeError, subprocess.CalledProcessError, OSError, IndexError) as x:
            import tube_proxy
            f.unlink(missing_ok=True)
            if tube_proxy.on(): raise RuntimeError(f"no direct part: {str(x)[:200]}")      # the slower way cannot log in to the proxy, and it would cost minutes and data
            print(f"  part {a:.0f}-{b:.0f} s: using yt-dlp's slower way ({str(x)[:120]})", flush=True)
        for wait in () if f.exists() else (150, 240, 400):                  # YouTube sometimes stops sending: give up on that try and ask again
            c, o = yt("-f", f"bestvideo[height>={least}][height<={height}][ext=mp4][dynamic_range=?SDR]+bestaudio[ext=m4a]/bestvideo[height>={least}][height<={height}][dynamic_range=?SDR]+bestaudio/best[height>={least}][height<={height}]/bestvideo[width>=1900][height<={height}]+bestaudio", "--download-sections", f"*{a:.2f}-{b:.2f}", "--force-keyframes-at-cuts", "--merge-output-format", "mp4", "--write-info-json", "-o", str(f), url, "--downloader-args", "ffmpeg_i:-rw_timeout 25000000", timeout=wait)
            if f.exists() and whole(f, b - a - 2 * PAD):                    # yt-dlp encodes the part while it cuts it, so YouTube's own number for the chosen stream counts
                j = f.with_name(f.stem + ".info.json"); d = json.loads(j.read_text(encoding="utf-8")) if j.exists() else {}; j.unlink(missing_ok=True); q = next((q for q in d.get("requested_formats") or [d] if q.get("vcodec") not in (None, "none")), {})
                quality_gate.note_source(f, {"width": q.get("width") or 0, "height": q.get("height") or 0, "kbps": round(float(q.get("vbr") or q.get("tbr") or 0)), "fps": q.get("fps"), "codec": (q.get("vcodec") or "")[:4]})
                break
            f.unlink(missing_ok=True)
            f.with_name(f.name + ".part").unlink(missing_ok=True); print(f"  part {a:.0f}-{b:.0f} s: trying again", flush=True)
        if not f.exists(): sys.exit(f"Could not download {a:.0f}-{b:.0f} s:\n" + o[-900:])
        print(f"fetched {a:.0f}-{b:.0f} s: {f.stat().st_size / 1e6:.1f} MB in {time.time() - t:.0f}s", flush=True)
    return f, a

norm = lambda w: re.sub(r"[^a-z0-9$]", "", w.lower())
def words(f):
    """Words of a part: YouTube's captions know the words better, the speech model here knows the times better, so use both."""
    j = ROOT / f"work/{f.stem}.json"; vid, a, b = re.match(r"(.{11})_(\d+)_(\d+)", f.stem).groups(); yt = ROOT / f"temp/captions/{vid}.json"
    if not j.exists(): subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    d = json.loads(j.read_text(encoding="utf-8"))
    if d.get("merged") or not yt.exists(): return
    W = [w for s in d["segments"] for w in s["words"]]; Y = [{**w, "s": max(0, w["s"] - int(a) - .15), "e": 0} for s in json.loads(yt.read_text(encoding="utf-8"))["segments"] for w in s["words"] if int(a) <= w["s"] < int(b) and norm(w["w"])]
    if len(Y) < .5 * len(W): return                                        # captions missing here: keep the local words
    for m in difflib.SequenceMatcher(None, [norm(w["w"]) for w in Y], [norm(w["w"]) for w in W], autojunk=False).get_matching_blocks():
        for k in range(m.size):
            y, w = Y[m.a + k], W[m.b + k]
            if abs(y["s"] - w["s"]) < .7: y["s"], y["e"] = w["s"], w["e"]
    for i, y in enumerate(Y):                                              # keep the order, close the gaps
        if i and y["s"] <= Y[i - 1]["s"]: y["s"] = Y[i - 1]["s"] + .06
    for i, y in enumerate(Y): n = Y[i + 1]["s"] if i + 1 < len(Y) else y["s"] + .5; y["e"] = round(max(y["s"] + .05, min(n, y["e"] if y["e"] > y["s"] else y["s"] + .5)), 3); y["s"] = round(y["s"], 3)
    j.write_text(json.dumps({**d, "merged": True, "local": d["segments"], "segments": [{"start": Y[0]["s"], "end": Y[-1]["e"], "text": " ".join(w["w"] for w in Y), "words": Y}]}, ensure_ascii=False), encoding="utf-8")

def expand(p):
    """A rank can be told in parts ("parts": [[start, end], [start, end, speed]]): dead air between them is left out. Each part becomes its own segment of the same rank."""
    out = []
    for s in p["segments"]:
        if not s.get("parts"): out.append(s); continue
        for i, q in enumerate(s["parts"]):
            k = {**{x: y for x, y in s.items() if x not in ("parts", "climax_time")}, "start_time": q[0], "end_time": q[1]}
            if len(q) > 2: k["speed_ramp"] = [*s.get("speed_ramp", []), {"start": q[0], "end": q[1], "speed": q[2]}]
            if i: k["transition"] = s.get("inner_transition", "cut")
            if s.get("climax_time") is not None and q[0] <= s["climax_time"] < q[1]: k["climax_time"] = s["climax_time"]
            out.append(k)
    return {**p, "segments": out}

def fetch_all(jobs, yt, height=1440, easy=False):
    """jobs: [(url, start, end)]. Parts that are close together are downloaded as one. Returns [(file, offset)] in the same order."""
    G = []
    for i in sorted(range(len(jobs)), key=lambda i: jobs[i][:2]):
        u, a, b = jobs[i]
        if G and G[-1][0] == u and a - G[-1][2] < 7: G[-1][2] = max(G[-1][2], b); G[-1][3].append(i)
        else: G.append([u, a, b, [i]])
    with cf.ThreadPoolExecutor(2) as ex: got = list(ex.map(lambda g: fetch(g[0], g[1], g[2], yt, height, easy=easy), G))
    out = [None] * len(jobs)
    for g, (f, o) in zip(G, got):
        words(f)
        for i in g[3]: out[i] = (f, o)
    return out

def run(plans, yt, keep=False, preview=False):
    for x in plans:
        x = Path(x); p = expand(json.loads(x.read_text(encoding="utf-8"))); rank = "rank" in p["segments"][0]; s0, s1 = ("start_time", "end_time") if rank else ("start", "end"); need = []
        got = fetch_all([(s.get("source_url") or p["source_url"], s[s0], s[s1]) for s in p["segments"]], yt, p.get("height", 1440))
        for s, (f, off) in zip(p["segments"], got): s["source"], s["offset"] = str(f), off; need.append(f)
        r = ROOT / f"work/{x.stem}.json"; r = r.with_name(x.stem + ".resolved.json"); r.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(r), "--mode", "ranking" if rank else "clip", *(["--preview"] if preview else [])], cwd=ROOT, check=True)
        if not keep:
            for f in set(need): f.unlink(missing_ok=True)
