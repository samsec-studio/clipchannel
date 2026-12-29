"""Six different moments are rendered and measured; only the best two go on.
   python render_tournament.py render --niche streamers --slot 0     one candidate -> output/tournament/streamers_0.mp4 + .json
   python render_tournament.py pick --keep 2                          ranks every .json there and delivers the winners
   python render_tournament.py all --niche streamers                  all six one after another on this PC (slow)
   python render_tournament.py research --niche couples_meme          finds posts only and sends the links to Telegram
The score is about picture and sound: the quality check, sharpness, movement, cuts on the beat, loudness. It cannot tell which moment is funnier."""
import argparse, json, os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, outlier_multiplier, vault_scheduler, youtube_scheduler as yts
DIR, COUNT, CI = ROOT / "output/tournament", 6, bool(os.environ.get("GITHUB_ACTIONS"))

def motion(f):
    """How much the amount of movement changes over the clip (0 = the same all the way)."""
    import numpy as np
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-an", "-vf", "fps=8,scale=90:160,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    F = np.frombuffer(b[:len(b) // 14400 * 14400], np.uint8).reshape(-1, 14400).astype(np.int16)
    return float(np.abs(np.diff(F, axis=0)).mean(1).std()) if len(F) > 2 else 0.0

def beat_sync(cuts, beats):
    """Share of cuts within 0.1 s of a beat, or None when there is nothing to compare."""
    return sum(min(abs(c - b) for b in beats) <= .1 for c in cuts) / len(cuts) if cuts and beats else None

def score(report, moved, sync, sharp_warn):
    value = lambda name: next((c["value"] for c in report["checks"] if c["check"] == name), None)
    sharp = float(value("sharpness (Laplacian)") or 0); lufs = str(value("loudness") or "-20").split()[0]; lufs = float(lufs) if lufs != "None" else -20
    return round(report["score"] + 10 * min(sharp / (2 * sharp_warn), 1) + 10 * min(moved / 8, 1) + 10 * (sync or 0) - 5 * min(abs(lufs + 14), 4), 1)

def render(niche, slot):
    import auto_director as director, promo, qa_check, slices, viral_radar as radar, vod_miner
    DIR.mkdir(parents=True, exist_ok=True); cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); h = yts.history(); name = f"{niche}_{slot}"
    S = [s for s in radar.streams() if s["posted"] > time.time() - cfg["newest_days"] * 86400]; follow = outlier_multiplier.pending(h)
    if follow and follow["niche"] == niche and follow.get("who"): S = [s for s in S if s["who"] == follow["who"]] or S
    ms = director.moments(S[:cfg["streams_to_check"] * 2], niche, h.get("used", []), set(follow["words"] if follow else ()), COUNT)      # every slot sees the same list
    if slot >= len(ms): print(f"{name}: only {len(ms)} moments today, nothing to do"); return
    m = ms[slot]; files = slices.fetch_all([(m["url"], m["start"], m["end"])], vod_miner.yt); out = DIR / f"{name}.mp4"
    r = director.plan([m], files, niche, str(out), promo.badge(niche), 1)
    if not r: print(f"{name}: no complete story in this moment"); return
    plan, used, meta = r; plan["fps"] = cfg.get("fps", 60); p = ROOT / f"plans/auto_tournament_{name}.json"; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    c = subprocess.run([sys.executable, "tools/make_clip.py", str(p), "--no-qa"], cwd=ROOT, capture_output=CI)
    for f, _ in files: Path(f).unlink(missing_ok=True)
    if c.returncode or not out.exists(): sys.exit(f"{name}: the render failed (exit {c.returncode})")
    import vision_critic
    seen = vision_critic.gate(p, out); report = qa_check.check(out, quiet=True); side = ROOT / f"work/{out.stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    moved, sync = motion(out), beat_sync(q.get("cuts"), q.get("beats"))
    out.with_suffix(".json").write_text(json.dumps({"name": name, "niche": niche, "score": score(report, moved, sync, qa_check.SHARP_WARN), "passed": report["passed"] and seen["passed"], "beat_sync": sync, "motion": round(moved, 2),
        "moment": {"video": m["video"], "start": m["start"], "end": m["end"]}, "who": director.names(used), "title": meta["title"], "description": meta["description"], "tags": meta["tags"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: rendered and measured")

def rank(rows):
    """Passing the quality check comes first, then the score."""
    return sorted(rows, key=lambda r: (r["passed"], r["score"]), reverse=True)

def pick(keep):
    rows = rank([json.loads(f.read_text(encoding="utf-8")) for f in DIR.glob("*.json")]) if DIR.exists() else []
    if not rows: sys.exit("No candidates to choose from.")
    for i, r in enumerate(rows): print(f"{i + 1}. {r['name']}: score {r['score']}" + ("" if r["passed"] else " (failed the check)") + ("  <- winner" if i < keep and r["passed"] else ""))
    h = yts.history(); win = ROOT / "output/winners"; win.mkdir(parents=True, exist_ok=True)
    for r in [r for r in rows[:keep] if r["passed"]]:
        f = win / f"{r['name']}.mp4"; shutil.copyfile(DIR / f"{r['name']}.mp4", f)
        (win / f"{r['name']}.txt").write_text(f"{r['title']}\n\n{r['description']}\n\nTags: {', '.join(r['tags'])}\n", encoding="utf-8")
        h.setdefault("used", []).append({**r["moment"], "made": f"auto_{time.strftime('%Y%m%d_%H%M')}_{r['niche']}"}); yts.save(h)
        if notify.ready(): print("  sent to Telegram" if notify.video(f, f"{r['title']}\nscore {r['score']}") else "  not sent")
        vault_scheduler.add(f, False, r["niche"], r["title"], r["description"], r["tags"]); h = yts.history()
    vault_scheduler.run(upload=os.environ.get("UPLOAD") == "true")

def research(niche):
    """Find posts, never render them: they are other people's videos, so each one needs its owner's yes first."""
    import contextlib, io, scout_viral
    with contextlib.redirect_stdout(io.StringIO() if CI else sys.stdout): scout_viral.scout(niche=niche, show=10)
    rows = [r for r in json.loads((ROOT / "temp/viral_pool.json").read_text(encoding="utf-8")) if r.get("niche") == niche or r.get("priority") == "urgent"][:10]
    print(f"{len(rows)} posts found")
    if rows and notify.ready(): notify.message(f"{niche}: ask the owner before using any of these\n" + "\n".join(f"{r['creator']}: {r['url']}" for r in rows))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("do", choices=["render", "pick", "all", "research"]); ap.add_argument("--niche", default="streamers"); ap.add_argument("--slot", type=int, default=0); ap.add_argument("--keep", type=int, default=2); a = ap.parse_args()
    if a.do == "render": render(a.niche, a.slot)
    elif a.do == "pick": pick(a.keep)
    elif a.do == "research": research(a.niche)
    else:
        for k in range(COUNT): subprocess.run([sys.executable, __file__, "render", "--niche", a.niche, "--slot", str(k)], cwd=ROOT)
        pick(a.keep)
