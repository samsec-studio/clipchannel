"""Finds the stream's own on-screen boxes (weather, counters) near the edges, so the crop can stay clear of them.
An overlay keeps its edges in the same place while the camera moves. If the camera is still, everything stays put and nothing can be told."""
import json, subprocess
from functools import lru_cache
import cv2, numpy as np

SAFE_ZOOM = 1.11

@lru_cache(maxsize=None)
def boxes(src, n=24):
    """[(x0, y0, x1, y1)] in 0..1 of the source picture."""
    dur = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(src)], capture_output=True, check=True).stdout)["format"]["duration"])
    w, h = 640, 360; b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-an", "-vf", f"fps={n / max(dur, 1):.4f},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    F = np.frombuffer(b[:len(b) // (w * h) * w * h], np.uint8).reshape(-1, h, w)
    if len(F) < 8: return ()
    keep = np.mean([cv2.dilate(cv2.Canny(g, 80, 160), np.ones((3, 3))) > 0 for g in F], axis=0) >= .75
    if keep[h // 4:3 * h // 4, w // 4:3 * w // 4].mean() > .02: return ()          # still camera
    border = np.zeros((h, w), bool); border[:, :int(.2 * w)] = border[:, int(.8 * w):] = border[:int(.12 * h)] = border[int(.88 * h):] = True
    m = cv2.morphologyEx((keep & border).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 11)))
    _, _, stats, _ = cv2.connectedComponentsWithStats(m)
    return tuple((x / w, y / h, (x + bw) / w, (y + bh) / h) for x, y, bw, bh, area in stats[1:] if area >= .0012 * w * h and .03 * w <= bw <= .3 * w and bh <= .15 * h and (x < .1 * w or x + bw > .9 * w))     # stream boxes sit against a side

def inside(F):
    """The film without its black cinema bars. Their edge stays in place like a logo, but it is not one. A bar with anything written in it is no plain bar and stays."""
    m = np.percentile(F, 97, axis=0) < 30; keep = []
    for black in (m.mean(1) > .985, m.mean(0) > .985):
        n = len(black); a = int(np.argmin(black)) if not black.all() else 0; b = int(np.argmin(black[::-1])) if not black.all() else 0
        keep.append(slice(a + 4 if 3 < a < .3 * n else 0, n - b - 4 if 3 < b < .3 * n else n))
    return F[:, keep[0], keep[1]]

def logo(src, n=30):
    """Why this video cannot be shown to be free of a burned-in channel or station logo, or None when it is. In doubt, it is not."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, check=True, text=True).stdout)
    w, h = 640, 360; b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-an", "-vf", f"fps={n / max(dur, 1):.4f},scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    F = np.frombuffer(b[:len(b) // (w * h) * w * h], np.uint8).reshape(-1, h, w)
    if len(F) < 8: return "too short to check for a logo"
    F = inside(F); h, w = F.shape[1:]
    keep = np.mean([cv2.dilate(cv2.Canny(g, 40, 100), np.ones((3, 3))) > 0 for g in F], axis=0) >= .7
    if keep[h // 4:3 * h // 4, w // 4:3 * w // 4].mean() > .15: return "the picture hardly moves, so a logo cannot be ruled out"
    ys, xs = int(.2 * h), int(.22 * w)
    return "something stays fixed in a corner, like a logo" if any(keep[y:y + ys, x:x + xs].mean() > .03 for y in (0, h - ys) for x in (0, w - xs)) else None

def keep_clear(cx, found, cw):
    """Crop centre moved so a crop of width cw (share of the source width) does not reach a box on the left or right."""
    lo = max([x1 for x0, _, x1, _ in found if x0 < .2] or [0.0]); hi = min([x0 for x0, _, x1, _ in found if x1 > .8] or [1.0])
    if hi - lo < cw: return cx
    return min(max(cx, lo + cw / 2), hi - cw / 2)
