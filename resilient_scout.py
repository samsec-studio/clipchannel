"""The scout with fall-backs: a source that fails is retried, then asked another way, and never stops the rest.
   python resilient_scout.py [--niche streamers]        writes temp/scout_health.json
YouTube: with the cookie file, then without (scout_viral.py). TikTok: two tries. Reddit: app login, then the Pullpush public
archive (months behind). Every request names this program honestly."""
import argparse, json, sys, time, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import reddit_scout as reddit, scout_viral
HEALTH, EXTRA = ROOT / "temp/scout_health.json", ROOT / "temp/pullpush_posts.json"

def backoff(fn, tries=2, wait=3, pause=time.sleep):
    """(value, None) or (None, why). "Refused" (403) is not asked again; "too many" and lost connections are, each time waiting longer."""
    for i in range(tries):
        try: return fn(), None
        except urllib.error.HTTPError as x:
            why = f"HTTP {x.code}"
            if x.code not in (429, 500, 502, 503): return None, why
        except (OSError, ValueError, KeyError) as x: why = type(x).__name__
        if i + 1 < tries: pause(wait * 2 ** i)
    return None, why

def archive(sub):
    return [{"platform": "Reddit", "subreddit": sub, "title": d["title"][:140], "url": "https://www.reddit.com" + d["permalink"], "creator": "u/" + d.get("author", "?")}
            for d in reddit.pullpush(subreddit=sub, size=25, sort="desc", sort_type="score") if d.get("is_video") and not d.get("over_18")]

def subreddit(sub, head, pause=time.sleep):
    """(rows, which way worked, what failed before it)."""
    ways = ([("app login", lambda: reddit.fetch(f"https://oauth.reddit.com/r/{sub}/top?t=week&limit=25", head)["data"]["children"])] if head else []) + [("pullpush", lambda: archive(sub))]
    failed = []
    for name, fn in ways:
        got, why = backoff(fn, pause=pause)
        if got: return got, name, failed
        failed.append(f"{name}: {why or 'empty'}")
    return [], None, failed

def run(niche="mixed", show=10):
    health = {"when": time.strftime("%Y-%m-%d %H:%M"), "sources": {}}; posts = []
    try:
        scout_viral.scout(niche=niche, show=show)
        health["sources"].update(scout_viral.HEALTH)
    except Exception as x: health["sources"]["scout"] = {"ok": False, "error": f"{type(x).__name__}: {str(x)[:160]}"}     # whatever it is, the run goes on
    try:
        c = reddit.config(); subs = c["niches"].get(niche, {}).get("subreddits") or c["reddit_subreddits"][:3]
        head, _ = backoff(reddit.login)
        for i, s in enumerate(subs):
            if i: time.sleep(2)
            rows, way, failed = subreddit(s, head); health["sources"][f"reddit r/{s}"] = {"ok": bool(way), "way": way, "items": len(rows), "failed_first": failed}
            if way == "pullpush": posts += rows
    except Exception as x: health["sources"]["reddit"] = {"ok": False, "error": f"{type(x).__name__}: {str(x)[:160]}"}
    health["ok"] = sum(v["ok"] for v in health["sources"].values()); health["failed"] = len(health["sources"]) - health["ok"]
    HEALTH.parent.mkdir(exist_ok=True); HEALTH.write_text(json.dumps(health, indent=1), encoding="utf-8"); EXTRA.write_text(json.dumps(posts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"scout health: {health['ok']} sources ok, {health['failed']} failed (temp/scout_health.json)", flush=True); return health

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(); ap.add_argument("--niche", default="mixed"); run(ap.parse_args().niche)
