"""Studies your role-model channels, then tunes each preset against what it measured, and prints the style report.
   python role_model_trainer.py          shows what would be downloaded and stops
   python role_model_trainer.py --yes    study and tune"""
import argparse, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, harvest_role_models as harvest, style, tune_until_match as tuner

def report():
    D = style.data(); print("\nSTYLE DNA REPORT")
    for name, p in D["presets"].items():
        t = p.get("targets")
        if t: A.show({**t, "seconds": "-", "hard_cuts_per_10s": "-", "jump_zooms_per_10s": "-", "lufs": "-", "bpm": "-", "drop_s": "-", "zoom_size": t.get("zoom_size") or 0}, f"{name}: from {len(p['measured_from'])} videos" + (f", our match {p['match']}%" if "match" in p else ""))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); a = ap.parse_args()
    if not harvest.study(a.yes): sys.exit()
    for preset in style.START:
        if style.load(preset)["targets"] and (ROOT / tuner.DEFAULT[preset]).exists(): tuner.tune(preset)
    report()
