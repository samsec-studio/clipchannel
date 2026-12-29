"""Sorts the music by mood and picks a track for a style.
   python mood_matcher.py            tags every track -> config/music_tags.json
Put more free (CC0) tracks into assets/audio/music_tension/ or assets/audio/music/ and run it again."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import beat_map
TAGS = ROOT / "config/music_tags.json"; DIRS = ["assets/audio/music_tension", "assets/audio/music"]
WANT = {"cinematic_drama": {"bpm": (75, 105), "bright": "dark/warm", "bass": "any"}, "football_aura": {"bpm": (130, 155), "bright": "any", "bass": "heavy"}, "streamer_hype": {"bpm": (130, 155), "bright": "any", "bass": "heavy"}}

def tag(p):
    b = beat_map.beats(p); y = beat_map.load(p); S = beat_map.spectrum(y / (np.abs(y).max() + 1e-9)); f = np.fft.rfftfreq(beat_map.WIN, 1 / beat_map.SR); P = (S ** 2).sum(0)
    c = float((P * f).sum() / P.sum()); low = float(P[(f > 30) & (f < 160)].sum() / P.sum())
    return {"file": p.relative_to(ROOT).as_posix(), "bpm": b["bpm"], "spectral_centroid": round(c), "bright": "dark/warm" if c < 1400 else "bright", "bass_share": round(low, 3), "bass": "heavy" if low > .35 else "light", "drop_time": b["drop_time"], "duration": b["duration"]}

def library(again=False):
    have = {t["file"]: t for t in json.loads(TAGS.read_text(encoding="utf-8"))} if TAGS.exists() and not again else {}
    files = [p for d in DIRS if (ROOT / d).exists() for p in sorted((ROOT / d).iterdir()) if p.suffix in (".mp3", ".ogg", ".wav", ".m4a")]
    out = [have.get(p.relative_to(ROOT).as_posix()) or tag(p) for p in files]
    if [t["file"] for t in out] != list(have): TAGS.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out

def fit(t, w):
    """0 = exactly what the style asks for; bigger = further away. A track counted at half or double speed also counts."""
    lo, hi = w["bpm"]; off = min(max(0, lo - b, b - hi) for b in (t["bpm"], t["bpm"] * 2, t["bpm"] / 2))
    return off / 10 + (w["bright"] != "any" and t["bright"] != w["bright"]) + (w["bass"] != "any" and t["bass"] != w["bass"])

def choose(preset, quiet=True):
    """Path of the best track for a style, or None when there is no preference."""
    w = WANT.get(preset); L = library()
    if not w or not L: return None
    best = min(L, key=lambda t: fit(t, w))
    if not quiet and fit(best, w) > 0: print(f"music: no track is really right for {preset} ({w['bpm'][0]}-{w['bpm'][1]} BPM, {w['bright']}, bass {w['bass']}); closest is {Path(best['file']).name}")
    return str(ROOT / best["file"])

if __name__ == "__main__":
    for t in library(again=True): print(f"{Path(t['file']).name:<24} {t['bpm']:>6} BPM  {t['spectral_centroid']:>5} Hz ({t['bright']:<9}) bass {t['bass_share']:.2f} ({t['bass']})  drop {t['drop_time']}")
    for p, w in WANT.items(): b = min(library(), key=lambda t: fit(t, w)); print(f"{p:<16} -> {Path(b['file']).name}" + ("" if fit(b, w) == 0 else "  (closest only, does not really fit)"))
