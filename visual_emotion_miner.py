"""Finds strong moments in scenes with little talking: faces close to the camera, emotion on them, sudden movement followed by a still moment,
fast cutting and swelling sound. Then builds a setup -> slow close-up -> beat montage edit plan.
   python visual_emotion_miner.py video.mp4 [--preset football_aura|cinematic_drama] [--render] [--force]
Use footage you are allowed to use. The scores are measurements, not understanding: look at the result before posting."""
import argparse, json, subprocess, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import cv2
import extract_signals, mood_matcher, mp_vision
FPS, W, H = 4, 640, 360
EMOTIONS = ("browInnerUp", "eyeWideLeft", "eyeWideRight", "browDownLeft", "browDownRight", "mouthFrownLeft", "mouthFrownRight", "mouthSmileLeft", "mouthSmileRight", "jawOpen")

def duration(p): return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout)

def look_at(src):
    """4 pictures a second: picture change (cuts), movement, biggest face size and its expression."""
    det = mp_vision.face_landmarker(faces=3); p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-an", "-vf", f"fps={FPS},scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 12)
    R = []; prev = hist = None
    while len(b := p.stdout.read(W * H * 3)) == W * H * 3:
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3); g = cv2.cvtColor(cv2.resize(f, (160, 90)), cv2.COLOR_BGR2GRAY); h = cv2.calcHist([cv2.cvtColor(cv2.resize(f, (160, 90)), cv2.COLOR_BGR2HSV)], [0, 1], None, [18, 8], [0, 180, 0, 256]); cv2.normalize(h, h, 1, 0, cv2.NORM_L1)
        cut = hist is not None and float(cv2.compareHist(hist, h, cv2.HISTCMP_BHATTACHARYYA)) > .35
        move = 0.0 if prev is None or cut else float(np.linalg.norm(cv2.calcOpticalFlowFarneback(prev, g, None, .5, 2, 13, 2, 5, 1.1, 0), axis=2).mean()); prev, hist = g, h
        r = det.detect(mp_vision.image(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))); size, emo, cx = 0.0, 0.0, None
        for marks, shapes in zip(r.face_landmarks, r.face_blendshapes):
            x, y = [q.x for q in marks], [q.y for q in marks]; a = max(0, max(y) - min(y))
            if a > size: size = a; cx = (max(x) + min(x)) / 2; v = {c.category_name: c.score for c in shapes}; emo = max(v.get(k, 0) for k in EMOTIONS)
        R.append((cut, move, size, emo, cx))
    p.wait(); return R

def windows(src, step=.5, size=2.0):
    """Every 2-second window with its measurements and one score."""
    R = look_at(src); F = extract_signals.features(src); n = len(F) // 10; loud = np.percentile(F[:n * 10].reshape(n, 10, 3)[:, :, 0], 80, axis=1) if n else np.zeros(1); med = np.median(loud)
    mv = np.array([r[1] for r in R]) if R else np.zeros(1); hi_move = np.percentile(mv, 80) + 1e-6; out = []; total = len(R) / FPS
    for t in np.arange(0, max(.1, total - size), step):
        q = R[int(t * FPS):int((t + size) * FPS)]; a = loud[int(t * 10):int((t + size) * 10)]
        if not q or not len(a): continue
        cuts = sum(r[0] for r in q) / size; face = float(np.percentile([r[2] for r in q], 75)); emo = float(np.percentile([r[3] for r in q], 75)); move = float(np.mean([r[1] for r in q])); before = mv[max(0, int((t - 2) * FPS)):int(t * FPS)]; prior = loud[max(0, int((t - 1.5) * 10)):int(t * 10)]
        hold = float(len(before) and before.max() > hi_move and move < .6 * before.max() and face > .25)          # action, then a still close-up
        swell = float(np.clip((a.max() - med) / 12, 0, 1)); impact = float(np.clip((a.max() - (prior.min() if len(prior) else a.max()) - 12) / 15, 0, 1))
        score = 2.0 * min(1, face / .45) + 1.6 * min(1, emo / .6) + 1.2 * min(1, move / hi_move) + .8 * min(1, cuts) + 1.0 * hold + .9 * swell + .9 * impact
        xs = [r[4] for r in q if r[4] is not None]
        out.append({"t": round(float(t), 2), "score": round(float(score), 2), "face": round(face, 3), "emotion": round(emo, 2), "move": round(move, 2), "cuts_per_s": round(cuts, 2), "action_then_hold": bool(hold), "swell": round(swell, 2), "impact": round(impact, 2), "face_x": round(float(np.median(xs)), 3) if xs else None})
    return out, total

def speech_rate(src, total):
    import analyze_reference; return len(analyze_reference.transcript(src)) / max(1, total)

def plan(src, W_, total, preset):
    """Setup (wide, moving) -> close-up at 0.70x -> montage of short cuts on the beat."""
    track = mood_matcher.choose(preset, quiet=False); bpm = next((t["bpm"] for t in mood_matcher.library() if str(ROOT / t["file"]) == track), 120); beat = 60 / bpm
    cut = beat * max(1, round(.7 / beat)); cut = cut if .5 <= cut <= .9 else .7
    close = max((w for w in W_ if w["t"] >= 3), key=lambda w: 2 * min(1, w["face"] / .45) + w["emotion"] + .3 * w["score"], default=W_[0])
    early = [w for w in W_ if w["t"] + 4 <= close["t"]] or [w for w in W_ if w["t"] < close["t"]] or W_[:1]
    setup = max(early, key=lambda w: w["move"] - w["face"] + .1 * w["score"] - .02 * (close["t"] - w["t"]))
    peaks = []
    for w in sorted(W_, key=lambda w: -w["score"]):
        if all(abs(w["t"] - x["t"]) >= 2 for x in peaks + [close, setup]): peaks.append(w)
        if len(peaks) >= 8: break
    fit = lambda a, d: (round(max(0, min(a, total - d - .05)), 2), round(max(0, min(a, total - d - .05)) + d, 2))
    S = []; a, b = fit(setup["t"], min(4.0, max(2.5, total * .25))); S.append({"start": a, "end": b, "focus": setup["face_x"] or .5})
    a, b = fit(close["t"], 3.5); S.append({"start": a, "end": b, "focus": close["face_x"] or .5, "speed_ramp": [{"start": a, "end": b, "speed": .7}], "smooth": True, "transition": "vblur"})
    first = len(S); used = 0
    for i, w in enumerate(sorted(peaks, key=lambda w: w["t"])):
        if used + cut > 7: break
        a, b = fit(w["t"] + .6, cut); S.append({"start": a, "end": b, "focus": w["face_x"] or .5, "transition": "cut", "exposures": [a + .01], "mute": i > 0}); used += cut
    if len(S) == first: raise SystemExit("The video is too short or too quiet to build a montage from.")
    return {"preset": preset, "style": "hype", "music": "auto", "gate": "off", "captions": False, "flashes": [], "punch": "off", "shake": "off", "climax_time": S[first]["start"] + .05, "climax_seg": first, "source": str(Path(src).resolve()), "fps": 30, "segments": S}

def run(src, preset="football_aura", render=False, force=False):
    t0 = time.time(); total = duration(src); rate = speech_rate(src, total)
    W_, total = windows(src); print(f"{total:.0f}s of video, {rate:.2f} words a second, measured in {time.time() - t0:.0f}s")
    for w in sorted(W_, key=lambda w: -w["score"])[:5]: print(f"  {w['t']:6.1f}s  score {w['score']:.1f}  face {w['face']:.2f}  emotion {w['emotion']:.2f}  movement {w['move']:.1f}" + ("  action then hold" if w["action_then_hold"] else ""))
    if rate >= .5 and not force: print("There is a lot of talking here, so the normal word-based miner will do better. Add --force to use this one anyway."); return None
    out = ROOT / f"plans/visual_{Path(src).stem[:40]}.json"; out.parent.mkdir(exist_ok=True); out.write_text(json.dumps(plan(src, W_, total, preset), indent=1), encoding="utf-8"); print(f"plan: {out.relative_to(ROOT)}")
    if render: subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(out), "--preview"], cwd=ROOT, check=True)
    return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("video"); ap.add_argument("--preset", choices=["football_aura", "cinematic_drama", "streamer_hype"], default="football_aura"); ap.add_argument("--render", action="store_true"); ap.add_argument("--force", action="store_true"); a = ap.parse_args(); run(a.video, a.preset, a.render, a.force)
