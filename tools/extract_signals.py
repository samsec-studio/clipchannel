"""Finds likely funny moments in a video's sound: loud jumps, shouting, laughter, and (optional) chat spikes.
   python tools/extract_signals.py source/video.mp4 [--chat temp/vod.live_chat.json]
Writes work/<name>.signals.json. Run transcribe.py first for better laughter detection."""
import argparse, json, subprocess, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent; SR = 16000; HOP = 160; WIN = 400; LAUGH = .66

def features(src):
    """Read in one-minute blocks, so long streams use little memory. 100 values a second."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"], stdout=subprocess.PIPE); fr = np.fft.rfftfreq(WIN, 1 / SR); w = np.hanning(WIN); O = []; rest = np.zeros(0)
    while b := p.stdout.read(SR * 60 * 2):
        x = np.concatenate([rest, np.frombuffer(b[:len(b) // 2 * 2], np.int16) / 32768]); n = 1 + (len(x) - WIN) // HOP
        if n < 1: break
        S = np.abs(np.fft.rfft(x[np.arange(WIN)[None] + HOP * np.arange(n)[:, None]] * w, axis=1)) ** 2 + 1e-10; t = S.sum(1); O.append(np.stack([10 * np.log10(t / WIN), S[:, (fr > 1000) & (fr < 4000)].sum(1) / t, 10 * np.log10(S[:, (fr > 400) & (fr < 4000)].sum(1) / WIN)], 1)); rest = x[n * HOP:]
    return np.concatenate(O)
def spots(score, thr, gap):
    o = []
    for i in np.argsort(-score):
        if score[i] < thr: break
        if all(abs(i - j) > gap for j in o): o.append(int(i))
    return sorted(o)
def chat(f, dur):
    """Messages per 5 s from a yt-dlp live_chat file."""
    c = np.zeros(int(dur // 5) + 1); l = np.zeros_like(c)
    for q in open(f, encoding="utf-8"):
        try: a = json.loads(q)["replayChatItemAction"]
        except (ValueError, KeyError): continue
        t = int(a.get("videoOffsetTimeMsec", 0)) / 1000; s = json.dumps(a, ensure_ascii=False).lower()
        if 0 <= t < dur: c[int(t // 5)] += 1; l[int(t // 5)] += any(k in s for k in ("lol", "lmao", "haha", "\U0001f602", "\U0001f480", "\U0001f62d"))
    return c, l
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("--chat"); a = ap.parse_args(); t0 = time.time(); F = features(a.video); n = len(F) // 10; f = F[:n * 10].reshape(n, 10, 3); lev, hi = np.percentile(f[:, :, 0], 80, axis=1), f[:, :, 1].mean(1); out = []
    k = 300; base = np.array([np.median(lev[max(0, i - k):i + k]) for i in range(0, n, 50)]); base = np.interp(np.arange(n), np.arange(0, n, 50), base); up = np.convolve(lev - base, np.ones(4) / 4, "same")
    for i in spots(up, max(6, np.percentile(up, 97)), 30): out.append({"t": i / 10, "type": "shout" if hi[max(0, i - 2):i + 3].mean() > np.percentile(hi, 65) else "loud", "db_over_normal": round(float(up[i]), 1), "score": round(float(min(1, up[i] / 18)), 2)})
    E = F[:, 2] - np.convolve(np.pad(F[:, 2], 25, mode="edge"), np.ones(51) / 51, "valid"); tr = ROOT / f"work/{Path(a.video).stem}.json"; talk = np.zeros(n, bool)
    if tr.exists():
        for s in json.loads(tr.read_text(encoding="utf-8"))["segments"]:
            for w in s["words"]: talk[int(w["s"] * 10):int(w["e"] * 10) + 1] = True
    L = np.zeros(n); fr = np.fft.rfftfreq(256, .01); band = (fr >= 3.5) & (fr <= 7.5)                # laughter: regular "ha-ha" pulses, without words
    for i in range(0, n - 13, 2):
        x = E[i * 10:i * 10 + 128]
        if len(x) < 128 or lev[i:i + 13].mean() < base[i] - 3: continue
        S = np.abs(np.fft.rfft(x * np.hanning(128), 256)) ** 2; j = np.argmax(np.where(band, S, 0)); L[i + 6] = S[j - 2:j + 3].sum() / (S[(fr > .8) & (fr < 20)].sum() + 1e-9) * min(1, x.std() / 4) * (1 - .7 * talk[i:i + 13].mean())   # share of the pulse energy in one steady rhythm
    for i in spots(L, LAUGH, 25): out.append({"t": i / 10, "type": "laugh?", "score": round(float(min(1, L[i])), 2)})
    if a.chat:
        c, l = chat(a.chat, n / 10); z = (c - np.median(c)) / (c.std() + 1e-6)
        for i in spots(z, 2, 3): out.append({"t": max(0, i * 5 - 6), "type": "chat", "messages": int(c[i]), "laughing": int(l[i]), "score": round(float(min(1, z[i] / 5)), 2)})
    out.sort(key=lambda q: q["t"]); win = {}                                                         # several signals together matter most
    for q in out: win.setdefault(int(q["t"] // 10), []).append(q)
    best = sorted(({"start": k * 10, "end": k * 10 + 10, "score": round(sum(max(q["score"] for q in v if q["type"] == y) for y in {q["type"] for q in v}), 2), "signals": sorted({q["type"] for q in v})} for k, v in win.items()), key=lambda q: -q["score"])[:25]
    r = ROOT / f"work/{Path(a.video).stem}.signals.json"; r.write_text(json.dumps({"video": str(a.video), "best": best, "events": out}, ensure_ascii=False, indent=1), encoding="utf-8"); print(f"{n / 10:.0f}s of sound read in {time.time() - t0:.1f}s, {len(out)} signals -> {r.name}")
    for b in best[:8]: print(b)
if __name__ == "__main__": main()
