"""Beats, downbeats, onsets and bass drops of a music track, in plain NumPy.
   python tools/beat_map.py            scans every track in assets/audio/music_tension/ once
Result sits next to each track as <track>.beats.json: bpm, beat_times, downbeats, drop_time (strongest bass jump), drops, onsets."""
import json, subprocess, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SR, HOP, WIN = 22050, 256, 1024
FPS = SR / HOP

def load(p):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32)

def smooth(x, n): return np.convolve(np.pad(x, n // 2, mode="edge"), np.ones(n) / n, "valid")[:len(x)]

def spectrum(y):
    y = np.pad(y, WIN // 2); n = 1 + (len(y) - WIN) // HOP; w = np.hanning(WIN).astype(np.float32)
    idx = np.arange(WIN)[None] + HOP * np.arange(n)[:, None]
    return np.concatenate([np.abs(np.fft.rfft(y[i] * w, axis=1)) for i in np.array_split(idx, max(1, n // 2000))])

def analyse(p):
    y = load(p); S = spectrum(y / (np.abs(y).max() + 1e-9)); f = np.fft.rfftfreq(WIN, 1 / SR)
    edges = np.geomspace(40, 10000, 33); B = np.stack([S[:, (f >= a) & (f < max(b, a + 30))].sum(1) for a, b in zip(edges, edges[1:])], 1)
    L = np.log1p(30 * B); d = np.maximum(0, np.diff(L, axis=0, prepend=L[:1]))
    flux = d.mean(1); flux = np.maximum(0, flux - smooth(flux, int(FPS) | 1)); flux /= flux.std() + 1e-9
    low = d[:, edges[1:] < 180].mean(1)
    # tempo: autocorrelation, preferring the usual 70-180 range
    lags = np.arange(int(FPS * 60 / 200), int(FPS * 60 / 55)); n = len(flux); ac = np.fft.irfft(np.abs(np.fft.rfft(flux, 2 * n)) ** 2)[:n] / np.arange(n, 0, -1)
    comb = np.array([ac[l] + .5 * ac[min(n - 1, 2 * l)] + .25 * ac[min(n - 1, 4 * l)] for l in lags])
    l0 = lags[np.argmax(comb * np.exp(-.5 * (np.log2(60 * FPS / lags / 120) / .7) ** 2))]
    h = int(round(l0 / 2))                                        # equally strong at half the spacing: real tempo is double
    if 60 * FPS / l0 < 95 and h > 2:
        q = h - 2 + int(np.argmax(ac[h - 2:h + 3]))
        if ac[q] > .7 * ac[l0]: l0 = q
    a, b, c = ac[l0 - 1], ac[l0], ac[l0 + 1]; period = l0 + (.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0)
    strength = float(ac[l0] / (ac[0] + 1e-9))
    # beats: best path through strong onsets, spaced about one period apart
    loc = np.convolve(flux, np.exp(-.5 * (np.arange(-period, period + 1) * 32 / period) ** 2), "same")[:n]
    win = np.arange(-int(round(2 * period)), -int(round(period / 2)) + 1); cost = -100 * np.log(-win / period) ** 2
    score, back = loc.copy(), np.full(n, -1)
    for i in range(n):
        k = i + win; ok = k >= 0
        if ok.any():
            q = np.where(ok, score[np.maximum(k, 0)] + cost, -np.inf); j = int(np.argmax(q)); 
            if q[j] > 0: score[i] += q[j]; back[i] = k[j]
    i = max(0, n - int(period)) + int(np.argmax(score[max(0, n - int(period)):])); beats = []
    while i >= 0: beats.append(i); i = back[i]
    beats = np.array(beats[::-1])
    phase = int(np.argmax([sum(low[max(0, q - 2):q + 3].max() for q in beats[k::4]) / max(1, len(beats[k::4])) for k in range(4)]))
    pk = np.flatnonzero((flux[1:-1] > flux[:-2]) & (flux[1:-1] >= flux[2:]) & (flux[1:-1] > 1.5)) + 1
    ons = []
    for q in pk[np.argsort(-flux[pk])]:
        if all(abs(q - o) > FPS * .12 for o in ons): ons.append(q)
        if len(ons) > 6 * n / FPS: break
    # bass drop: low end suddenly much stronger than in the seconds before
    e = 20 * np.log10(np.sqrt((S[:, (f >= 35) & (f < 160)] ** 2).mean(1)) + 1e-4); cs = np.concatenate([[0], np.cumsum(e)]); pre, post = int(1.5 * FPS), int(.6 * FPS)
    jump = np.zeros(n); r = np.arange(pre, n - post); jump[r] = (cs[r + post] - cs[r]) / post - (cs[r] - cs[r - pre]) / pre
    drops = []
    for q in np.argsort(-jump):
        if jump[q] < 8 or len(drops) >= 8: break
        if q < 2.5 * FPS: continue                                # the track simply starting is not a drop
        if e[q:q + post].max() > np.percentile(e, 60) and all(abs(q - o) > FPS * 3 for o, _ in drops): drops.append((q, jump[q]))
    T = lambda x: round(float(x / FPS), 3)
    return {"duration": round(len(y) / SR, 3), "bpm": round(60 * FPS / period, 1), "steady": round(strength, 2), "beat_times": [T(x) for x in beats],
            "downbeats": [T(x) for x in beats[phase::4]], "onsets": [T(x) for x in sorted(ons)], "drops": [{"t": T(q), "db": round(float(j), 1)} for q, j in sorted(drops)],
            "drop_time": T(max(drops, key=lambda x: x[1])[0]) if drops else None}

def kicks(p, lo=35, hi=160):
    """Kick-drum hits as [(seconds, strength)]: sudden rises below 160 Hz."""
    y = load(p); S = spectrum(y / (np.abs(y).max() + 1e-9)); f = np.fft.rfftfreq(WIN, 1 / SR)
    low = np.log1p(20 * S[:, (f >= lo) & (f < hi)]); d = np.maximum(0, np.diff(low, axis=0, prepend=low[:1])).mean(1)
    d = np.maximum(0, d - smooth(d, int(FPS) | 1)); d /= d.std() + 1e-9; got = []
    for i in np.argsort(-d):
        if d[i] < 1.5: break
        if all(abs(i - j) > FPS * .25 for j in got): got.append(i)
    return [(round(float(i / FPS), 3), round(float(d[i]), 2)) for i in sorted(got)]

def snares(p):
    """Snare and clap hits as [(seconds, strength)]: sudden rises between 1.5 and 6 kHz."""
    return kicks(p, 1500, 6000)

def transients(p):
    """Every kick, snare and clap of a track as sorted seconds: what a cut may land on. Kept beside the track."""
    p = Path(p); b = beats(p)
    if "transients" not in b:
        got = []
        for t, _ in sorted(kicks(p) + snares(p), key=lambda q: -q[1]):
            if all(abs(t - o) > .06 for o in got): got.append(t)
        b["transients"] = sorted(got); p.with_suffix(p.suffix + ".beats.json").write_text(json.dumps(b))
    return b["transients"]

def off_beat(p, times):
    """How far the worst of these times (on the track's clock) is from a real hit."""
    T = np.array(transients(p)); return max((float(np.abs(T - t).min()) for t in times), default=0.0) if len(T) else 9.0

MUSIC = ROOT / "assets/audio/music_tension"
def hits(p, gap=1.0, most=24):
    """Sharp loud transients (punches, shots, crashes) as [(seconds, strength in dB)], in time order."""
    y = load(p); n = SR // 100; k = len(y) // n
    if k < 30: return []
    d = np.diff(y[:k * n], prepend=0.0)                                       # a simple high pass: cracks and thuds, not the rumble
    e = 20 * np.log10(np.sqrt((d.reshape(k, n) ** 2).mean(1)) + 1e-5); cs = np.concatenate([[0], np.cumsum(e)])
    rise = np.zeros(k); rise[10:] = e[10:] - (cs[10:k] - cs[:k - 10]) / 10    # against the tenth of a second before
    loud = e > np.percentile(e, 60); got = []
    for i in np.argsort(-rise):
        if rise[i] < 8 or len(got) >= most: break
        if loud[i] and all(abs(i - j) >= gap * 100 for j, _ in got): got.append((i, rise[i]))
    return [(round(float(i / 100), 2), round(float(v), 1)) for i, v in sorted(got)]

def beats(p):
    p = Path(p); c = p.with_suffix(p.suffix + ".beats.json")
    if c.exists() and c.stat().st_mtime >= p.stat().st_mtime: return json.loads(c.read_text())
    r = analyse(p); c.write_text(json.dumps(r)); return r

if __name__ == "__main__":
    for p in sys.argv[1:] or sorted(q for q in MUSIC.iterdir() if q.suffix in (".mp3", ".ogg", ".wav", ".m4a")):
        r = beats(p); print(f"{Path(p).name}: {r['bpm']} BPM, steadiness {r['steady']}, {len(r['beat_times'])} beats, {len(r['downbeats'])} downbeats, main drop at {r['drop_time']} s, all drops {[d['t'] for d in r['drops']]}")
