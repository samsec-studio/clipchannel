"""Sound: speech at -14 LUFS, music at -26 under speech and -16 in the gaps, effects on their exact frame, whole clip at -14 LUFS."""
import json, re, subprocess
from pathlib import Path
import numpy as np
import beat_map
from routing import ClipRejectedError

ROOT = Path(__file__).resolve().parent.parent; AUDIO = ROOT / "assets/audio"; SR = 48000
db = lambda x: 10 ** (x / 20)

def read(src, start=None, dur=None, speed=1.0):
    """Stereo sound of a file. A video without a sound track is silence of the right length; damaged sound is repaired as far as it goes (common.pcm)."""
    import common; b = common.pcm(src, ["-ac", "2", "-ar", str(SR)], ["-ss", f"{start:.4f}", "-t", f"{dur:.4f}"] if start is not None else [], f"atempo={speed}" if abs(speed - 1) > .001 else "")
    if not b and dur and not common.has_sound(src): return np.zeros((int(dur / speed * SR), 2), np.float32)
    return np.nan_to_num(np.frombuffer(b[:len(b) // 8 * 8], np.float32)).reshape(-1, 2).copy()

def lufs(x):
    if len(x) < SR * .5: x = np.tile(x, (int(SR * .5 / max(1, len(x))) + 1, 1))
    o = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", "ebur128", "-f", "null", "-"], input=x.astype(np.float32).tobytes(), capture_output=True).stderr.decode("utf8", "ignore")
    v = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", o); return float(v[-1]) if v and v[-1] != "-inf" else -70.0

def pick(anchor, total, want="auto"):
    """Track whose main drop can land on the anchor time. Returns (path, beat info, track time at clip time 0)."""
    if want and want != "auto":
        p = Path(want) if Path(want).is_absolute() else ROOT / want
        if not p.is_file(): raise ClipRejectedError(f"Not rendered: the song {Path(want).name} is not here (python sound_harvester.py --verify).")      # never another one instead
        opts = [p]
    else: raise ClipRejectedError("Not rendered: no verified song was chosen.")
    best = None
    for p in opts:
        b = beat_map.beats(p); drops = [d["t"] for d in b["drops"]]
        for d in drops or [None]:
            if d is None: at = min(b["downbeats"] or [0], key=lambda q: abs(q - anchor)); rank = 6
            else: at = d; rank = (0 if d == b["drop_time"] else 1.5) + (0 if d >= anchor else 2 + (anchor - d) / 10)
            rank += 2 * (1 - b["steady"]) + (1 if b["duration"] - at < total - anchor else 0)
            if best is None or rank < best[0]: best = (rank, p, b, at - anchor)
    return best[1:]

def beat_grid(b, m0, total, key="beat_times"):
    """Beat times on the clip's own clock; before the track starts, the grid is continued backwards."""
    t = np.array(b[key]) - m0; step = 60 / b["bpm"] * (4 if key == "downbeats" else 1)
    if len(t) == 0: return np.arange(0, total, step)
    if t[0] > 0: t = np.concatenate([np.arange(t[0] - step, 0, -step)[::-1], t])
    return t[(t >= 0) & (t <= total)]

def hit_grid(path, b, m0, total):
    """The real kicks and snares on the clip's own clock; the counted beats where a track has hardly any."""
    t = np.array(beat_map.transients(path)) - m0; t = t[(t >= 0) & (t <= total)]; return t if len(t) > total / 2 else beat_grid(b, m0, total)

def licence(track):
    """The licence of a saved track ({"name", "credit", "tag", "changes"}), or None for a sound nobody cleared."""
    f = AUDIO / "audio_manifest.json"; p = Path(track); p = p if p.is_absolute() else ROOT / p
    try: return json.loads(f.read_text(encoding="utf-8"))["tracks"][p.resolve().relative_to(ROOT).as_posix()].get("licence")
    except (OSError, KeyError, ValueError): return None

def credit_of(video, short=False):
    """The music credit a finished video needs in its caption, or ""."""
    f = ROOT / f"work/{Path(video).stem}.qa.json"
    try: q = json.loads(f.read_text(encoding="utf-8")).get("music")
    except (OSError, ValueError): return ""
    got = licence(q) if q else None; return (got.get("tag") if short else got["credit"]) or "" if got else ""

def with_credit(text, video):
    c = credit_of(video); return f"{text}\n\n{c}".strip() if c and c not in text else text

def envelope(active, up, down):
    """Smooth a 0/1 signal at 100 steps a second; up and down are times in seconds."""
    y = np.zeros(len(active)); v = 0.0
    for i, a in enumerate(active): v += (a - v) * (1 - np.exp(-.01 / (up if a > v else down))); y[i] = v
    return y

def song_layer(music, total, talk, music_db, cutout=None, music_drop=None, loop=False, pause=None):
    """The song of a clip as its own layer: (path, beats, seconds of the song at 0). talk: 0 to 1 for every sample, how much is being said; the song stands at music_db[0] under words and music_db[1] between them."""
    N = len(talk); path, b, m0 = music; m = read(path); bar = 240 / b["bpm"]; L = int(max(1, len(m) / SR // bar) * bar * SR) if len(m) / SR > bar else len(m)
    idx = np.arange(N) + int(round(m0 * SR)); inside = (idx >= 0) & (idx < len(m)); m = m[np.where(inside, np.clip(idx, 0, len(m) - 1), idx % L)]
    m *= db(music_db[1] - lufs(m)) * db((music_db[0] - music_db[1]) * talk)[:, None]
    import dsp; m = m if loop else dsp.outro(m, min(1.6, total / 5))           # a loop is cut off on the beat, anything else rings out
    for cutout in (cutout, pause):
      if cutout: a, c = int(cutout[0] * SR), int(cutout[1] * SR); q = int(.02 * SR); m[a:c] = 0; m[max(0, a - q):a] *= np.linspace(1, 0, len(m[max(0, a - q):a]))[:, None]
    if music_drop is not None: j = int(music_drop * SR); q = min(SR // 8, N - j); m[j:j + q] *= np.linspace(1, .12, q)[:, None]; m[j + q:] *= .12
    return m

def talking(words, N):
    """0 to 1 for every sample: is somebody saying a word? Short breaths are not gaps."""
    n = int(N / SR * 100) + 1; act = np.zeros(n)
    for w in words: act[max(0, int(w["s"] * 100) - 8):int(w["e"] * 100) + 12] = 1
    gap = np.flatnonzero(np.diff(np.concatenate([[1], act, [1]])))
    for a, b in zip(gap[::2], gap[1::2]):
        if b - a < 35: act[a:b] = 1
    return np.interp(np.arange(N) / SR * 100, np.arange(n), envelope(act, .04, .22))

CAP = -24.0                                                                # LUFS: the footage's own sound under a music-driven edit is never louder (user, 2026-12-31)
def under(song, crowd, below=13.0, duck=5.0, drop=None):
    """Commentary and crowd noise for a music-driven edit: `below` LU quieter than the song, and pushed down `duck` dB more by every hit of it, so that they never drown the beat (user, 2026-12-31). Silent for a moment on the drop."""
    n = len(song); crowd = np.pad(crowd[:n], ((0, max(0, n - len(crowd))), (0, 0)))
    if np.abs(crowd).max() < 1e-4: return crowd.astype(np.float32)
    x = crowd * db(np.clip(min(CAP, lufs(song) - below) - lufs(crowd), -60, 30)); return hush(sidechain(np.clip(x, -.5, .5).astype(np.float32), song, duck), drop)

def hush(x, drop, before=.12, after=1.0):
    """Nothing of the footage's own sound while the drop lands: the beat stands alone."""
    if drop is None: return x
    t = np.arange(len(x)) / SR - drop; return x * np.clip(np.maximum((-before - t) / .08, (t - after) / .35), 0, 1).astype(np.float32)[:, None]

def mix(pieces, words, cues, total, music=None, cutout=None, music_drop=None, music_db=(-26, -16), led=False, hit=None, loop=False, bed=None, pause=None):
    """bed: a quiet layer of our own under the opening (tools/acts.py), lower still while somebody talks. led: the song leads (Lumacue and NEARR): words stay clear over it, everything else of the footage (crowd, wind, applause) steps back to -24 LUFS and is silent on the drop (hit)."""
    if not music: raise ClipRejectedError("Not rendered: no verified song, and no video goes out with its raw sound alone.")
    N = int(total * SR); voice = np.zeros((N, 2), np.float32); f = int(.006 * SR); r = np.linspace(0, 1, f)[:, None]; groups = {}
    for p in pieces:
        if p["kind"] in ("freeze", "stamp") or p.get("mute"): continue
        v = read(p["src"], p["a"] - p["offset"], p["b"] - p["a"], p["speed"]); i = int(p["at"] * SR); v = v[:max(0, min(N - i, int(p["n"] / p["fps"] * SR)))]
        if len(v) < 2 * f: continue
        v[:f] *= r; v[-f:] *= r[::-1]; groups.setdefault(p["seg"], []).append((i, v))
    for g in groups.values():                                        # every source is brought to the same speech level
        k = db(np.clip(-14 - lufs(np.concatenate([v for _, v in g])), -20, 16))
        for i, v in g: voice[i:i + len(v)] += v * k
    n = int(total * 100) + 1; act = np.zeros(n)
    for w in words: act[max(0, int(w["s"] * 100) - 8):int(w["e"] * 100) + 12] = 1
    if not words and not led:
        e = np.sqrt((voice[:N // 480 * 480].reshape(-1, 960) ** 2).mean(1)); act[:len(e)] = e[:n] > .06
    gap = np.flatnonzero(np.diff(np.concatenate([[1], act, [1]])));                   # short breaths are not gaps
    for a, b in zip(gap[::2], gap[1::2]):
        if b - a < 35: act[a:b] = 1
    talk = np.interp(np.arange(N) / SR * 100, np.arange(n), envelope(act, .04, .22)) if not led else talking(words, N) if words else np.zeros(N); out = voice * db(-3 - 7 * (1 - talk))[:, None] if led else voice.copy()
    if led and hit is not None and not talk[int(max(0, hit - .1) * SR):int((hit + 1) * SR)].any(): out = hush(out, hit)
    out += song_layer(music, total, talk, music_db, cutout, music_drop, loop, pause)
    if bed is not None: k = min(N, len(bed)); out[:k] += bed[:k] * (db(np.clip(-20 - lufs(bed), -30, 20)) * db(-6 * talk[:k]))[:, None]
    lib = json.loads((AUDIO / "library.json").read_text(encoding="utf-8")); used = {}; log = []
    for at, name, level in sorted(cues, key=lambda q: q[0]):
        if isinstance(name, dict): o = name                                # one effect of dsp.snap, chosen already
        elif name not in lib: raise SystemExit(f"Unknown sound '{name}'. Available: {', '.join(sorted(lib))}")
        else: o = lib[name][used.get(name, 0) % len(lib[name])]; used[name] = used.get(name, 0) + 1
        x, hit = lead(read(AUDIO / o["file"]), o, name); x *= db(level) / max(1e-4, np.abs(x).max())
        i = int(round((at - hit) * SR))
        if i < 0: x = x[-i:]; i = 0
        x = x[:max(0, N - i)]; out[i:i + len(x)] += x * db(-3 * talk[i:i + len(x)])[:, None]; log.append((round(at, 2), o["file"].split("/")[-1]))
    return out, log

LEAD = .6                                                                  # seconds before the drop at which the riser starts (user, 2026-12-31)
def lead(x, o, name=""):
    """A riser cut so that it starts LEAD seconds before its peak: (its sound, where the peak is now). Every other effect as it is."""
    if name != "riser_1s" and not o.get("riser") or o["hit"] <= LEAD: return x, o["hit"]
    x = x[int((o["hit"] - LEAD) * SR):].copy(); f = min(len(x), int(.05 * SR)); x[:f] *= np.linspace(0, 1, f)[:, None]; return x, LEAD

def sidechain(bed, key, depth=6.0, up=.004, down=.16):
    """The bed ducks under the key (effects or a voice) and comes back: depth dB at most, up and down in seconds."""
    n = SR // 200; k = -(-len(bed) // n); e = np.zeros(k); m = np.abs(key).max(1); m = np.pad(m, (0, k * n - len(m))).reshape(k, n).max(1); e = np.clip(m / max(1e-6, .5 * m.max()), 0, 1) if m.max() > 1e-4 else e
    y = np.zeros(k); v = 0.0
    for i, a in enumerate(e): v += (a - v) * (1 - np.exp(-.005 / (up if a > v else down))); y[i] = v
    return bed * db(-depth * np.interp(np.arange(len(bed)) / n, np.arange(k), y)).astype(np.float32)[:, None]

def studio():
    """library.json plus the public-domain sounds sound_harvester.py brought (config/sounds.json, effects) as studio_risers, studio_impacts and studio_whooshes; a file that is not on this machine is left out."""
    lib = json.loads((AUDIO / "library.json").read_text(encoding="utf-8"))
    try: E = json.loads((ROOT / "config/sounds.json").read_text(encoding="utf-8")).get("effects", {})
    except (OSError, ValueError): E = {}
    for k in ("risers", "impacts", "whooshes"): lib[f"studio_{k}"] = [{**q, "file": f"harvested/sfx/{k}/{q['file']}"} for q in E.get(k, []) if q.get("studio") and (AUDIO / f"harvested/sfx/{k}/{q['file']}").exists()]
    return lib

def effects(cues, total):
    """One layer with the listed sounds from library.json, each with its peak on its exact time: [(seconds, name or its entry, level in dB)]."""
    N = int(round(total * SR)); out = np.zeros((N, 2), np.float32); lib = json.loads((AUDIO / "library.json").read_text(encoding="utf-8")); used = {}
    for at, name, level in sorted(cues, key=lambda q: q[0]):
        if isinstance(name, dict): o = name
        else: o = lib[name][used.get(name, 0) % len(lib[name])]; used[name] = used.get(name, 0) + 1
        x, hit = lead(read(AUDIO / o["file"]), o, name if isinstance(name, str) else ""); x *= db(level) / max(1e-4, np.abs(x).max()); i = int(round((at - hit) * SR))
        if i < 0: x = x[-i:]; i = 0
        x = x[:max(0, N - i)]; f = min(len(x), int(.001 * SR)); x[:f] *= np.linspace(0, 1, f)[:, None]; out[i:i + len(x)] += x
    return out

def bridge(x, long=.25):
    """The last quarter of a second swells into the opening: the first 0.25 s run backwards under it, so that the replay starts out of the end (user, 2026-12-31)."""
    n = int(long * SR)
    if len(x) < 8 * n: return x
    x = x.copy(); r = np.linspace(0, 1, n, dtype=np.float32)[:, None] ** 2; x[-n:] = x[-n:] * (1 - .4 * r) + .45 * r * x[:n][::-1]; return x

PEAK = -1.3                                                               # dBTP in the finished file; qa_check refuses above -1
def true_peak(wav):
    """The highest true peak of a sound after the AAC encoding of the finished video: loud, dense sound grows there by up to 3 dB (a clip was refused with +0.8 on 2027-01-01)."""
    a = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-f", "adts", "-"], capture_output=True, check=True).stdout
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-f", "aac", "-i", "-", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], input=a, capture_output=True).stderr.decode("utf-8", "replace"); p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e); return float(p[-1]) if p else -99.0

def finish(x, wav, head=True, tail=True, limit=.75, loop=False):
    """Loop fade, static gain plus a peak limiter, repeated until the whole clip measures -14 LUFS. head/tail: off where this is only a part of a longer video."""
    import branding, sponsor
    if loop: x = bridge(x); n = min(len(x) // 4, int(.008 * SR)); r = np.linspace(0, 1, n, dtype=np.float32)[:, None]; x = x.astype(np.float32); x[:n] *= r; x[-n:] *= r[::-1]      # only so short that the jump back to the start does not click
    else: x = branding.fade(x, SR, head, tail)
    if tail: x = sponsor.audio(x, SR)
    g = db(np.clip(-14 - lufs(x), -20, 20))
    for turn in range(3):
        for _ in range(4):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-af", f"alimiter=limit={limit}:attack=4:release=60:level=false", "-c:a", "pcm_s16le", str(wav)], input=(x * g).astype(np.float32).tobytes(), check=True)
            l = lufs(read(wav))
            if abs(l + 14) < .3: break
            g *= db(np.clip(-14 - l, -4, 4))
        p = true_peak(wav) if turn < 2 else -99
        if p <= PEAK: break
        limit *= float(db(min(-.5, PEAK - .3 - p)))                        # only as far down as the encoding went over
    return l
