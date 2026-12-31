"""Cuts a scene pack or a match clip into single camera shots of 1.5 to 5 s and keeps the clean, strong ones in the vault (user, 2026-12-31):
   raw/<channel>/shots/<id>/00.mp4 ... and index.json (title, whose footage, and what scene_indexer sees in every shot).
kdrama.from_library() makes an edit from them when YouTube refuses to answer, on this PC and on GitHub. Whole scenes with talk stay in one piece: their voices would be cut.
PySceneDetect (AdaptiveDetector) finds the camera cuts; without it kdrama's own detector does."""
import json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
SHORT, LONG, EDGE = 1.5, 5.0, .1                                           # seconds of a shot, and how far inside the cuts it stays
MOST, GOOD, ROOM = 24, 55, 3e9                                             # shots of one pack, the rating a shot needs, and the room all of them may take

def cuts(src):
    """[(start, end)] of every camera shot in seconds, or None without PySceneDetect."""
    import kdrama
    try: from scenedetect import AdaptiveDetector, SceneManager, open_video
    except ImportError: return None
    try:
        v = open_video(str(kdrama.proxy(src))); m = SceneManager(); m.auto_downscale = True; m.add_detector(AdaptiveDetector(min_scene_len=max(6, int(v.frame_rate * .4)))); m.detect_scenes(v); L = m.get_scene_list(start_in_scene=True)
        return [(a.seconds, b.seconds) for a, b in L]
    except Exception as x: print(f"  PySceneDetect could not read it ({type(x).__name__}); the built-in detector does", flush=True); return None      # noqa: BLE001 - it raises many kinds

def shots(src):
    """[(start, end)] of 1.5 to 5 s, a touch inside the cuts. A longer shot gives several."""
    import kdrama
    L = cuts(src) or [(a - EDGE, b + EDGE) for a, b in kdrama.own_cuts(src)]; out = []
    for a, b in L:
        a, b = a + EDGE, b - EDGE; n = max(1, int(np.ceil((b - a) / LONG - 1e-6)))
        if b - a >= SHORT: out += [(round(a + i * (b - a) / n, 3), round(a + (i + 1) * (b - a) / n, 3)) for i in range(n)]
    return [(a, b) for a, b in out if b - a >= SHORT - .01]

def pieces(src, folder, height=1440):
    """Writes the shots of one file, without sound: [{"file", "from", "to", "tile"}]."""
    from common import encoder
    out = []
    for a, b in shots(src):
        f = Path(folder) / f"{Path(src).stem[:40]}_{int(a * 100):05d}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{b - a:.3f}", "-an", "-vf", f"scale=-2:'min({height},ih)':flags=lanczos", *encoder(1920, 1080, 17), str(f)], check=True, capture_output=True)
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{(b - a) / 2:.3f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=300:168", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
        if len(r) == 300 * 168 * 3: out.append({"file": f, "from": a, "to": b, "tile": np.frombuffer(r, np.uint8).reshape(168, 300, 3)})
    return out

def store(files, channel, vid, title="", credit="", url="", kind="kdrama", source="", query=""):
    """The good shots of these files into the vault. Returns how many."""
    import quality_gate, r2, scene_indexer
    from concurrent.futures import ThreadPoolExecutor
    if not re.fullmatch(r"channel_[a-z]+", channel) or not re.fullmatch(r"[\w-]{4,40}", vid): return 0
    base = f"raw/{channel}/shots/{vid}/"
    if r2.exists(base + "index.json"): return 0
    files = [f for f in files if not quality_gate.local(f)]
    if not files: return 0
    if sum(s for k, s, _ in r2.listing("raw/") if "/shots/" in k) > ROOM: print("  the shot library is full", flush=True); return 0
    (ROOT / "temp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:
        L = [q for f in files for q in pieces(f, d)]; L = [q for q in L if q["tile"].mean() > 12]; kept = []
        for i in range(0, len(L), scene_indexer.SHEET):
            g = L[i:i + scene_indexer.SHEET]; said = scene_indexer.tag(scene_indexer.picture([q["tile"] for q in g], Path(d) / f"s{i}.jpg"), len(g))
            for n, q in enumerate(g, 1): kept += [{**q, **said[n]}] if n in said and said[n].get("clean") and said[n].get("rate", 0) >= GOOD else []      # not seen by the model: not kept
        kept = sorted(kept, key=lambda q: -q["rate"])[:MOST + 8]
        with ThreadPoolExecutor(3) as ex: soft = list(ex.map(lambda q: quality_gate.clean([q["file"]], marks=False), kept))
        look = [None if w else quality_gate.frame(q["file"], .7) for q, w in zip(kept, soft)]; kept, look = [q for q, p in zip(kept, look) if p is not None], [p for p in look if p is not None]      # a shot that cannot be read is no shot
        import auto_director as brain, landscape
        marked = landscape.marked([cv2.resize(p, (640, 360), interpolation=cv2.INTER_AREA) for p in look], strict=True) if kept and brain.have_key() else None
        if marked is None: print("  no shots stored: nobody could look for marks", flush=True); return 0
        kept = sorted([q for i, q in enumerate(kept) if i not in marked][:MOST], key=lambda q: (str(q["file"]), q["from"]))
        if len(kept) < 6: print(f"  only {len(kept)} clean, strong shots, so none were stored", flush=True); return 0
        for n, q in enumerate(kept): r2.put(f"{base}{n:02d}.mp4", q["file"])
        r2.put_json(base + "index.json", {"id": vid, "channel": channel, "kind": kind, "title": title[:150], "credit": credit, "url": url, "from": source, "query": query, "source": quality_gate.facts(files), "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "shots": [{"file": f"{n:02d}.mp4", "seconds": round(q["to"] - q["from"], 2), **{k: q[k] for k in ("rate", "feeling", "action", "frame") if k in q}} for n, q in enumerate(kept)]})      # last, so that a broken upload is never used
    print(f"  {len(kept)} single shots kept in the vault", flush=True); return len(kept)

def library(channel, kind="kdrama"):
    """The packs in the vault, oldest first; sources that did well come up sooner (tools/weights.py). kind: one, or several."""
    import r2, weights
    keys = [(at, k) for k, _, at in r2.listing(f"raw/{channel}/shots/") if re.fullmatch(rf"raw/{channel}/shots/[\w-]+/index\.json", k)]; got = [r2.get_json(k) for _, k in sorted(keys)]
    return weights.order([q for q in got if isinstance(q, dict) and q.get("kind") in ((kind,) if isinstance(kind, str) else kind) and re.fullmatch(r"[\w-]{4,40}", str(q.get("id")))], lambda q: q.get("from") or q.get("credit"), text=lambda q: q.get("title"))

def bring(pack, folder=None):
    """The shots of one pack on this machine."""
    import quality_gate, r2
    to = Path(folder or ROOT / "temp/slices"); to.mkdir(parents=True, exist_ok=True); out = []
    for q in pack["shots"][:MOST]:
        if not re.fullmatch(r"\d\d\.mp4", str(q.get("file"))): continue
        f = to / f"lib_{pack['id']}_{q['file'][:2]}.mp4"
        if not f.exists(): r2.get(f"raw/{pack['channel']}/shots/{pack['id']}/{q['file']}", f)
        if pack.get("source"): quality_gate.note_source(f, pack["source"])     # measured on the pack itself
        out.append(f)
    return out

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2: sys.exit("python tools/shot_slicer.py video.mp4     (shows the single shots, stores nothing)")
    for a, b in shots(sys.argv[1]): print(f"{a:7.2f} - {b:7.2f}   {b - a:.2f} s")
