"""Posts that are taking off right now (Reddit's rising list, or without the app login Pullpush's newest posts). The urgent ones go to the front of temp/viral_pool.json.
   python trend_radar.py            settings: "trend_radar" in config/sources.json
Urgent = 500+ upvotes inside its first 60 minutes, or comments arriving very fast. It reads post details only; the videos belong to the people who made them.
Pullpush runs months behind, so without the app login nothing is new enough to count until it catches up."""
import json, os, re, sys, time, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, reddit_scout as reddit
POOL = ROOT / "temp/viral_pool.json"
DEFAULT = {"subreddits": ["LivestreamFail", "soccer", "Unexpected"], "min_upvotes": 500, "within_minutes": 60, "comments_per_minute": 3, "keep_hours": 6}

def settings(): return {**DEFAULT, **reddit.config().get("trend_radar", {})}

def urgent(d, s, now=None):
    """A row for the pool, or None."""
    age = max(((now or time.time()) - float(d["created_utc"])) / 60, 1); ups, com = d.get("score", 0), d.get("num_comments", 0)
    if age > s["within_minutes"] or d.get("over_18") or d.get("stickied"): return None
    fast_talk = age >= 5 and com / age >= s["comments_per_minute"]
    if ups < s["min_upvotes"] and not fast_talk: return None
    v = ((d.get("secure_media") or d.get("media") or {}) or {}).get("reddit_video") or {}
    return {"platform": "Reddit", "id": d["id"], "priority": "urgent", "title": d["title"][:140], "url": "https://www.reddit.com" + d["permalink"], "creator": "u/" + d.get("author", "?"), "subreddit": d["subreddit"], "views": ups, "likes": ups,
            "comments": com, "duration": v.get("duration", 0), "posted": float(d["created_utc"]), "views_per_hour": round(ups / age * 60, 1), "score": round(ups / age * 60, 1), "description": "", "exact": True, "why": f"{ups} upvotes, {com} comments in {age:.0f} min"}

def keep_urgent(rows, found=()):
    """New rows for the pool: urgent ones (new, and recent ones already in the file) first."""
    s = settings(); old = json.loads(POOL.read_text(encoding="utf-8")) if POOL.exists() else []
    first = {r["id"]: r for r in [*old, *found] if r.get("priority") == "urgent" and time.time() - r.get("posted", 0) < 3600 * s["keep_hours"]}
    return [*sorted(first.values(), key=lambda r: -r["score"]), *[r for r in rows if r["id"] not in first]]

def radar():
    s = settings(); found = []
    head = reddit.login()
    print("Reddit source: " + ("official app login" if head else "Pullpush (public archive)"))
    for i, sub in enumerate(s["subreddits"]):
        if i: time.sleep(1.5)
        try: P = [q["data"] for q in reddit.fetch(f"https://oauth.reddit.com/r/{sub}/rising?limit=50", head).get("data", {}).get("children", [])] if head else reddit.pullpush(subreddit=sub, size=50, sort="desc", sort_type="created_utc")
        except (OSError, ValueError, KeyError) as x:
            print(f"r/{sub}: no answer ({reddit.why(x)})")
            if getattr(x, "code", 0) == 403: break
            continue
        hit = [r for r in (urgent(d, s) for d in P) if r]; found += hit; behind = (time.time() - max((float(d["created_utc"]) for d in P), default=time.time())) / 86400
        print(f"r/{sub}: {len(hit)} urgent" + (f" (the newest post there is {behind:.0f} days old)" if behind > 1 else ""))
    rows = json.loads(POOL.read_text(encoding="utf-8")) if POOL.exists() else []
    POOL.parent.mkdir(exist_ok=True); POOL.write_text(json.dumps(keep_urgent(rows, found), ensure_ascii=False, indent=1), encoding="utf-8")
    for r in [] if os.environ.get("GITHUB_ACTIONS") else found: print(f"  URGENT  {r['why']}  r/{r['subreddit']}  {r['title'][:80]}  {r['url']}")
    print(f"{len(found)} urgent posts.")
    if found: notify.message("Taking off now (their videos: ask before using):\n" + "\n".join(f"{r['why']} - {r['url']}" for r in found[:8]))
    who = next((q["name"] for r in found for q in reddit.config().get("original_streams", []) if re.search(q["words"], r["title"], re.I)), "")      # only a streamer we clip from their own stream starts a render
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f: f.write(f"found={'true' if who else 'false'}\nwho={who}\n")
    return found

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); radar()
