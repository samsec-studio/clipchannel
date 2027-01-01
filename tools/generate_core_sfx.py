"""Makes our core sound effects from pure maths (no downloads, no licence to worry about).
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
# The four of 2027-01-02 (user, after two reference edits): they took the place of every whoosh.
def sub_bass_impact():
    """A deep cinema thud: an 808 that falls from 96 to 34 Hz, a short knock on top so that a phone speaker plays it too, and a soft dark tail."""
    t = T(1.7); p = 2 * np.pi * np.cumsum(34 + 62 * np.exp(-t * 11)) / SR; x = np.tanh(2.6 * np.sin(p) * np.exp(-t * 2.1)) + .8 * np.sin(2 * p) * np.exp(-t * 4.5) + .6 * np.sin(4 * p) * np.exp(-t * 7)
    k = sweep_noise(1.7, 900, 90, .9); return fade(x + .55 * k / np.abs(k).max() * np.exp(-t * 15), .001, .25)
def tension_riser():
    """1.2 s that swell backwards into the hit: a cymbal and a low chord that were struck and are heard in reverse."""
    t = T(1.2); n = sweep_noise(1.2, 7500, 700, .9); n = n / np.abs(n).max() * np.exp(-t * 3.4); c = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * 3.0) for f in (110, 164.8, 220.9, 329.6, 441.2)) / 5
    return fade((.9 * n + .7 * c)[::-1], .05, .004)
def heartbeat_thump():
    t = T(.62); beat = lambda at, a: a * np.sin(2 * np.pi * np.cumsum(44 + 46 * np.exp(-np.clip(t - at, 0, None) * 30)) / SR) * np.exp(-np.clip(t - at, 0, None) * 13) * (t >= at); return fade(np.tanh(1.8 * (beat(0, 1) + beat(.24, .72))), .002, .08)
def camera_flash_snap():
    """The click of a shutter and the crack of a flash: 0.16 s."""
    t = T(.16); n = rng.normal(0, 1, len(t)); hi = np.diff(n, prepend=0); return fade(hi * (np.exp(-t * 190) + .6 * np.exp(-np.clip(t - .045, 0, None) * 120) * (t > .045)) + .5 * np.sin(2 * np.pi * 2600 * t) * np.exp(-t * 90), .0005, .02)
MAKE = {"sfx_impacts/sub_bass_impact": (sub_bass_impact, .008), "sfx_risers/tension_riser": (tension_riser, 1.192), "sfx_impacts/heartbeat_thump": (heartbeat_thump, .008), "sfx_transitions/camera_flash_snap": (camera_flash_snap, .001), "sfx_impacts/sub_drop": (sub_drop, .012), "sfx_risers/riser_1s": (riser, .985), "sfx_transitions/whoosh_fast": (whoosh, .115), "sfx_transitions/glitch_hit": (glitch, .005), "sfx_impacts/record_stop": (record_stop, .0), "sfx_impacts/vine_boom": (vine_boom, .012)}
def make(force=False):
    for n, (f, _) in MAKE.items():
        p = A / f"{n}.wav"; p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and not force: continue
        x = f(); x = x / np.abs(x).max() * .89
        with wave.open(str(p), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes())
        print("made", p.relative_to(A), f"{len(x)/SR:.2f}s")
if __name__ == "__main__": make("--force" in sys.argv)
