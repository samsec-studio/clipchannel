"""Makes the "slowed + reverb" version of a sound you already have. No download, no AI, no limit: as many versions as you like.
   python tools/slowed.py                                   lists the saved sounds and which already are slowed
   python tools/slowed.py assets/audio/trending/x.mp3       makes x_slowed85.mp3 next to it, beat-mapped and ready to use
   python tools/slowed.py x.mp3 --speed 0.8 --reverb 0.35 --mood kdrama_velocity
It is a sound, not a licence: the song still belongs to whoever made it, and a platform can still recognise, mute or claim it."""
import argparse, hashlib, json, subprocess, sys, tempfile
from datetime import date
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import beat_map, mixer
SR = mixer.SR; OUT = ROOT / "assets/audio/trending"

def slow(x, speed):
    """Like a record turned slower: longer and lower at once, which is what makes the sound warm."""
    n = int(len(x) / speed); at = np.arange(n) * speed; i = np.minimum(at.astype(np.int64), len(x) - 1); p = lambda k: x[np.clip(i + k, 0, len(x) - 1)]; t = (at - i)[:, None].astype(np.float32)
    a, b, c, d = p(-1), p(0), p(1), p(2)                                    # cubic interpolation between the samples
    return b + .5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))

def hall(seconds=2.6, seed=5):
    """The echo of a large soft room: noise that dies away, the high tones first, different left and right."""
    n = int(seconds * SR); rng = np.random.default_rng(seed); x = rng.normal(0, 1, (n, 2)).astype(np.float32); t = np.arange(n) / SR; out = np.zeros_like(x); f = np.fft.rfftfreq(n, 1 / SR)
    for lo, hi, life in ((150, 700, 1.0), (700, 2500, .75), (2500, 7000, .4)): out += np.fft.irfft(np.fft.rfft(x, axis=0) * ((f >= lo) & (f < hi))[:, None], n, axis=0).astype(np.float32) * np.exp(-6.9 * t / (seconds * life))[:, None].astype(np.float32)
    k = int(.022 * SR); out[k:] = out[:-k].copy(); out[:k] = 0; out[k:k + 480] *= np.linspace(0, 1, 480)[:, None]      # a short gap first, so the beat stays clear
    return out / np.sqrt((out ** 2).sum(0))

def convolve(x, h):
    n = len(x) + len(h) - 1; size = 1 << int(np.ceil(np.log2(n))); return np.fft.irfft(np.fft.rfft(x, size, axis=0) * np.fft.rfft(h, size, axis=0), size, axis=0)[:len(x)].astype(np.float32)

def tone(x):
    """A little more low end, slightly soft on top."""
    f = np.fft.rfftfreq(len(x), 1 / SR); gain = 10 ** ((2.5 / (1 + (f / 110) ** 2) - 2.5 / (1 + (7000 / np.maximum(f, 1)) ** 2)) / 20); return np.fft.irfft(np.fft.rfft(x, axis=0) * gain[:, None], len(x), axis=0).astype(np.float32)

def process(x, speed=.85, reverb=.28):
    y = slow(x.astype(np.float32), speed); wet = convolve(y, hall()); wet *= np.sqrt((y ** 2).mean()) / max(1e-6, np.sqrt((wet ** 2).mean()))
    y = tone(y * (1 - .35 * reverb) + wet * reverb); return y / max(1e-6, np.abs(y).max()) * .9

def make(src, speed=.85, reverb=.28, mood=None):
    """The new file and its entry in the sound list."""
    import sound_harvester as sh
    src = Path(src) if Path(src).is_absolute() else ROOT / src
    if not .6 <= speed < 1: raise SystemExit("--speed goes from 0.6 to 0.99")
    if not 0 <= reverb <= .8: raise SystemExit("--reverb goes from 0 to 0.8")
    D = sh.manifest(); old = D["tracks"].get(src.relative_to(ROOT).as_posix(), {}) if src.is_relative_to(ROOT) else {}
    if "slowed" in f"{src.stem} {old.get('title', '')}".lower(): raise SystemExit("This one is slowed already.")
    OUT.mkdir(parents=True, exist_ok=True); out = OUT / f"{src.stem}_slowed{round(speed * 100)}{'' if reverb == .28 else f'r{round(reverb * 100)}'}.mp3"
    y = process(mixer.read(src), speed, reverb)
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "raw.wav"; subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s16le", str(w)], input=y.astype(np.float32).tobytes(), check=True); sh.level(w, out)
    info = beat_map.beats(out); outline = sh.print_of(out); drop = sh.drop_with_room(info, outline)
    if old.get("drop_timestamp"):                                           # the drop moves with the speed: take the kick nearest to where it must be now
        due = old["drop_timestamp"] / speed; near = [t for t, _ in beat_map.kicks(out) if abs(t - due) < .2]; drop = min(near, key=lambda t: abs(t - due)) if near else round(due, 3)
    D["tracks"][out.relative_to(ROOT).as_posix()] = {"id": hashlib.md5(out.name.encode()).hexdigest()[:8], "mood": mood or old.get("mood", "kdrama_velocity"), "duration": info["duration"], "bpm": info["bpm"], "beat_timestamps": info["beat_times"], "hits": [t for t, _ in beat_map.hits(out)],
        "drop_timestamp": drop, "source": old.get("source", ""), "made_from": src.name, "title": (old.get("title") or src.stem) + " (slowed + reverb, made here)", "added": date.today().isoformat(), "outline": outline.tolist()}
    sh.MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8"); return out, info, drop

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track", nargs="?"); ap.add_argument("--speed", type=float, default=.85); ap.add_argument("--reverb", type=float, default=.28); ap.add_argument("--mood"); a = ap.parse_args()
    if not a.track:
        import sound_harvester as sh
        for k, t in sh.manifest()["tracks"].items():
            if (ROOT / k).exists() and t["mood"] != "sfx_pack": print(f"  {'slowed ' if 'slowed' in (k + t.get('title', '')).lower() else '       '} {t['mood']:<17} {k}")
        sys.exit()
    out, info, drop = make(a.track, a.speed, a.reverb, a.mood); print(f"{out.relative_to(ROOT).as_posix()}: {info['duration']:.1f}s, {info['bpm']} BPM, drop at {drop}s")
