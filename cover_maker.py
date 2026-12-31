"""Short curiosity titles, and a grid cover (<video>_cover.jpg) taken from the peak moment. The renderer runs it after every video.
   python cover_maker.py output/clip.mp4 [--title "..."] [--at 5.2]"""
import argparse, json, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import cv2, numpy as np
import look, onscreen
W, H, MAX = look.W, look.H, 44
RANKING = ["Nobody ever agrees with number 1 💀", "Number 1 finished me before it ended 😭", "Nobody ever guesses number 1 right 💀"]
ABOUT = [(r"\b(fell|fall|slip\w*|miss(ed)?|broke|crash\w*|fail\w*)\b", ["He regretted it before it was over 😭", "He should never have tried that 💀"]),      # a title only promises what was said in the clip
         (r"\b(did i|should i|chat)\b|\?", ["He should never have asked that 💀", "He asked and nobody was ready 🧍"]),
         (r"\$|\bmoney\b|\bdollars?\b", ["Nobody expected this much money 💀", "Nobody was ready for that money 😭"])]
ANY = ["Nobody was ready for the ending 😭", "Watch his face before it ends 💀", "Nobody saw that ending coming 😭"]

def learned():
    """Weights written by learn_winners.py."""
    try: return json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8")).get("weights", {})
    except (OSError, ValueError): return {}

def title(kind="clip", said="", seed=0):
    pool = RANKING if kind == "ranking" else next((t for rx, t in ABOUT if re.search(rx, said, re.I)), ANY)
    k = seed % len(pool); w = learned().get("hooks", {}); return max(pool[k:] + pool[:k], key=lambda t: w.get(t, 1.0))

def grab(video, at):
    """The sharpest of five frames around the moment."""
    best = None
    for t in np.linspace(at - .2, at + .2, 5):
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
        if len(b) == W * H * 3:
            f = np.frombuffer(b, np.uint8).reshape(H, W, 3); v = cv2.Laplacian(cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (270, 480)), cv2.CV_64F).var()
            if best is None or v > best[0]: best = (v, f)
    if best is None: raise SystemExit(f"No frame at {at:.1f}s in {video}")
    return best[1].copy()

def lock(video):
    """The cover for a feed that takes no picture, only a moment of the video (Instagram's thumb_offset): the sharpest frame just after the peak, in milliseconds. Never the black end or a flash."""
    video = Path(video); side = ROOT / f"work/{video.stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, check=True, text=True).stdout); at = q.get("peak"); at = .6 * long if at is None else float(at)
    best = (-1.0, at)
    for t in np.arange(at - .1, at + .5, .1):
        if not 0 <= t < long - .8: continue
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=270:480", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        if len(b) < 129600: continue
        f = np.frombuffer(b[:129600], np.uint8).reshape(480, 270); m = f.mean()
        if 14 < m < 215: best = max(best, (float(cv2.Laplacian(f, cv2.CV_64F).var()), float(t)))
    return int(round(best[1] * 1000))

def make(video, text=None, clean=None, at=None, top=0):
    """clean: a picture without graphics, if the renderer has one. top: height of a header bar to cut away."""
    video = Path(video); side = ROOT / f"work/{video.stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    if at is None: at = q.get("peak")
    if at is None: at = .6 * float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)], capture_output=True, check=True, text=True).stdout)
    text = text or q.get("title") or title(seed=sum(map(ord, video.stem))); img = clean if clean is not None else grab(video, at)
    if top: img = img[top:]; k = H / img.shape[0]; img = cv2.resize(img, (max(W, int(img.shape[1] * k)), H), interpolation=cv2.INTER_LANCZOS4); x = (img.shape[1] - W) // 2; img = img[:, x:x + W]
    img = np.ascontiguousarray(img).copy(); words = look.EMO.sub("", onscreen.quiet(text)).split()
    cut = min(range(1, len(words)), key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:])))) if len(" ".join(words)) > 13 and len(words) > 1 else len(words)
    t = look.text_image([" ".join(q) for q in (words[:cut], words[cut:]) if q], 140); look.paste(img, t, W / 2, onscreen.LOW_Y * H)          # inside the part the profile grid shows
    out = video.with_name(video.stem + "_cover.jpg"); out.write_bytes(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()); return out

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("video"); ap.add_argument("--title"); ap.add_argument("--at", type=float); a = ap.parse_args(); print(make(a.video, a.title, at=a.at))
