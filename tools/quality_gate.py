"""Only sharp, popular and clean footage gets into the vault (user, 2026-12-31). Three questions, the numbers are in config/vault_sources.json ("quality"):
source(info)  before a download: at least 1080 lines, and a stream of 2500 kbit/s or more
proof(info)   before a download: people replay a part of it (YouTube's heatmap, without the opening, which is replayed whatever is in it), or many watch it every day
clean(files)  before an upload: no small picture inside a frame, no soft or enlarged picture, no added logo, name or subtitle
Each gives "" or the reason in a few words. Nothing is cropped or hidden to get past it."""
import json, subprocess, time
from datetime import datetime, timezone
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent
RULES = {"min_height": 1080, "min_kbps": 2500, "heat_peak": .75, "views_a_day": 1000, "min_detail": .28, "reddit_score": 1000, "reddit_ratio": .88}
SKIP = .06                                                                 # the opening of a video, as in auto_director.hot_window

def rules(): f = ROOT / "config/vault_sources.json"; return {**RULES, **(json.loads(f.read_text(encoding="utf-8")).get("quality", {}) if f.exists() else {})}

def source(info):
    """Why this video is not sharp enough at its source, or ""."""
    r = rules(); V = [f for f in info.get("formats") or [] if f.get("vcodec") not in (None, "none") and (f.get("height") or 0) >= r["min_height"] and (f.get("dynamic_range") or "SDR") == "SDR"]
    if info.get("formats") is None and (info.get("height") or 0) >= r["min_height"]: V = [info]
    if not V: return f"no version with {r['min_height']} lines (offered: {max((f.get('height') or 0 for f in info.get('formats') or [info]), default=0)})"
    best = max(float(f.get("tbr") or f.get("vbr") or 0) for f in V); return "" if best >= r["min_kbps"] else f"only {best:.0f} kbit/s, needs {r['min_kbps']}"

def views_a_day(info, now=None):
    day = info.get("timestamp") or (datetime.strptime(info["upload_date"], "%Y%m%d").replace(tzinfo=timezone.utc).timestamp() if info.get("upload_date") else None)
    return float(info.get("view_count") or 0) / max(1.0, ((now or time.time()) - day) / 86400) if day else 0.0

def proof(info, now=None):
    """Why nobody has shown yet that this video holds people, or ""."""
    r = rules(); dur = float(info.get("duration") or 0); H = [float(h.get("value") or 0) for h in info.get("heatmap") or [] if h.get("start_time", 0) >= SKIP * dur]; peak = max(H, default=0.0); daily = views_a_day(info, now)
    return "" if peak >= r["heat_peak"] or daily >= r["views_a_day"] else f"no proof that people like it (replay peak {peak:.2f}, {daily:.0f} views a day)"

def popular(post):
    """The same for a Reddit post."""
    r = rules(); return (post.get("score") or 0) >= r["reddit_score"] and (post.get("upvote_ratio") or 0) >= r["reddit_ratio"]

def length(f): return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip() or 0)

def frame(f, t):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(f), "-frames:v", "1", "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease:flags=area,pad=1920:1080:-1:-1", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.uint8).reshape(1080, 1920, 3) if len(r) == 1920 * 1080 * 3 else None

def detail(img):
    """How much of the fine detail of a true 1080p picture is there: the finest band of the picture against the next one, on its most detailed parts. Dark and calm film shots gave 0.33 and more,
    copies enlarged from 480 lines 0.25 to 0.32, so the soft ones among them get past it (source() is the first net). A plain Laplacian number would call every soft-lit film blurry."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)[120:960, 120:1800].astype(np.float32); a, b, c = (cv2.GaussianBlur(g, (0, 0), s) for s in (.8, 1.6, 3.2)); L = cv2.Laplacian(g, cv2.CV_32F); T = []
    for y in range(0, 840, 120):
        for x in range(0, 1680, 160): s = np.s_[y:y + 120, x:x + 160]; T.append(((b - c)[s].var(), (g - a)[s].var() / ((a - b)[s].var() + 1e-3), L[s].var()))
    T.sort(key=lambda q: -q[0]); best = T[:12]; return float(np.median([q[1] for q in best])) if np.median([q[2] for q in best]) > 1 else 0.0

def window(f):
    """The part of the picture that is not black (cropdetect): (width, height) as shares of the frame."""
    import re
    e = subprocess.run(["ffmpeg", "-hide_banner", "-t", "20", "-i", str(f), "-vf", "fps=1,cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr; q = re.findall(r"crop=(\d+):(\d+):", e); full = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", e)
    return (int(q[-1][0]) / int(full[1]), int(q[-1][1]) / int(full[2])) if q and full else (1.0, 1.0)

def clean(files, marks=True, spans=None):
    """Why this footage may not go into the vault, or "". marks=False: the creator's own upload, whose graphics are the creator's. spans: {file: (from, to)} when only a part of a file is used."""
    files = [Path(f) for f in files]; r = rules(); pics = []; spans = {Path(k): v for k, v in (spans or {}).items()}
    for f in files:
        a, b = spans.get(f) or (0.0, length(f))
        if b - a > 6:                                                      # one short dark shot looks like a black frame
            w, h = window(f)
            if w < .9 or h < .70: return "a small picture inside a frame"
        n = max(1, min(8, round(12 / len(files)))); pics += [p for p in (frame(f, a + (b - a) * (i + .5) / n) for i in range(n)) if p is not None and p.mean() > 10]
    if not pics: return "nothing to see in it"
    sharp = float(np.percentile([detail(p) for p in pics[:16]], 70))
    if sharp < r["min_detail"]: return f"a soft or enlarged picture ({sharp:.2f}, needs {r['min_detail']:.2f})"
    if marks:
        import auto_director as brain, landscape
        if not brain.have_key(): return "nobody could look for logos and subtitles"
        T = [cv2.resize(p, (640, 360), interpolation=cv2.INTER_AREA) for p in pics[:12]]; bad = landscape.marks(T, strict=True)
        if bad is None: return "nobody could look for logos and subtitles"
        if len(bad) >= max(1, min(2, len(T) // 4 + 1)): return "a logo, a name or subtitles on the picture"
    return ""
