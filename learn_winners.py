"""Weekly look at your published YouTube Shorts: which niches and title hooks get watched. Writes "weights" into config/sources.json.
   python learn_winners.py [--dry-run]
Uses the login youtube_scheduler.py already has and only reads. Videos count once they have been public for 2 days.
A niche needs 3 videos before its weight moves, and weights stay between 0.5 and 2, so one lucky video cannot take over."""
import argparse, json, statistics, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import outlier_multiplier, youtube_scheduler as yts
CONFIG, MIN_VIDEOS, AGE = ROOT / "config/sources.json", 3, timedelta(days=2)

def fetch(history):
    """Every public video, with its age: [{youtube_id, niche, who, title, views, likes, age_hours}]."""
    now = datetime.now(timezone.utc); known = {v["youtube_id"]: v for v in history if v.get("youtube_id")}; ids = list(known); out = []
    for i in range(0, len(ids), 50):
        _, _, r = yts.call(f"{yts.API}/youtube/v3/videos?part=statistics,status,snippet&id=" + ",".join(ids[i:i + 50]), headers=yts.auth())
        for x in r.get("items", []):
            v = known[x["id"]]; since = datetime.fromisoformat((v.get("publish_at") or x["snippet"]["publishedAt"]).replace("Z", "+00:00"))
            if x["status"]["privacyStatus"] == "public" and now >= since:
                out.append({"youtube_id": x["id"], "niche": v.get("niche", "mixed"), "who": v.get("who"), "title": v.get("title", ""), "views": int(x["statistics"].get("viewCount", 0)), "likes": int(x["statistics"].get("likeCount", 0)), "age_hours": (now - since).total_seconds() / 3600})
    return out

def weigh(videos, old):
    """New weights: each group's middle view count against the middle of everything, moved half way from the old weight."""
    overall = statistics.median([v["views"] for v in videos]) if videos else 0; new = {"niches": dict(old.get("niches", {})), "hooks": dict(old.get("hooks", {}))}
    if not overall: return new
    for group, key, need in (("niches", "niche", MIN_VIDEOS), ("hooks", "title", 2)):
        for name in {v[key] for v in videos}:
            V = [v["views"] for v in videos if v[key] == name]
            if len(V) >= need: new[group][name] = round(.5 * new[group].get(name, 1.0) + .5 * min(2.0, max(.5, statistics.median(V) / overall)), 2)
    return new

def report(videos, new):
    for n in sorted({v["niche"] for v in videos}):
        V = [v for v in videos if v["niche"] == n]; views = sum(v["views"] for v in V)
        print(f"  {n:<18} {len(V):>3} videos   middle {statistics.median([v['views'] for v in V]):>8.0f} views   likes {100 * sum(v['likes'] for v in V) / max(1, views):.1f}%   weight {new['niches'].get(n, 1.0)}" + ("" if len(V) >= MIN_VIDEOS else "   (too few to change)"))
    print("  best titles:"); [print(f"    {v['views']:>8} views  {v['title']}") for v in sorted(videos, key=lambda v: -v["views"])[:5]]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--outliers-only", action="store_true"); a = ap.parse_args()
    try: every = fetch(yts.history()["videos"])
    except RuntimeError as x: sys.exit(str(x))
    hits = outlier_multiplier.outliers(every); h = yts.history(); new_ones = 0 if a.dry_run else outlier_multiplier.queue(h, hits)
    if new_ones: yts.save(h)
    print(f"{len(hits)} breakout video(s), {new_ones} new follow-up(s) queued.")
    if a.outliers_only: sys.exit(0)
    videos = [v for v in every if v["age_hours"] >= AGE.total_seconds() / 3600]
    if not videos: sys.exit("No video has been public for 2 days yet, so there is nothing to learn from. No weight was changed.")
    D = json.loads(CONFIG.read_text(encoding="utf-8")); new = weigh(videos, D.get("weights", {}))
    if not __import__("os").environ.get("GITHUB_ACTIONS"): report(videos, new)          # public build logs do not name videos
    if a.dry_run: print("Dry run: nothing was changed.")
    else: D["weights"] = {**new, "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "from_videos": len(videos)}; CONFIG.write_text(json.dumps(D, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"); print("Weights saved in config/sources.json.")
