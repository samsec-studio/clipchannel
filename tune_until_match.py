"""Renders one test clip with a locked preset and reports how its pacing compares with the measured references. It changes no setting.
   python tune_until_match.py streamer_hype [--plan plans/train/hype.json]"""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, style, qa_check
DEFAULT = {"streamer_hype": "plans/train/hype.json", "football_aura": "plans/train/football.json", "cinematic_drama": "plans/train/football.json"}
SHOWN = ["seconds", "cuts_per_10s", "zooms_per_10s", "shakes_per_10s", "flashes_per_10s", "motion"]

def compare(preset, plan_path=None):
    T = style.data()["presets"].get(preset, {}).get("pacing")
    if not T: print(f"{preset}: no references measured yet. Run role_model_trainer.py."); return
    p = {**json.loads((ROOT / (plan_path or DEFAULT[preset])).read_text(encoding="utf-8")), "preset": preset, "fps": 30, "out": f"output/train/tune_{preset}.mp4"}; f = ROOT / f"plans/train/tune_{preset}.json"; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(f), "--no-qa"], cwd=ROOT, capture_output=True, text=True, errors="replace")
    if r.returncode: print("render failed:", (r.stderr.strip().splitlines() or ["?"])[-1][:300]); return
    m = A.analyse(ROOT / p["out"]); print(f"{preset}: quality check {'passed' if qa_check.check(ROOT / p['out'], quiet=True)['passed'] else 'NOT passed'}")
    for k in SHOWN: print(f"    {k:<18} ours {m.get(k)}   references {T.get(k)}")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("preset", choices=list(style.START)); ap.add_argument("--plan"); a = ap.parse_args(); compare(a.preset, a.plan)
