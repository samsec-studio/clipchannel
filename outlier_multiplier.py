"""When a published Short breaks out (more than 5x the channel's usual views while still young), queue a follow-up on the same creator and topic.
learn_winners.py finds them; auto_ranker.py takes the next one from the queue. The queue lives in state/history.json."""
import re, statistics, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FACTOR, YOUNG_HOURS, MIN_VIDEOS, STALE_DAYS = 5, 36, 5, 3

def outliers(videos):
    """videos: [{youtube_id, views, age_hours, title, niche, who}]. Needs a few videos before "usual" means anything."""
    if len(videos) < MIN_VIDEOS: return []
    usual = statistics.median(v["views"] for v in videos)
    return [v for v in videos if v["age_hours"] <= YOUNG_HOURS and v["views"] > FACTOR * max(usual, 1)]

def queue(history, hits):
    """Adds each breakout once. Returns how many are new."""
    Q = history.setdefault("followups", []); have = {q["video_id"] for q in Q}; n = 0
    for v in hits:
        if v["youtube_id"] in have: continue
        words = [w for w in re.findall(r"[a-z']{4,}", v.get("title", "").lower()) if w not in ("that", "this", "with", "what", "until", "wait", "ending", "look")]
        Q.append({"video_id": v["youtube_id"], "niche": v.get("niche", "streamers"), "who": v.get("who"), "words": words[:6], "queued": time.time(), "done": False}); n += 1
    return n

def pending(history):
    """The newest follow-up still worth making, or None."""
    Q = [q for q in history.get("followups", []) if not q["done"] and time.time() - q["queued"] < 86400 * STALE_DAYS]
    return max(Q, key=lambda q: q["queued"]) if Q else None
