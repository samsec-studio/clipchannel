"""Sorts the music by mood and picks a track for a style.
   python mood_matcher.py            tags every track -> config/music_tags.json
Put more free (CC0) tracks into assets/audio/music_tension/ or assets/audio/music/ and run it again."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import beat_map
TAGS = ROOT / "config/music_tags.json"; DIRS = ["assets/audio/music_tension", "assets/audio/music"]
OWN, OWN_TAGS = "assets/audio/trending", ROOT / "temp/trending_tags.json"      # your own tracks: their names stay out of the public repository
WANT = {"cinematic_drama": {"bpm": (75, 105), "bright": "dark/warm", "bass": "any"}, "football_aura": {"bpm": (130, 155), "bright": "any", "bass": "heavy"}, "streamer_hype": {"bpm": (130, 155), "bright": "any", "bass": "heavy"}, "action_cinema": {"bpm": (130, 155), "bright": "any", "bass": "heavy"}}

def tag(p):
    b = beat_map.beats(p); y = beat_map.load(p); S = beat_map.spectrum(y / (np.abs(y).max() + 1e-9)); f = np.fft.rfftfreq(beat_map.WIN, 1 / beat_map.SR); P = (S ** 2).sum(0)
    c = float((P * f).sum() / P.sum()); low = float(P[(f > 30) & (f < 160)].sum() / P.sum())
    return {"file": p.relative_to(ROOT).as_posix(), "bpm": b["bpm"], "spectral_centroid": round(c), "bright": "dark/warm" if c < 1400 else "bright", "bass_share": round(low, 3), "bass": "heavy" if low > .35 else "light", "drop_time": b["drop_time"], "duration": b["duration"]}

def library(again=False):
    out = []
    for dirs, store in ((DIRS, TAGS), ([OWN], OWN_TAGS)):
        have = {t["file"]: t for t in json.loads(store.read_text(encoding="utf-8"))} if store.exists() and not again else {}
        files = [p for d in dirs if (ROOT / d).exists() for p in sorted((ROOT / d).iterdir()) if p.suffix in (".mp3", ".ogg", ".wav", ".m4a")]
        got = [have.get(p.relative_to(ROOT).as_posix()) or tag(p) for p in files]
        if [t["file"] for t in got] != list(have): store.parent.mkdir(exist_ok=True); store.write_text(json.dumps(got, indent=1), encoding="utf-8")
        out += got
    return out

def fit(t, w):
    """0 = exactly what the style asks for; bigger = further away. A track counted at half or double speed also counts."""
    lo, hi = w["bpm"]; off = min(max(0, lo - b, b - hi) for b in (t["bpm"], t["bpm"] * 2, t["bpm"] / 2))
    return off / 10 + (w["bright"] != "any" and t["bright"] != w["bright"]) + (w["bass"] != "any" and t["bass"] != w["bass"])

MOODS = {"streamer_hype": ("phonk_hype", "high_tension"), "football_aura": ("phonk_hype", "high_tension"), "cinematic_drama": ("emotional_slowed", "high_tension"), "action_cinema": ("high_tension", "phonk_hype")}

def harvested(preset, anchor=None, total=None):
    """The best sound of the style's moods from sound_harvester.py, or None. With the climax time, one whose drop can land on it comes first."""
    f = ROOT / "assets/audio/audio_manifest.json"
    if not f.exists(): return None
    T = [(k, t) for k, t in json.loads(f.read_text(encoding="utf-8"))["tracks"].items() if t["mood"] in MOODS.get(preset, ()) and (ROOT / k).exists()]
    def rank(q):
        t = q[1]; d = t["drop_timestamp"]; w = WANT.get(preset); r = MOODS[preset].index(t["mood"]) * .5
        if anchor is not None: r += (0 if d >= anchor else 2 + (anchor - d) / 10) + (2 if total and t["duration"] - d < total - anchor else 0)
        if w: lo, hi = w["bpm"]; r += min(max(0, lo - b, b - hi) for b in (t["bpm"], t["bpm"] * 2, t["bpm"] / 2)) / 20
        return r
    return str(ROOT / min(T, key=rank)[0]) if T else None

def safe_first():
    f = ROOT / "config/sounds.json"
    try: d = json.loads(f.read_text(encoding="utf-8")); return isinstance(d, dict) and d.get("safe_first") is True
    except (OSError, ValueError): return False

USED = ROOT / "state/music_used.json"
def turn(files):
    """The one of these tracks that was used longest ago, and a note that it is used now."""
    used = json.loads(USED.read_text(encoding="utf-8")) if USED.exists() else {}; k = min(files, key=lambda q: used.get(q, 0)); used[k] = max(used.values(), default=0) + 1
    USED.parent.mkdir(exist_ok=True); USED.write_text(json.dumps(used, indent=1), encoding="utf-8"); return k

def cleared(preset, anchor=None, total=None):
    """A song that may be used with a credit (sound_harvester.py --safe) and fits the style, or None. The good ones take turns."""
    f = ROOT / "assets/audio/audio_manifest.json"
    if not f.exists(): return None
    T = [(k, t) for k, t in json.loads(f.read_text(encoding="utf-8"))["tracks"].items() if t.get("licence") and t["mood"] in MOODS.get(preset, ()) and (ROOT / k).exists()]; slow = preset == "cinematic_drama"
    def rank(q):
        t = q[1]; d = t["drop_timestamp"]; r = MOODS[preset].index(t["mood"]) * 1.5 + (0 if (t.get("version") == "slowed") == slow else .4) - min(3, t.get("power", 0)) * .3
        if anchor is not None: r += (0 if d >= anchor else min(2, (anchor - d) / 10)) + (2 if total and t["duration"] - d < total - anchor else 0)
        return r
    T.sort(key=rank); good = [k for k, t in T if rank((k, t)) <= rank(T[0]) + 1.0][:6] if T else []; return str(ROOT / turn(good)) if good else None

def tagged():
    """{file: mood} for linked sounds, whose mood is a preset name."""
    f = ROOT / "assets/audio/audio_manifest.json"
    T = json.loads(f.read_text(encoding="utf-8"))["tracks"] if f.exists() else {}
    return {k: t["mood"] for k, t in T.items() if k.startswith(OWN + "/") and (ROOT / k).exists()}

def choose(preset, quiet=True, anchor=None, total=None, kind=None, vibe=None, energy=None):
    """Path of the best track for a style, or None when there is no preference. With the kind of video (and the vibe that was seen in it) only a song of a fitting vibe, and None when there is none: a wrong song is worse than no song."""
    import vibe_matcher
    if vibe_matcher.wanted(kind or preset, vibe) and vibe_matcher.songs():
        got = vibe_matcher.match(kind or preset, vibe, anchor, total, energy)
        if not got:
            own = [t for t in library() if vibe_matcher.ok(ROOT / t["file"], kind or preset, vibe)]
            if own: got = min(own, key=lambda t: fit(t, WANT.get(preset, {"bpm": (60, 180), "bright": "any", "bass": "any"})))["file"]
        if got: print(f"music: matched by feeling ({vibe or vibe_matcher.wanted(kind or preset)[0]}), " + ("may be used with its credit" if (vibe_matcher.songs().get(got) or {}).get("licence") else "someone else's music: a platform can mute or claim the video"))
        else: print("music: no saved song has the right feeling, so there is none")
        return str(ROOT / got) if got else None
    if safe_first():
        got = cleared(preset, anchor, total)
        if got: print("music: a song that may be used with a credit (the credit goes into the caption)"); return got
    T = tagged(); mine = sorted(k for k, mood in T.items() if mood == preset)
    if mine: print("music: your linked sound for this style (someone else's music: a platform can mute or claim the video)"); return str(ROOT / mine[0])
    w = WANT.get(preset); L = [t for t in library() if t["file"] not in T]
    if not any(t["file"].startswith(OWN + "/") for t in L):                  # your own tracks still come first
        got = harvested(preset, anchor, total)
        if got: print("music: a harvested sound (someone else's music: a platform can mute or claim the video)"); return got
    if not w or not L: return None
    own = [t for t in L if t["file"].startswith(OWN + "/")]; best = min(own or L, key=lambda t: fit(t, w))
    if own: print(f"music: your track {Path(best['file']).name} (a commercial song can be muted or claimed, and is not for sponsored posts)")
    if not quiet and fit(best, w) > 0: print(f"music: no track is really right for {preset} ({w['bpm'][0]}-{w['bpm'][1]} BPM, {w['bright']}, bass {w['bass']}); closest is {Path(best['file']).name}")
    return str(ROOT / best["file"])

if __name__ == "__main__":
    for t in library(again=True): print(f"{Path(t['file']).name:<24} {t['bpm']:>6} BPM  {t['spectral_centroid']:>5} Hz ({t['bright']:<9}) bass {t['bass_share']:.2f} ({t['bass']})  drop {t['drop_time']}")
    for p, w in WANT.items(): b = min(library(), key=lambda t: fit(t, w)); print(f"{p:<16} -> {Path(b['file']).name}" + ("" if fit(b, w) == 0 else "  (closest only, does not really fit)"))
