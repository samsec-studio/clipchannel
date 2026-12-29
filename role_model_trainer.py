"""Studies your role-model channels and reports their pacing (cuts, zooms, length, sound). It never changes colour, brightness or any editing setting.
   python role_model_trainer.py          shows what would be downloaded and stops
   python role_model_trainer.py --yes    study and report"""
import argparse, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, harvest_role_models as harvest, style

def report():
    D = style.data(); print("\nPACING REPORT (editing and colour presets are locked; nothing was changed)")
    for name, p in D["presets"].items(): A.show(p["pacing"], f"{name}: from {len(p['measured_from'])} videos")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); a = ap.parse_args()
    if not harvest.study(a.yes): sys.exit()
    report()
