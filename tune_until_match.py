"""Renders a test clip with a preset, measures it the same way the references were measured, and adjusts the preset until it matches (at most 3 renders).
   python tune_until_match.py streamer_hype [--plan plans/train/hype.json]
The score compares measurable things only (pace, zooms, shakes, colour, sound balance). 90% does not mean it looks as good."""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, style, qa_check
# what is compared: (how far off counts as completely different, weight)
SCORE = {"cuts_per_10s": (5, 2.0), "zooms_per_10s": (5, 1.0), "shakes_per_10s": (4, .8), "flashes_per_10s": (1.5, .5), "motion": (8, .8), "contrast": (.12, 1.2), "saturation": (.25, 1.2), "shadow_level": (.1, .8), "brightness": (.2, .8), "red_saturation": (.3, .4), "amber_saturation": (.3, .4), "cyan_saturation": (.3, .4), "gap_vs_speech_lufs": (10, 1.0), "bass_db": (10, .5)}
DEFAULT = {"streamer_hype": "plans/train/hype.json", "football_aura": "plans/train/football.json", "cinematic_drama": "plans/train/football.json"}

def match(m, t):
    rows = {k: (m.get(k), t[k], max(0.0, 1 - abs(m[k] - t[k]) / s), w) for k, (s, w) in SCORE.items() if t.get(k) is not None and m.get(k) is not None}
    return round(100 * sum(r[2] * r[3] for r in rows.values()) / max(1e-9, sum(r[3] for r in rows.values()))), rows

def adjust(R, rows):
    R = dict(R); ratio = lambda k: (rows[k][1] + .3) / (rows[k][0] + .3) if k in rows else 1.0; clip = lambda v, a, b: round(min(b, max(a, v)), 3)
    R["cut_every"] = clip(R.get("cut_every", 3) / ratio("cuts_per_10s") ** .7, .8, 8); R["punch_every"] = clip(R.get("punch_every", 4) / ratio("zooms_per_10s") ** .6, 1.2, 9)
    R["shakes_per_10s"] = clip(R.get("shakes_per_10s", 1) * ratio("shakes_per_10s") ** .7, 0, 4)
    if "motion" in rows: R["step"] = clip(R.get("step", .12) * ratio("motion") ** .4, .05, .2)
    if "flashes_per_10s" in rows: R["flashes"] = rows["flashes_per_10s"][1] >= .4
    if "brightness" in rows: R["vignette"] = clip(R.get("vignette", 0) + 1.2 * (rows["brightness"][0] - rows["brightness"][1]), -.2, .4)
    if "gap_vs_speech_lufs" in rows: g = rows["gap_vs_speech_lufs"][1] - rows["gap_vs_speech_lufs"][0]; a, b = R.get("music_db", [-26, -16]); R["music_db"] = [clip(a + .6 * g, -34, -12), clip(b + .6 * g, -24, -6)]
    return R

def tune(preset, plan_path=None, goal=90, rounds=3):
    P = style.load(preset); T = P["targets"]
    if not T: print(f"{preset}: no references measured yet. Put videos in reference_clips/{preset}/ and run analyze_reference.py, or run role_model_trainer.py."); return None
    base = json.loads((ROOT / (plan_path or DEFAULT[preset])).read_text(encoding="utf-8")); R = P["render"]; best = None
    for i in range(1, rounds + 1):
        p = {**base, "preset": preset, "fps": 30, "tune": {"render": R}, "out": f"output/train/tune_{preset}.mp4"}; f = ROOT / f"plans/train/tune_{preset}.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(f), "--no-qa"], cwd=ROOT, capture_output=True, text=True, errors="replace")
        if r.returncode: print("render failed:", (r.stderr.strip().splitlines() or ["?"])[-1][:300]); return None
        out = ROOT / p["out"]; score, rows = match(A.analyse(out), T); ok = qa_check.check(out, quiet=True)["passed"]
        print(f"round {i}: style match {score}%, quality check {'passed' if ok else 'NOT passed'}")
        for k, (got, want, s, _) in sorted(rows.items(), key=lambda q: q[1][2])[:4]: print(f"    furthest: {k:<20} got {got}  wanted {want}")
        if ok and (best is None or score > best[0]): best = (score, R)
        if ok and score >= goal: break
        R = adjust(R, rows)
    if best:
        D = style.data(); D["presets"][preset]["render"] = best[1]; D["presets"][preset]["match"] = best[0]; A.save(D); print(f"{preset}: kept the best settings ({best[0]}%" + (")" if best[0] >= goal else f", below the {goal}% goal)"))
    return best and best[0]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("preset", choices=list(style.START)); ap.add_argument("--plan"); a = ap.parse_args(); tune(a.preset, a.plan)
