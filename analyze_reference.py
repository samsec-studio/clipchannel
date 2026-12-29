"""Measures how a finished vertical video is edited: cuts, zooms, shakes, flashes, colours, caption pace, music under speech, beat drop. Nothing is copied from the video, only numbers are kept.
   python analyze_reference.py                       every new video in reference_clips/<preset>/, then updates the presets
   python analyze_reference.py video.mp4 [--print]   one video; --print only shows the numbers
Put videos in reference_clips/streamer_hype, football_aura or cinematic_drama. Results: config/style_profiles.json"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import cv2, numpy as np
import beat_map, mixer, style
W, H, FPS = 216, 384, 30

def pictures(src, seconds=90):
    vf = f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=area,crop={W}:{H}"
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(src), "-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 30)
    while len(b := p.stdout.read(W * H * 3)) == W * H * 3: yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    p.wait()

def movement(a, b):
    """How the camera moved between two grey frames: (dx, dy in % of the width, zoom factor, share of points that agree)."""
    q = cv2.goodFeaturesToTrack(a, 160, .01, 9)
    if q is None or len(q) < 12: return 0, 0, 1, 0
    n, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, q, None, winSize=(17, 17), maxLevel=3); ok = ok.ravel() == 1
    if ok.sum() < 10: return 0, 0, 1, 0
    M, inl = cv2.estimateAffinePartial2D(q[ok], n[ok], ransacReprojThreshold=1.2)
    if M is None: return 0, 0, 1, 0
    c = M @ np.float64([W / 2, H / 2, 1]) - [W / 2, H / 2]; return 100 * c[0] / W, 100 * c[1] / W, float(np.hypot(M[0, 0], M[1, 0])), float(inl.sum() / len(q))

def peaks(x, thr, gap):
    o = []
    for i in np.argsort(-x):
        if x[i] < thr: break
        if all(abs(i - j) >= gap for j in o): o.append(int(i))
    return sorted(o)

def picture(src):
    G, small, M, D = [], [], [], [0.0]; hist = []; text = []; tone = []
    for f in pictures(src):
        tone.append(f.reshape(-1, 3).mean(0))
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        if G: M.append(movement(G[-1], g)); D.append(float(cv2.absdiff(G[-1], g).mean()))
        G.append(g); h = cv2.calcHist([cv2.cvtColor(f, cv2.COLOR_BGR2HSV)], [0, 1, 2], None, [12, 6, 6], [0, 180, 0, 256, 0, 256]).ravel(); hist.append(h / h.sum())
        if len(G) % 10 == 5: small.append(cv2.resize(f, (108, 192), interpolation=cv2.INTER_AREA))
        z = f[int(.5 * H):int(.86 * H)]; mx, mn = z.max(2), z.min(2); m = ((mn > 225) | ((mx > 215) & (mx - mn > 150))).astype(np.uint8); dark = cv2.dilate((mx < 60).astype(np.uint8), np.ones((5, 5))); text.append(cv2.resize((m & dark) * 255, (54, 34), interpolation=cv2.INTER_AREA) > 40)       # bright letters next to a dark outline
    n = len(G); T = n / FPS
    if n < FPS: raise RuntimeError("the video is shorter than one second")
    M = np.array([(0, 0, 1, 0)] + M); D = np.array(D); HD = np.array([0] + [np.abs(hist[i] - hist[i - 1]).sum() / 2 for i in range(1, n)]); light = np.array([g.mean() for g in G]) / 255
    alike = lambda i, j: float(np.corrcoef(cv2.GaussianBlur(cv2.resize(G[i], (36, 64), interpolation=cv2.INTER_AREA), (0, 0), 2).ravel(), cv2.GaussianBlur(cv2.resize(G[j], (36, 64), interpolation=cv2.INTER_AREA), (0, 0), 2).ravel())[0, 1])
    C = np.array(tone); cuts, flashes = [], []
    far = lambda i, j: float(np.abs(C[i] - C[j]).mean())
    for i in range(3, n - 1):                                              # a flash: the colour of the whole picture jumps and comes back within half a second
        if far(i, i - 3) > 30 and (not flashes or i - flashes[-1] > .5 * FPS):
            back = [j for j in range(i + 1, min(n, i + int(.55 * FPS))) if far(j, i - 3) < .45 * far(i, i - 3) and alike(i - 3, j) > .6]
            if back: flashes.append(i)
    for i in peaks(np.where(HD > .16, D + 60 * HD, 0), 18, int(.27 * FPS)):   # a big change in one frame
        a, b = max(0, i - 3), min(n - 1, i + int(.6 * FPS)); near = min(n - 1, i + 1)
        if any(-3 <= i - f <= .6 * FPS for f in flashes): continue           # the flash itself is not a cut
        if M[i][3] > .6 and .9 < M[i][2] < 1.11 and HD[i] < .3: continue      # the same scene, only moving
        if alike(max(0, i - 1), near) < .9 and not (alike(a, b) > .93 and np.abs(hist[a] - hist[b]).sum() / 2 < .3): cuts.append(i)
    good = M[:, 3] > .35; ls = np.where(good, np.log(np.clip(M[:, 2], .5, 2)), 0)
    for c in cuts: ls[max(0, c - 1):c + 2] = 0
    jump = [i for i in peaks(np.abs(ls), .055, int(.27 * FPS)) if all(abs(i - c) > 4 for c in cuts)]; s2 = ls.copy()
    for i in jump: s2[max(0, i - 1):i + 2] = 0
    k = int(.3 * FPS); grow = np.abs(np.convolve(s2, np.ones(k), "same")); zoom = [i for i in peaks(grow, .05, int(.6 * FPS)) if all(abs(i - c) > 6 for c in cuts)]
    dx, dy = np.where(good, M[:, 0], 0), np.where(good, M[:, 1], 0); shake = np.zeros(n); w = 7
    for i in range(n - w):
        for v in (dx[i:i + w], dy[i:i + w]):
            r = v - v.mean(); e = np.abs(r) > .3
            if (np.diff(np.sign(r)) != 0).sum() >= 4 and e.sum() >= 4: shake[i + w // 2] = max(shake[i + w // 2], r.std())
    shakes = peaks(shake, .45, int(.6 * FPS)); size = [float(np.exp(abs(ls[max(0, i - 1):i + 2].sum())) - 1) for i in jump] + [float(np.exp(grow[i]) - 1) for i in zoom]
    X = np.array(text); on = X.reshape(n, -1).sum(1); ch = 0; last = None                       # captions: how often the bright text changes
    for i in range(0, n, 3):
        if on[i] < 12: last = None if last is not None and on[i] < 5 else last; continue
        if last is not None: q = np.logical_and(X[i], X[last]).sum() / max(1, np.logical_or(X[i], X[last]).sum())
        if last is None or q < .35: ch += 1; last = i
    per = lambda q: round(len(q) / T * 10, 2); sc = sorted(cuts + jump); shots = np.diff([0, *sc, n]) / FPS
    return {"seconds": round(T, 1), "cuts_per_10s": per(sc), "hard_cuts_per_10s": per(cuts), "jump_zooms_per_10s": per(jump), "zooms_per_10s": per(zoom), "zoom_size": round(float(np.median(size)), 3) if size else 0, "shakes_per_10s": per(shakes), "flashes_per_10s": per(flashes), "median_shot_s": round(float(np.median(shots)), 2),
            "motion": round(float(np.mean(np.minimum(D, 40))), 2), "caption_changes_per_s": round(ch / T, 2), **style.colour(small[::max(1, len(small) // 40)])}, cuts, light

def transcript(src):
    f = ROOT / f"work/{Path(src).stem}.json"
    if not f.exists() or f.stat().st_mtime < Path(src).stat().st_mtime: subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(src)], cwd=ROOT, check=True, capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    W_ = [w for q in json.loads(f.read_text(encoding="utf-8"))["segments"] for w in q["words"]]; f.unlink(); f.with_suffix(".txt").unlink(missing_ok=True); return W_

def sound(src, words=None):
    """Loudness, music under speech (estimated from the moments without words), bass, and where the beat drops."""
    x = mixer.read(src); T = len(x) / mixer.SR; words = transcript(src) if words is None else words; n = int(T * 100); act = np.zeros(n + 1, bool)
    for w in words: act[max(0, int(w["s"] * 100) - 5):int(w["e"] * 100) + 8] = True
    s = np.repeat(act[:n], mixer.SR // 100); y = x[:len(s)]; total = mixer.lufs(y); talk = mixer.lufs(y[s]) if s.mean() > .02 else None; quiet = mixer.lufs(y[~s]) if (~s).sum() > mixer.SR else None; voice = gap = None
    if talk is not None and quiet is not None: v = 10 ** (talk / 10) - 10 ** (min(quiet, talk - .5) / 10); voice = 10 * np.log10(max(v, 1e-7)); gap = round(float(quiet - voice), 1)
    m = y.mean(1); F = np.abs(np.fft.rfft(m[:len(m) // 2 * 2])) ** 2; fr = np.fft.rfftfreq(len(m) // 2 * 2, 1 / mixer.SR); b = beat_map.analyse(src); o = {"lufs": total, "speech_words_per_s": round(len(words) / T, 2), "speech_share": round(float(act.mean()), 2), "gap_vs_speech_lufs": gap, "bass_db": round(float(10 * np.log10(F[(fr > 30) & (fr < 160)].sum() / F[(fr > 30) & (fr < 12000)].sum())), 1), "bpm": b["bpm"], "beat_steady": b["steady"]}
    o["drop_s"] = b["drop_time"]; o["drop_place"] = round(b["drop_time"] / T, 2) if b["drop_time"] else None; return o

def analyse(src, words=None):
    p, cuts, _ = picture(src); a = sound(src, words); return {**p, **a}

PACE = ["cuts_per_10s", "zooms_per_10s", "zoom_size", "shakes_per_10s", "flashes_per_10s", "motion", "caption_changes_per_s", "gap_vs_speech_lufs", "bass_db", "drop_place", "speech_words_per_s", "median_shot_s"]
LOOK = ["brightness", "contrast", "shadow_level", "dark_share", "saturation", "red_saturation", "amber_saturation", "cyan_saturation"]
def calibrate(R):
    """Middle value of all references of one preset -> what the editor should do."""
    med = {}
    for k in PACE + LOOK: v = [r[k] for r in R if r.get(k) is not None]; med[k] = round(float(np.median(v)), 4) if v else None
    c, z = med["cuts_per_10s"] or 1, med["zooms_per_10s"] or 0; r = {"cut_every": round(float(np.clip(10 / max(c, .5), .9, 8)), 2), "punch_every": round(float(np.clip(10 / max(z, .8), 1.2, 9)), 2), "shakes_per_10s": round(min(4.0, med["shakes_per_10s"] or 0), 2), "flashes": (med["flashes_per_10s"] or 0) >= .4}
    if med["zoom_size"]: r["step"] = round(float(np.clip(med["zoom_size"], .06, .2)), 3)
    if med["gap_vs_speech_lufs"] is not None: g = float(np.clip(med["gap_vs_speech_lufs"], -20, -1)); r["music_db"] = [round(-14 + g - 9, 1), round(-14 + g, 1)]
    return med, r

def save(D): style.FILE.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8")
def update(D, preset):
    names = [k for k, v in D["references"].items() if v["preset"] == preset]
    if names: med, r = calibrate([D["references"][k]["measured"] for k in names]); D["presets"][preset] = {"measured_from": names, "targets": med, "render": r}

def show(m, title=""):
    print(f"\n{title}\n  length {m['seconds']}s   cuts {m['cuts_per_10s']}/10s (hard {m['hard_cuts_per_10s']}, jump zooms {m['jump_zooms_per_10s']}), middle shot {m['median_shot_s']}s\n  zooms {m['zooms_per_10s']}/10s of {100 * m['zoom_size']:.0f}%   shakes {m['shakes_per_10s']}/10s   flashes {m['flashes_per_10s']}/10s   motion {m['motion']}\n  contrast {m['contrast']}   shadows {m['shadow_level']}   saturation {m['saturation']} (red {m['red_saturation']}, amber {m['amber_saturation']}, cyan {m['cyan_saturation']})\n  speech {m['speech_words_per_s']} words/s   captions {m['caption_changes_per_s']} changes/s   loudness {m['lufs']} LUFS   gaps are {m['gap_vs_speech_lufs']} dB against speech   bass {m['bass_db']} dB   {m['bpm']} BPM, drop at {m['drop_s']}s")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("video", nargs="?"); ap.add_argument("--preset", choices=list(style.START)); ap.add_argument("--print", action="store_true"); ap.add_argument("--again", action="store_true", help="measure videos again that are already in the file"); a = ap.parse_args(); D = style.data()
    if a.video:
        m = analyse(a.video); show(m, Path(a.video).name)
        if not a.print:
            if not a.preset: sys.exit("Add --preset streamer_hype, football_aura or cinematic_drama, so I know what this video should teach.")
            D["references"][Path(a.video).name] = {"preset": a.preset, "measured": m}; update(D, a.preset); save(D)
        sys.exit()
    V = [(f, d.name) for d in sorted((ROOT / "reference_clips").iterdir()) if d.name in style.START for f in sorted(d.iterdir()) if f.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")]; loose = [f.name for f in (ROOT / "reference_clips").iterdir() if f.is_file() and f.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")]
    if loose: print("Move these into one of the preset folders first:", ", ".join(loose))
    if not V: sys.exit("No videos yet. Put 3 or more in reference_clips/streamer_hype (or football_aura, cinematic_drama) and run this again.")
    for f, preset in V:
        if f.name in D["references"] and not a.again: continue
        t = time.time(); m = analyse(f); D["references"][f.name] = {"preset": preset, "measured": m}; show(m, f"{f.name}  [{preset}]  {time.time() - t:.0f}s"); save(D)
    for p in style.START: update(D, p)
    save(D); print("\nPresets now measured from:", {k: len(v["measured_from"]) for k, v in D["presets"].items()})
