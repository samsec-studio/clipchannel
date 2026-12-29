"""Studies your role-model channels and reports their pacing (cuts, zooms, length, sound). It never changes colour, brightness or any editing setting.
   python role_model_trainer.py          shows what would be downloaded and stops
   python role_model_trainer.py --yes    study and report"""
import argparse, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, harvest_role_models as harvest, style

def unfit(m, video=None):
    """Why a sample should not count as a benchmark, or None. Raw uploads (no cuts), dark, washed-out and damaged files teach nothing about editing."""
    if m.get("cuts_per_10s") == 0: return "no cuts (raw upload)"
    if m.get("brightness") is not None and m["brightness"] < .12 or (m.get("dark_share") or 0) > .8: return "too dark"
    if (m.get("brightness") or 0) > .9: return "washed out"
    if video and subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], capture_output=True).returncode: return "damaged file"
    return None

def report():
    D = style.data(); print("\nPACING REPORT (editing and colour presets are locked; nothing was changed)")
    for name, p in D["presets"].items(): A.show(p["pacing"], f"{name}: from {len(p['measured_from'])} videos")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); a = ap.parse_args()
    if not harvest.study(a.yes, unfit): sys.exit()
    report()
