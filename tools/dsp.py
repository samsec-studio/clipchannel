"""Aesthetic audio DSP, for your OWN / CC / royalty-free library only.

process() applies the popular "slowed + reverb + sub-bass" treatment to a track with one FFmpeg pass:
  - asetrate = 44100 * rate (default 0.86): slows and pitches it down (the classic slowed sound)
  - aecho: a long cathedral-style tail
  - extrastereo: a little stereo width
  - a +6 dB shelf at 85 Hz: the sub-bass
  - loudnorm to -14 LUFS, so it sits where the mixer expects it

cues() turns a track's drop and the Act-2 beat times into a sound-effect cue list for tools/mixer.mix()
(a riser/whoosh leading into the drop, a sub-bass boom ON the drop, soft transition clicks on the Act-2
cuts). The mixer already ducks everything under the dialogue envelope, so voices stay clear; this only
decides what plays and when. Onsets come from tools/beat_map (numpy), so nothing new is installed.

find_drop() listens to a whole track and says where its strongest drop is; window() keeps only the build-up before
it and what follows. slowed() is the same treatment as process() with a real hall (tools/slowed.py) instead of an echo.
outro() lets the music die away in a hall at the end of an edit instead of being cut off.

Only change music whose licence allows changes. Files in assets/audio/harvested/ are refused unless their entry in the
sound list says so (CC BY does; NoCopyrightSounds forbids it and White Bat Audio does not say): slowing a copyrighted
song does not make it yours, and a platform can still mute, claim or strike a video that uses it."""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools"))
import beat_map

OWN = ROOT / "assets/audio/trending"                            # "your own current tracks" (see tools/mixer.pick)
HARVESTED = ROOT / "assets/audio/harvested"                     # other people's work: never processed here


def chain(rate=0.86, reverb=0.34, sub_gain=6.0, sub_hz=85.0, width=1.6):
    """The FFmpeg -af filter string for the slowed + reverb + sub-bass look."""
    base = int(44100 * rate)
    return (
        f"asetrate=44100*{rate:.4f},aresample=44100,"           # slow + pitch down, then back to a normal rate
        f"aecho=0.8:0.9:60|140|420:0.5|{reverb:.2f}|{max(0.08, reverb * 0.5):.2f},"   # cathedral-ish tail
        f"extrastereo=m={width:.2f},"                           # gentle widening
        f"bass=g={sub_gain:.1f}:f={sub_hz:.0f}:w=0.7,"          # +sub_gain dB low shelf around sub_hz
        f"loudnorm=I=-14:TP=-1.5:LRA=11"                        # land at -14 LUFS
    ), base


def process(src, out, rate=0.86, reverb=0.34, sub_gain=6.0, sub_hz=85.0, width=1.6):
    """Write the treated track to <out> (mp3). Returns the path, or None on failure."""
    src, out = Path(src), Path(out)
    af, _ = chain(rate, reverb, sub_gain, sub_hz, width)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-af", af,
                        "-ar", "44100", "-b:a", "192k", str(out)], check=True, capture_output=True)
        return out
    except subprocess.CalledProcessError as x:
        print(f"DSP failed on {src.name}: {(x.stderr or b'').decode('utf-8', 'replace')[-200:]}")
        return None


def may_change(src):
    """May this track be slowed? Your own tracks yes; a harvested one only when its licence allows changes."""
    src = Path(src).resolve()
    if HARVESTED not in src.parents: return True
    f = ROOT / "assets/audio/audio_manifest.json"; T = json.loads(f.read_text(encoding="utf-8"))["tracks"] if f.exists() else {}
    return (T.get(src.relative_to(ROOT).as_posix(), {}).get("licence") or {}).get("changes") is True


LEAD, AFTER = 8.0, 14.0                                         # seconds wanted before the drop, and at least after it


def find_drop(path, lead=LEAD, after=AFTER):
    """(seconds of the strongest drop, how strong it is) of a whole track, or None when the track is too short.
    Where the sub-bass, the loudness and the number of onsets jump most and stay up. A calm piece without bass gives its biggest swell."""
    y = beat_map.load(path); S = beat_map.spectrum(y / (np.abs(y).max() + 1e-9)); f = np.fft.rfftfreq(beat_map.WIN, 1 / beat_map.SR); fps = beat_map.FPS; n = len(S)
    if n / fps < lead + after: return None
    level = lambda a, b: np.maximum(20 * np.log10(np.sqrt((S[:, (f >= a) & (f < b)] ** 2).mean(1)) + 1e-4), -60)
    sub, full = level(35, 120), level(35, 9000); flux = np.maximum(0, np.diff(np.log1p(30 * S), axis=0, prepend=np.log1p(30 * S[:1]))).mean(1); flux /= flux.mean() + 1e-9
    mean = lambda x: (lambda c: lambda a, b: (c[np.clip(b, 0, n)] - c[np.clip(a, 0, n)]) / np.maximum(1, np.clip(b, 0, n) - np.clip(a, 0, n)))(np.concatenate([[0], np.cumsum(x)]))
    q = np.arange(int(lead * fps), int(n - after * fps)); s = lambda x: int(x * fps); low, loud, busy = mean(sub), mean(full), mean(flux)
    score = np.clip(low(q, q + s(2)) - low(q - s(2), q), 0, 24) / 12 + .5 * np.clip(low(q, q + s(8)) - np.median(sub), -10, 10) / 10 + np.clip(loud(q, q + s(4)) - loud(q - s(4), q), 0, 12) / 8 + .6 * np.clip(busy(q, q + s(6)) - busy(q - s(4), q), -1, 1)
    i = int(q[np.argmax(score)]); k = np.arange(max(0, i - s(.35)), min(n, i + s(.35))); near = [t for t, _ in beat_map.kicks(path) if abs(t - i / fps) < .35]
    at = min(near, key=lambda t: abs(t - i / fps)) if near else float(k[np.argmax(flux[k])] / fps)      # on the kick itself
    return round(float(at), 3), round(float(score.max()), 2)


def save(x, out):
    """Stereo samples -> an mp3 at -14 LUFS. A punchy track loses loudness in the limiter, so it is measured and raised again."""
    import mixer
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        w = Path(d) / "raw.wav"; subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(mixer.SR), "-ac", "2", "-i", "-", "-c:a", "pcm_s16le", str(w)], input=(x / max(1e-6, np.abs(x).max()) * .9).astype(np.float32).tobytes(), check=True); gain = -14 - mixer.lufs(x / max(1e-6, np.abs(x).max()) * .9)
        for _ in range(4):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-ar", "44100", "-b:a", "192k", str(out)], check=True, capture_output=True); off = -14 - mixer.lufs(mixer.read(out))
            if abs(off) < .4: break
            gain += off * 1.3
    return out


def slowed(x, rate=.86, reverb=.34, sub=5.0):
    """Slowed and lowered to `rate`, a long cathedral reverb, more sub-bass. Samples in, samples out."""
    import slowed as tape
    y = tape.slow(x.astype(np.float32), rate); wet = tape.convolve(y, tape.hall(3.8)); wet *= np.sqrt((y ** 2).mean()) / max(1e-6, np.sqrt((wet ** 2).mean())); y = tape.tone(y * (1 - .35 * reverb) + wet * reverb)
    f = np.fft.rfftfreq(len(y), 1 / tape.SR); return np.fft.irfft(np.fft.rfft(y, axis=0) * (10 ** (sub / 20 / (1 + (f / 85) ** 4)))[:, None], len(y), axis=0).astype(np.float32)


def outro(x, seconds=1.6):
    """The end of an edit's music: the song steps back while its own hall reverb rings out, silent on the last sample."""
    import slowed as tape
    n = min(len(x), int(seconds * tape.SR))
    if n < tape.SR // 2: return x
    part = x[-min(len(x), n + 2 * tape.SR):]; wet = tape.convolve(part, tape.hall(2.6)); wet *= np.sqrt((part ** 2).mean()) / max(1e-6, np.sqrt((wet ** 2).mean())); t = np.linspace(0, 1, n, dtype=np.float32)[:, None]
    y = x.copy(); y[-n:] = x[-n:] * np.cos(np.pi / 2 * np.clip(t / .6, 0, 1)) ** 2 + wet[-n:] * .8 * np.sin(np.pi / 2 * np.clip(t / .3, 0, 1)) * (1 - t) ** .8; return y


def shape(path):
    """{"kind", "hit", "length", "low"} of one sound effect (low: its share of sub-bass): where its loudest moment is, and whether it rises to it (riser), starts with it (impact) or passes by (whoosh)."""
    import mixer
    raw = mixer.read(path); P = np.abs(np.fft.rfft(raw.mean(1))) ** 2; low = float(P[:int(150 * len(raw) / mixer.SR) + 1].sum() / (P.sum() + 1e-9)); x = np.abs(raw).max(1); n = mixer.SR // 200; e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)); e = np.convolve(e, np.ones(3) / 3, "same"); length = len(x) / mixer.SR; top = e.max() + 1e-9
    i = int(np.argmax(e)); early = int(np.argmax(e > .7 * top)); hit = (early if early < .2 * len(e) else i) / 200
    return {"kind": "riser" if hit >= .55 * length and length >= .8 else "impact" if hit <= max(.12, .15 * length) else "whoosh", "hit": round(hit, 3), "length": round(length, 3), "low": round(low, 2)}

def split(src, folder, name, quiet=-42, gap=.18):
    """Cuts one long recording of a sound pack at its silences (ffmpeg silencedetect) into single WAV files. [{"file", "kind", "hit", "length"}]."""
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-vn", "-af", f"loudnorm=I=-16:TP=-1,silencedetect=noise={quiet}dB:d={gap}", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    h = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r); end = int(h[1]) * 3600 + int(h[2]) * 60 + float(h[3]) if h else 0; at, parts = 0.0, []
    for what, t in re.findall(r"silence_(start|end): (-?[\d.]+)", r) + [("start", end)]:
        t = max(0.0, float(t))
        if what == "end": at = t
        elif at is not None: parts.append((at, t)); at = None
    out = []; folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    for i, (a, b) in enumerate((a, b) for a, b in parts if .15 <= b - a <= 12):
        f = folder / f"{re.sub(r'[^A-Za-z0-9_-]', '', name)}_{i + 1:02d}.wav"; a = max(0.0, a - .01); d = min(end, b + .08) - a
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", str(src), "-vn", "-af", f"afade=t=in:d=0.004,afade=t=out:st={max(0, d - .06):.3f}:d=0.06", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(f)], check=True, capture_output=True); q = shape(f)
        out.append({"file": f.name, **q})
    return out

SYNTH = {   # made by FFmpeg alone: a sine that falls for the drop, noise that swells for the rise and passes by for the whoosh
    "impact": "aevalsrc='0.95*sin(2*PI*(34*t+13*(1-exp(-5*t))))*exp(-2.1*t)':d=1.8:s=48000,alimiter=limit=0.89,afade=t=in:d=0.002,afade=t=out:st=1.5:d=0.3",
    "whoosh": "anoisesrc=d=0.9:c=pink:r=48000:a=0.9:seed=7,highpass=f=350,lowpass=f=6500,volume='pow(sin(PI*pow(t/0.9,0.8)),2.4)':eval=frame,alimiter=limit=0.89",
    "riser": "anoisesrc=d=2:c=pink:r=48000:a=0.8:seed=7,highpass=f=500[n];aevalsrc='0.30*sin(2*PI*(140*t+190*t*t))':d=2:s=48000[s];[n][s]amix=inputs=2:normalize=0,volume='pow(t/2,2.3)':eval=frame,alimiter=limit=0.89,afade=t=out:st=1.985:d=0.015"}
def synth(kind, out):
    """A clean sub-bass drop, whoosh or riser without any download."""
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True); subprocess.run(["ffmpeg", "-y", "-v", "error", "-filter_complex", SYNTH[kind] + ",aformat=channel_layouts=stereo[o]", "-map", "[o]", "-ar", "48000", "-c:a", "pcm_s16le", str(out)], check=True, capture_output=True); return out

def onsets(path):
    """{'drop': seconds, 'beats': [...], 'hits': [...], 'bpm': n} from the numpy beat_map (no scipy)."""
    b = beat_map.beats(path)
    drop = b.get("drop_time")
    if drop is None:
        drops = b.get("drops") or []
        drop = max(drops, key=lambda d: d.get("db", 0))["t"] if drops else None
    return {"drop": drop, "beats": b.get("beat_times", []), "hits": [t for t, _ in beat_map.hits(path)], "bpm": b.get("bpm")}


def snap(drop, strong=(), slow_cuts=(), seed=0):
    """The effects of a drama edit, each with its measured hit point exactly on its moment: a riser that ends on the drop, a big hit and a sub-bass drop on it, a quiet
    sub-bass impact on the (at most three) hardest cuts of Act 2, soft air under the slow cuts of Act 1. seed: another edit gets other sounds. [(time, sound, level)] for mixer.effects."""
    import mixer
    L = mixer.studio(); one = lambda own, extra, k: (own + extra)[(seed // k) % len(own + extra)]
    out = [(drop, {**one(L["riser"], [q for q in L["studio_risers"] if 1.5 <= q["hit"] <= 6.5], 1), "riser": True}, -13), (drop, one(L["cinematic"], [q for q in L["studio_impacts"] if q.get("low", 0) >= .3 and .8 <= q["length"] <= 4.5], 7), -8), (drop, L["sub_drop"][0], -8)]
    out += [(t, L["sub_drop"][0], -19) for t in [t for t in strong if t > drop + .5][:3]]; air = L["whoosh_slow"] + [q for q in L["studio_whooshes"] if .5 <= q["length"] <= 1.6 and .1 <= q["hit"]]
    return out + [(t, air[(seed + i) % len(air)], -21) for i, t in enumerate(slow_cuts)]

def cues(drop, act2_beats=(), *, riser_lead=1.0, click_level=-16.0, boom_level=-4.0, riser_level=-8.0, max_clicks=8):
    """Sound-effect cues (at, name, level) for tools/mixer.mix(), given the music drop and the Act-2 cut times.
    Uses only effects that exist in assets/audio/library.json. Every one is ducked under dialogue by the mixer."""
    out = []
    if drop is not None:
        out.append((round(max(0.0, drop - riser_lead), 3), "riser_1s", riser_level))   # riser_1s peaks 0.8s after its start
        out.append((round(drop, 3), "sub_drop", boom_level))                            # sub-bass impact on the drop
    for t in list(act2_beats)[:max_clicks]:
        out.append((round(float(t), 3), "glitch", click_level))                         # subtle transition click on an Act-2 cut
    return sorted(out)


def _library(yes):
    """Treat every track in assets/audio/trending/ (your own) in place-safe fashion, writing *_sr.mp3 beside it."""
    tracks = [p for p in sorted(OWN.glob("*")) if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg") and not p.stem.endswith("_sr")]
    if not tracks:
        print(f"No tracks in {OWN.relative_to(ROOT)} to process."); return 0
    for p in tracks:
        print(f"  {p.name}" + ("" if yes else "  (dry run)"))
        if yes:
            o = process(p, p.with_name(p.stem + "_sr.mp3"))
            if o:
                info = onsets(o)
                print(f"    -> {o.name}  drop={info['drop']}  bpm={info['bpm']}")
    print("Run again with --yes to write the treated copies." if not yes else "Done.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?", help="one track to treat; omit to walk assets/audio/trending/")
    ap.add_argument("--out", help="output path for a single track (default: <name>_sr.mp3)")
    ap.add_argument("--rate", type=float, default=0.86)
    ap.add_argument("--yes", action="store_true", help="actually write files when walking the library")
    a = ap.parse_args()
    if a.src:
        p = Path(a.src)
        if not may_change(p):
            sys.exit("Refusing: that track is under assets/audio/harvested/ and its licence does not allow changes. Use your own tracks or CC BY ones.")
        o = process(p, a.out or p.with_name(p.stem + "_sr.mp3"), a.rate)
        if not o:
            sys.exit(1)
        info = onsets(o)
        print(f"{o}  drop={info['drop']}  bpm={info['bpm']}  hits={len(info['hits'])}")
    else:
        sys.exit(_library(a.yes))
