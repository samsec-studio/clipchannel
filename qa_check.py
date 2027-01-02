"""Quality check for a finished video. make_clip.py runs it after every render.
   python qa_check.py [output/clip.mp4 ...]     no name = every finished video in output/; prints a scorecard; the result is also saved in state/qa/
FAIL = do not post. warn = look at it yourself. Videos made by this editor have extra data in work/<name>.qa.json (captions, badge, story times); without it those checks are skipped."""
import argparse, json, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import cv2, numpy as np
import look, onscreen
SAFE = (onscreen.SIDE, 1 - onscreen.SIDE, onscreen.TOP, onscreen.BOTTOM); STILL, STILL_MAX = .35, 2.2
SHARP_FAIL, SHARP_WARN, FINE_FAIL, FINE_WARN = 3, 5, 1.08, 1.15          # measured here: real 1080p footage 5-19 and 1.17-1.39, enlarged 480p 1.0-1.05
sh = lambda c, **k: subprocess.run(c, capture_output=True, **k)

def info(f):
    q = json.loads(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,avg_frame_rate", "-of", "json", str(f)]).stdout); v = next(s for s in q["streams"] if s["codec_type"] == "video"); n, d = map(int, v["avg_frame_rate"].split("/")); return v["width"], v["height"], n / max(1, d), float(q["format"]["duration"]), any(s["codec_type"] == "audio" for s in q["streams"])

def sharpness(f, w, h, dur, n=14):
    """Laplacian variance of the footage between the leaderboard and the captions, where nothing is drawn. Second number: how much fine detail would be lost at half size; an enlarged small picture loses almost nothing. Measured at 1080 wide, where the limits above come from."""
    y0, y1 = int(.40 * h), int(.57 * h); L, R = [], []
    def one(t): b = sh(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(f), "-frames:v", "1", "-vf", f"crop=iw:{(y1 - y0) // 2 * 2}:0:{y0 // 2 * 2},scale=1080:-2:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-"]).stdout; return np.frombuffer(b, np.uint8).reshape(-1, 1080) if b and len(b) % 1080 == 0 else None
    with ThreadPoolExecutor(3) as ex: F = [g for g in ex.map(one, np.linspace(.04, .94, n) * dur) if g is not None]
    for g in F:
        soft = cv2.resize(cv2.resize(g, (g.shape[1] // 2, g.shape[0] // 2), interpolation=cv2.INTER_AREA), (g.shape[1], g.shape[0]), interpolation=cv2.INTER_CUBIC); a, b = cv2.Laplacian(g, cv2.CV_64F).var(), cv2.Laplacian(soft, cv2.CV_64F).var(); L.append(a); R.append(a / max(b, .5))
    return (float(np.percentile(L, 70)), float(np.percentile(R, 70))) if L else (0.0, 0.0)

def loudness(f):
    e = sh(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-vn", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]).stderr.decode("utf-8", "replace"); i, p = re.findall(r"I:\s+(-?[\d.]+) LUFS", e), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e); return float(i[-1]) if i else None, float(p[-1]) if p else None

def still(f, dur):
    """Longest stretch without any movement, and seconds of black."""
    w, h = 270, 480; p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(f), "-an", "-vf", f"fps=10,scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=w * h * 20); prev = None; run = best = at = black = 0; i = 0; B = []
    while len(b := p.stdout.read(w * h)) == w * h:
        g = np.frombuffer(b, np.uint8).reshape(h, w)[int(.39 * h):int(.60 * h)].astype(np.int16); B.append(g); black += g.max() < 24
        if len(B) > 2:                                                       # compared with 0.2 s earlier, so a slow drift is seen too
            d = np.abs(g - B[-3]).mean(); run = run + 1 if d < STILL else 0
            if run > best: best, at = run, i
        B = B[-3:]; i += 1
    p.wait(); return best / 10, max(0, (at - best) / 10), black / 10

def caption_boxes(ass, dur, fps=20):
    """Draws only the captions on grey and measures the box they really cover: [(time, x0, y0, x1, y1)] in 0..1."""
    from common import FONTS
    L = ass.read_text(encoding="utf-8-sig").splitlines(); k = [l for l in L if not l.startswith("Dialogue:") or (",caption," in l[:70] and not l.startswith("Dialogue: 0"))]; tmp = ass.with_name(ass.stem + "_qa.ass"); tmp.write_text("\n".join(k), encoding="utf-8-sig"); w, h = 540, 960; O = []
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c=gray:s={w}x{h}:r={fps}:d={dur:.2f}", "-vf", f"ass={tmp.name}:fontsdir=../{FONTS.relative_to(ROOT).as_posix()},format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, cwd=ass.parent, bufsize=w * h * 10); base = None; i = 0
    while len(b := p.stdout.read(w * h)) == w * h:
        g = np.frombuffer(b, np.uint8).reshape(h, w); m = np.abs(g.astype(np.int16) - int(np.median(g[:4]))) > 45
        if m.any(): y, x = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0)); O.append((i / fps, x[0] / w, y[0] / h, (x[-1] + 1) / w, (y[-1] + 1) / h))
        i += 1
    p.wait(); tmp.unlink(); return O

def check(f, quiet=False):
    f = Path(f); t0 = time.time(); w, h, fps, dur, has = info(f); side = ROOT / f"work/{f.stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}; R = []
    def add(name, value, ok, target, warn=False): R.append({"check": name, "value": value, "target": target, "result": "pass" if ok else "warn" if warn else "FAIL"})
    ass = ROOT / f"work/{q['ass']}" if q.get("ass") else None
    with ThreadPoolExecutor(3) as ex:
        a, b, c, d = ex.submit(sharpness, f, w, h, dur), ex.submit(loudness, f), ex.submit(still, f, dur), ex.submit(caption_boxes, ass, dur) if ass and ass.exists() else None; (lap, fine), (lufs, peak), (hold, at, black), boxes = a.result(), b.result(), c.result(), d.result() if d else None
    add("size", f"{w}x{h}", (w, h) == (look.W, look.H), f"{look.W}x{look.H}"); add("frames per second", round(fps, 1), fps >= 59.9, "60")
    soft = q.get("source_least", 1080) < 1080                              # a meme or streamer clip of Doomroast: a phone picture costs points, but does not stop it (user, 2027-01-01)
    add("sharpness (Laplacian)", round(lap, 1), lap >= SHARP_WARN, f"{SHARP_WARN}+", soft or lap >= SHARP_FAIL); add("real detail (not enlarged)", round(fine, 2), fine >= FINE_WARN, f"{FINE_WARN}+", soft or fine >= FINE_FAIL)
    if q.get("source_height"): import quality_gate; least = q.get("source_least") or quality_gate.rules()["min_height"]; add("source footage", f"{q['source_height']}p", q["source_height"] >= least, f"{least}p or more")
    add("loudness", f"{lufs} LUFS", lufs is not None and abs(lufs + 14) <= 1, "-14 +/- 1"); add("true peak", f"{peak} dBTP", peak is not None and peak <= -1, "-1 or lower")
    add("longest still picture", f"{hold:.1f}s" + (f" at {at:.1f}s" if hold > 1 else ""), hold <= STILL_MAX, f"{STILL_MAX}s or less"); add("black picture", f"{black:.1f}s", black <= .5, "0.5s or less")
    if boxes is not None and boxes:
        low = q.get("caption_bottom", SAFE[3]); X0, Y0, X1, Y1 = min(o[1] for o in boxes), min(o[2] for o in boxes), max(o[3] for o in boxes), max(o[4] for o in boxes); out = [o for o in boxes if o[1] < SAFE[0] - .002 or o[3] > SAFE[1] + .002 or o[2] < SAFE[2] or o[4] > low]
        add("captions in the safe area", f"x {100 * X0:.0f}-{100 * X1:.0f}%, y {100 * Y0:.0f}-{100 * Y1:.0f}%" + (f", {len(out)} moments outside, first {out[0][0]:.1f}s" if out else ""), not out, f"x 12-88%, y 16-{100 * low:.0f}%")
        hit = [(o[0], u["name"]) for o in boxes for u in q.get("ui", []) if u["from"] <= o[0] < u["to"] and o[1] < u["box"][2] and o[3] > u["box"][0] and o[2] < u["box"][3] and o[4] > u["box"][1]]; add("captions over other graphics", f"{len(hit)} moments" + (f", first {hit[0][0]:.1f}s ({hit[0][1]})" if hit else ""), not hit, "0")
    if q:
        import sponsor
        used = [u["name"] for u in q.get("ui", []) if u["to"] - u["from"] > 5 and sponsor.overlaps(u["box"]) and not (u["name"] == "header" and q.get("preset") == "wasted_meme")] + (["captions"] if any(sponsor.overlaps(o[1:5]) for o in boxes or []) else [])
        # the hook at y 22% is gone after four seconds and does not count; on a meme it stays, which the user wants (2027-01-01)
        add("sponsor slot clear", ", ".join(used) or "empty", not used, "x 75-95%, y 18-35% empty", True)
    if q.get("off_beat") is not None: add("cuts on real kicks and snares", f"{q['off_beat']:.3f}s off at most", q["off_beat"] <= .05, "within 0.05s", True)
    if q.get("preset") in ("streamer_hype", "football_aura") or q.get("subtitles"): add("kinetic captions", f"{len(boxes or [])} frames with words", bool(boxes), "present")
    if q.get("story"):
        for s in q["story"]:
            p = s.get("phases")
            if not p and s["ok"]: continue                              # silent scenes and meme clips have no three-part story to judge
            add(f"story {s['story']}", " / ".join(f"{x:.1f}" for x in p) + "s" if p else (s.get("why") or ["no speech"])[0], s["ok"], "3-4 / 3-5 / 1-1.5s", q.get("gate") == "warn")
        add("cuts inside words", str(len(q.get("edge_problems", []))) + (f": {q['edge_problems'][0]}" if q.get("edge_problems") else ""), not q.get("edge_problems"), "0", q.get("gate") == "warn")
    n = {k: sum(r["result"] == k for r in R) for k in ("pass", "warn", "FAIL")}; o = {"file": str(f), "score": round(100 * (n["pass"] + .5 * n["warn"]) / len(R)), "passed": not n["FAIL"], "checks": R, "seconds": round(dur, 1)}
    (ROOT / "state/qa").mkdir(parents=True, exist_ok=True); (ROOT / f"state/qa/{f.stem}.json").write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
    if not quiet: card(o); print(f"  checked in {time.time() - t0:.0f}s", flush=True)
    return o

def failed(o):
    """Which checks a video failed, for the owner, as short lines; [] when it passed. Without any words that are said in it: build logs are public."""
    quiet = ("cuts inside words", "story "); L = [r for r in o["checks"] if r["result"] == "FAIL"]
    return ["failed the picture and sound check: " + "; ".join(r["check"].split(" (")[0] if r["check"].startswith(quiet) else f"{r['check'].split(' (')[0]} {r['value']} (needs {r['target']})" for r in L[:3])] if L else []

def card(o):
    print(f"\n{Path(o['file']).name}  ({o['seconds']}s)   {'PASSED' if o['passed'] else 'NOT PASSED'}   score {o['score']}/100")
    for r in o["checks"]: print(f"  {r['result']:<5} {r['check'][:38]:<39} {str(r['value']):<46} target {r['target']}")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("video", nargs="*"); a = ap.parse_args(); V = a.video or sorted(f for f in (ROOT / "output").rglob("*.mp4") if not f.stem.endswith(("_preview", "_360p"))); R = [check(f) for f in V]
    print(f"\n{sum(r['passed'] for r in R)} of {len(R)} videos passed"); sys.exit(0 if all(r["passed"] for r in R) else 1)
