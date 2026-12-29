"""Editing presets and the colour measurements behind them. One set of definitions for the profiler, the renderer and the checker, so their numbers can be compared.
config/style_profiles.json holds the measured references and the presets made from them. A preset without references uses the starting values below, which are guesses."""
import hashlib, json, subprocess
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent; FILE = ROOT / "config/style_profiles.json"
LUMA = np.float32([.299, .587, .114]); BANDS = {"red": (0, 16), "amber": (36, 18), "cyan": (188, 26)}      # hue in degrees: middle, half width

START = {   # render: how the editor behaves. grade: direct colour changes on top of the normal look.
    "streamer_hype": {"render": {"punch_every": 3.2, "cut_every": 2.6, "step": .13, "shakes_per_10s": 1.0, "flashes": True, "music_db": [-26, -16], "vignette": 0, "hold_speed": 1.0, "transitions": ["whip", "flash", "vblur", "whip"]}, "grade": {}},
    "football_aura": {"render": {"punch_every": 5.0, "cut_every": 4.0, "step": .09, "shakes_per_10s": .5, "flashes": False, "music_db": [-23, -13], "vignette": .12, "hold_speed": .8, "transitions": ["flash", "vblur", "flash", "whip"]}, "grade": {"contrast": 1.1, "sat": .9, "cyan": 1.2, "crush": .02}},
    "cinematic_drama": {"render": {"punch_every": 7.0, "cut_every": 6.0, "step": .06, "shakes_per_10s": .2, "flashes": False, "music_db": [-24, -14], "vignette": .2, "hold_speed": .85, "transitions": ["vblur", "zoom", "vblur", "zoom"]}, "grade": {"contrast": 1.12, "sat": .78, "amber": 1.08, "crush": .03}}}

def data(): return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {"references": {}, "presets": {}}
def load(name):
    if not name: return None
    if name not in START: raise SystemExit(f"Unknown preset '{name}'. Available: {', '.join(START)}")
    p = data()["presets"].get(name, {}); s = START[name]
    return {"name": name, "measured_from": p.get("measured_from", []), "render": {**s["render"], **p.get("render", {})}, "grade": {} if p.get("targets") else s["grade"], "targets": p.get("targets")}

def _hue(c):
    """Hue in degrees and saturation 0..1 of float RGB pixels."""
    mx, mn = c.max(-1), c.min(-1); d = mx - mn; r, g, b = c[..., 0], c[..., 1], c[..., 2]; q = np.where(d < 1e-6, 1, d)
    h = np.where(mx == r, ((g - b) / q) % 6, np.where(mx == g, (b - r) / q + 2, (r - g) / q + 4)) * 60; return np.where(d < 1e-6, 0, h), np.where(mx < 1e-6, 0, d / np.maximum(mx, 1e-6))
def _near(h, band): m, w = BANDS[band]; d = np.abs((h - m + 180) % 360 - 180); return np.clip(1.5 - d / w, 0, 1)     # 1 inside the band, soft edge outside

def colour(frames):
    """frames: small BGR pictures. Everything 0..1."""
    O = []
    for f in frames:
        c = f[..., ::-1].astype(np.float32) / 255; l = c @ LUMA; h, s = _hue(c); v = c.max(-1) > .12; q = {"brightness": l.mean(), "contrast": l.std(), "shadow_level": np.percentile(l, 5), "dark_share": (l < .12).mean(), "saturation": s[v].mean() if v.any() else 0}
        for b in BANDS: w = _near(h, b) * v * (s > .12); q[b + "_saturation"] = (s * w).sum() / w.sum() if w.sum() > 20 else np.nan; q[b + "_share"] = w.mean()
        O.append(q)
    return {k: round(float(np.nanmean([q[k] for q in O])), 4) if not all(np.isnan(q[k]) for q in O) else None for k in O[0]}

def apply(c, g):
    """Colour changes on float RGB pixels: contrast, sat, crush (darker shadows), and red / amber / cyan strength."""
    l = (c @ LUMA)[..., None]; h, _ = _hue(c); s = g.get("sat", 1) * np.ones_like(h)
    for b in BANDS: s = s * (1 + (g.get(b, 1) - 1) * _near(h, b))
    p = g.get("pivot", .36); n = np.clip(p + (l - p) * g.get("contrast", 1) - g.get("crush", 0) * (1 - l) ** 4, 0, 1); return np.clip(n + (c - l) * s[..., None], 0, 1)

def solve(frames, T):
    """Find the changes that bring these frames to the measured targets. Limits keep faces natural."""
    x = np.stack([cv2.resize(f, (60, 106), interpolation=cv2.INTER_AREA) for f in frames]); c = x[..., ::-1].astype(np.float32) / 255; g = {"pivot": float((c @ LUMA).mean()), "contrast": 1.0, "crush": 0.0, "sat": 1.0, "red": 1.0, "amber": 1.0, "cyan": 1.0}; lim = {"contrast": (.82, 1.3), "sat": (.65, 1.4), "red": (.8, 1.25), "amber": (.8, 1.25), "cyan": (.7, 1.5)}
    for _ in range(8):
        m = colour((apply(c, g)[..., ::-1] * 255).astype(np.uint8))
        for k, t in (("contrast", "contrast"), ("sat", "saturation"), ("red", "red_saturation"), ("amber", "amber_saturation"), ("cyan", "cyan_saturation")):
            if T.get(t) and m.get(t): g[k] = float(np.clip(g[k] * (T[t] / m[t]) ** (.7 if k in ("contrast", "sat") else .4), *lim[k]))
        if T.get("shadow_level") is not None: g["crush"] = float(np.clip(g["crush"] + .7 * (m["shadow_level"] - T["shadow_level"]), -.05, .1))
    return {k: round(v, 3) for k, v in g.items()}

def lut(g, base="hype2.cube"):
    """The normal look plus the changes g, as one colour table, so rendering is not slower. Returns the name for ffmpeg."""
    if not g: return None
    name = f"tuned_{hashlib.md5(json.dumps([g, base], sort_keys=True).encode()).hexdigest()[:10]}.cube"; f = ROOT / "work" / name
    if not f.exists():
        L = (ROOT / "tools" / base).read_text().split("\n"); v = np.array([list(map(float, q.split())) for q in L[1:] if q.strip()], np.float32); f.parent.mkdir(exist_ok=True); f.write_text(L[0] + "\n" + "\n".join("%.5f %.5f %.5f" % tuple(q) for q in apply(v, g)))
    return f"../work/{name}"

def grab(src, times, w=108, h=192, vf=""):
    """Small pictures at the given seconds."""
    O = []
    for t in times:
        b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", str(src), "-frames:v", "1", "-vf", ",".join(q for q in (vf, f"scale={w}:{h}") if q), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, cwd=ROOT / "tools").stdout
        if len(b) == w * h * 3: O.append(np.frombuffer(b, np.uint8).reshape(h, w, 3))
    return O
