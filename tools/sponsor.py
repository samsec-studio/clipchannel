"""A free slot for a future sponsor, upper right (x 75-95%, y 18-35%): none of our words or badges go there.
"sponsor" in config/promo_comments.json adds a logo there and a short sound. Off until "enabled" is true."""
import json
from pathlib import Path
import numpy as np
from common import ROOT
from look import U, W, H
ZONE = (.75, .18, .95, .35)

def load():
    s = json.loads((ROOT / "config/promo_comments.json").read_text(encoding="utf-8")).get("sponsor", {})
    return s if s.get("enabled") else {}

def overlaps(box): return box[0] < ZONE[2] and box[2] > ZONE[0] and box[1] < ZONE[3] and box[3] > ZONE[1]

def path(v):
    p = Path(v); p = p if p.is_absolute() else ROOT / p
    if not p.exists(): raise SystemExit(f"Sponsor is switched on but {v} is missing.")
    return p

def logo():
    """(BGRA picture, centre x, centre y) or None."""
    v = load().get("sponsor_logo")
    if not v: return None
    from PIL import Image
    im = Image.open(path(v)).convert("RGBA"); bw, bh = (ZONE[2] - ZONE[0]) * W, (ZONE[3] - ZONE[1]) * H
    k = min(bw / im.width, bh / im.height, 2 * U); im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    print("sponsor logo is on: mark this post as a paid promotion")
    return np.array(im)[:, :, [2, 1, 0, 3]].copy(), (ZONE[0] + ZONE[2]) / 2 * W, (ZONE[1] + ZONE[3]) / 2 * H

def audio(x, rate):
    """The sponsor's sound mixed over the end (or the start) of the clip's sound."""
    s = load()
    if not s.get("sponsor_audio"): return x
    import mixer
    a = mixer.read(path(s["sponsor_audio"]))[:len(x)]; a = a * mixer.db(s.get("audio_db", -10)) / max(1e-4, np.abs(a).max())
    i = 0 if s.get("audio_at") == "start" else max(0, len(x) - len(a) - int(.4 * rate)); x = x.copy(); n = min(len(a), len(x) - i); x[i:i + n] += a[:n]
    print("sponsor sound is on: mark this post as a paid promotion")
    return x
