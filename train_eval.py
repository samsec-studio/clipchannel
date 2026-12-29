"""Stress test of the whole editor on footage already on this PC: renders three videos, checks each one, saves 360p copies to look at.
   python train_eval.py                    all three      python train_eval.py --only hype football
Results: output/train/ (full size and *_360p.mp4) and output/train/scorecard.json. Nothing is uploaded."""
import argparse, json, re, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; OUT = ROOT / "output/train"; PLANS = ROOT / "plans/train"; SL = ROOT / "temp/slices"

def part(pattern):
    """A downloaded part that is already here: (path, start time on the stream's clock)."""
    f = sorted(SL.glob(pattern), key=lambda p: -p.stat().st_size)
    if not f: raise SystemExit(f"Missing footage {pattern} in temp/slices. Fetch it first with vod_miner.py --slices plans/... --keep")
    return f[0], int(re.search(r"_(\d+)_\d+_hd", f[0].name)[1])

def hype():
    f, off = part("A9_aOWaeCt8_1682_*_hd.mp4")
    return {"preset": "streamer_hype", "music": "auto", "source": str(f), "offset": off, "fps": 30, "flashes": "auto", "page": None, "hype_words": {"$100": "green", "$1": "red"}, "climax_time": 1704.4, "segments": [{"start": 1699.0, "end": 1705.4}]}
def ranking():
    import slices
    p = slices.expand(json.loads((ROOT / "plans/top5_korea_v2.json").read_text(encoding="utf-8")))
    have = [(f, *map(int, re.search(r"_(\d+)_(\d+)_hd", f.name).groups())) for f in SL.glob("A9_aOWaeCt8_*_hd.mp4")]
    for s in p["segments"]:
        ok = [q for q in have if q[1] <= s["start_time"] and q[2] >= s["end_time"]]
        if not ok: raise SystemExit(f"The footage for {s['start_time']} s is not in temp/slices any more.")
        f, off, _ = max(ok, key=lambda q: q[2] - q[1]); s["source"], s["offset"] = str(f), off
    return {**p, "preset": "streamer_hype", "fps": 30, "gate": "warn"}
def football():
    f, off = part("QmMJgqAf_vk_7098_*_hd.mp4")
    import visual_emotion_miner as v
    W, total = v.windows(f); p = v.plan(f, W, total, "football_aura"); p["offset"] = 0; return p

TESTS = {"hype": ("Streamer hype clip", hype), "ranking": ("Top 5 ranking", ranking), "football": ("Football aura clip", football)}

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--only", nargs="+", choices=list(TESTS)); a = ap.parse_args(); sys.path[:0] = [str(ROOT), str(ROOT / "tools")]; OUT.mkdir(parents=True, exist_ok=True); PLANS.mkdir(parents=True, exist_ok=True)
    import qa_check
    cards = {}
    for key in a.only or TESTS:
        title, make = TESTS[key]; t = time.time(); print(f"\n=== {title} ===", flush=True)
        try:
            p = make(); p["out"] = f"output/train/{key}.mp4"; f = PLANS / f"{key}.json"; f.write_text(json.dumps(p, indent=1, ensure_ascii=False), encoding="utf-8")
            r = subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(f), "--no-qa", *(["--mode", "ranking"] if key == "ranking" else [])], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            print("\n".join(l for l in r.stdout.splitlines() if re.match(r"gate:|\d+\.\ds|music:|DONE", l)))
            if r.returncode: raise RuntimeError((r.stderr.strip().splitlines() or r.stdout.strip().splitlines() or ["?"])[-1][:400])
            out = ROOT / p["out"]; cards[key] = qa_check.check(out)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-vf", "scale=360:-2:flags=lanczos", "-c:v", "libx264", "-preset", "fast", "-crf", "28", "-c:a", "aac", "-b:a", "80k", "-movflags", "+faststart", str(out.with_name(key + "_360p.mp4"))], check=True)
            cards[key]["render_seconds"] = round(time.time() - t)
        except (RuntimeError, SystemExit, subprocess.CalledProcessError, OSError) as x: cards[key] = {"score": 0, "passed": False, "problem": str(x)}; print("FAILED:", x)
        (OUT / "scorecard.json").write_text(json.dumps(cards, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n" + "\n".join(f"{TESTS[k][0]:<22} {'passed' if c['passed'] else 'NOT passed':<11} score {c['score']}" + (f"  ({c['render_seconds']}s)" if "render_seconds" in c else "") for k, c in cards.items()))
if __name__ == "__main__": sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); main()
