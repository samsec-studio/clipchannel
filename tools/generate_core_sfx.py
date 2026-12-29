"""Makes five core sound effects from pure maths (no downloads, no licence to worry about).
   python tools/generate_core_sfx.py [--force]"""
import sys, wave
from pathlib import Path
import numpy as np
SR = 48000; A = Path(__file__).resolve().parent.parent / "assets/audio"; rng = np.random.default_rng(7)
T = lambda d: np.arange(int(d * SR)) / SR
def fade(x, a=.002, b=.02):
    n, m = max(1, int(a * SR)), max(1, int(b * SR)); x = x.copy(); x[:n] *= np.linspace(0, 1, n); x[-m:] *= np.linspace(1, 0, m); return x
def sweep_noise(d, f0, f1, width):
    """Noise through a band that slides from f0 to f1 (overlapping FFT blocks)."""
    n = int(d * SR); N, h = 1024, 256; w = np.hanning(N); x = rng.normal(0, 1, n + 2 * N); y = np.zeros(n + 2 * N); fr = np.fft.rfftfreq(N, 1 / SR) + 1
    for i in range(0, n + N, h):
        c = f0 * (f1 / f0) ** min(1, i / n); y[i:i + N] += w * np.fft.irfft(np.fft.rfft(x[i:i + N] * w) * np.exp(-.5 * (np.log2(fr / c) / width) ** 2))
    return y[N // 2:N // 2 + n]
def sub_drop():
    t = T(1.3); f = 32 + 48 * np.exp(-t * 5.5); x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.4)
    return fade(np.tanh(2.2 * x) + .35 * rng.normal(0, 1, len(t)) * np.exp(-t * 160), .001, .15)
def riser():
    t = T(1.0); f = 180 * (1500 / 180) ** t; saw = sum(np.sin(2 * np.pi * np.cumsum(f * k * r) / SR) / k for k in (1, 2, 3) for r in (1, 1.007))
    n = sweep_noise(1.0, 500, 9000, .7); return fade((.35 * saw / np.abs(saw).max() + .8 * n / np.abs(n).max()) * t ** 1.8, .01, .008)
def whoosh():
    t = T(.25); n = sweep_noise(.25, 700, 5200, .8); return fade(n / np.abs(n).max() * np.sin(np.pi * np.clip(t / .25, 0, 1) ** .8) ** 2, .004, .02)
def glitch():
    t = T(.15); x = np.repeat(rng.uniform(-1, 1, len(t) // 14 + 1), 14)[:len(t)] * .6 + .5 * np.sign(np.sin(2 * np.pi * 1900 * t * (1 + (t * 40).astype(int) % 3)))
    gate = ((t * 55).astype(int) % 3 != 1); return fade(np.round(x * 5) / 5 * gate * np.exp(-t * 6), .001, .01)
def vine_boom():
    """The deep meme "boom": our own version made from sine waves, not the copied sound."""
    t = T(1.1); f = 48 + 90 * np.exp(-t * 18); p = 2 * np.pi * np.cumsum(f) / SR; x = np.tanh(2.2 * (np.sin(p) + .35 * np.sin(2 * p) * np.exp(-t * 9))) * np.exp(-t * 3.6)
    k = np.zeros_like(x); d = int(.085 * SR); k[d:] = x[:-d] * .28; return fade(x + k, .003, .12)
def record_stop():
    t = T(.35); f = np.maximum(12, 520 * (1 - t / .35) ** 1.7); p = 2 * np.pi * np.cumsum(f) / SR; x = np.sin(p) + .5 * np.sin(2.01 * p) + .3 * np.sign(np.sin(.5 * p))
    c = sweep_noise(.35, 5000, 300, .8); return fade(.7 * x / np.abs(x).max() + .45 * c / np.abs(c).max() * (1 - t / .35), .001, .04)
MAKE = {"sfx_impacts/sub_drop": (sub_drop, .012), "sfx_risers/riser_1s": (riser, .985), "sfx_transitions/whoosh_fast": (whoosh, .115), "sfx_transitions/glitch_hit": (glitch, .005), "sfx_impacts/record_stop": (record_stop, .0), "sfx_impacts/vine_boom": (vine_boom, .012)}
def make(force=False):
    for n, (f, _) in MAKE.items():
        p = A / f"{n}.wav"; p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and not force: continue
        x = f(); x = x / np.abs(x).max() * .89
        with wave.open(str(p), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes())
        print("made", p.relative_to(A), f"{len(x)/SR:.2f}s")
if __name__ == "__main__": make("--force" in sys.argv)
