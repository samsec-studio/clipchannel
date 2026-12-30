"""A queue for finished videos, with posting times.
   python vault_scheduler.py add output/x.mp4 [--urgent] [--niche streamers]
   python vault_scheduler.py plan              shows when each would go; nothing is sent
   python vault_scheduler.py run --upload      schedules them on YouTube
Urgent ones take the next peak hour (14:00, 18:00, 21:00 WAT). The others follow, 15-25 minutes before or after the hour.
Only YouTube is uploaded; for TikTok and Instagram the times are a plan to post by hand. A varied time does not hide that a program
uploaded: the platform sees that either way."""
import argparse, json, random, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, youtube_scheduler as yts
WAT = timezone(timedelta(hours=1))

def peaks():
    c = ROOT / "config/auto.json"; return json.loads(c.read_text(encoding="utf-8")).get("peak_times_wat", ["14:00", "18:00", "21:00"])

def jitter(seed):
    r = random.Random(seed); return r.choice((-1, 1)) * r.randint(15, 25)

def slots(now):
    day = now.astimezone(WAT).replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        for p in sorted(peaks()): h, m = map(int, p.split(":")); yield day.replace(hour=h, minute=m)
        day += timedelta(days=1)

def schedule(items, taken=(), now=None):
    """[(item, peak, time to post)]: urgent first, then by age. A peak already holding a video is skipped."""
    now = now or datetime.now(WAT); used = set(taken); out = []
    for it in sorted(items, key=lambda q: (not q["urgent"], q["added"])):
        for s in slots(now):
            off = 0 if it["urgent"] else jitter(f"{it['file']}{s.isoformat()}"); at = s + timedelta(minutes=off)
            if s.isoformat() not in used and at >= now + timedelta(minutes=10): used.add(s.isoformat()); out.append((it, s, at)); break
    return out

def add(file, urgent=False, niche="mixed", title=None, description="", tags=()):
    f = Path(file); note = f.with_suffix(".txt")
    if not title and note.exists(): text = note.read_text(encoding="utf-8").split("\n\n", 1); title, description = text[0], (text[1] if len(text) > 1 else "")
    h = yts.history(); Q = h.setdefault("vault", []); Q[:] = [q for q in Q if q["file"] != str(f) or q.get("youtube_id")]
    if not any(q["file"] == str(f) for q in Q): Q.append({"file": str(f), "title": title or f.stem, "description": description, "tags": list(tags), "niche": niche, "urgent": bool(urgent), "added": time.time(), "youtube_id": None})
    yts.save(h)

def run(upload=False):
    h = yts.history(); Q = h.get("vault", []); waiting = [q for q in Q if not q.get("youtube_id") and Path(q["file"]).exists()]
    plan = schedule(waiting, [q["slot"] for q in Q if q.get("youtube_id") and q.get("slot")]); failed = 0
    for it, slot, at in plan:
        print(f"{at.strftime('%a %d %b %H:%M')} WAT  {'URGENT  ' if it['urgent'] else ''}{Path(it['file']).name}")
        if not upload: continue
        if not yts.TOKEN.exists(): print("No YouTube login, so nothing was uploaded."); upload = False; continue
        try: v = yts.upload(it["file"], it["title"], it["description"], it["tags"], at.astimezone(timezone.utc).isoformat(), it["niche"], True, {"file": Path(it["file"]).stem})
        except (RuntimeError, OSError, KeyError, ValueError, subprocess.CalledProcessError) as x:
            why = str(x) if isinstance(x, RuntimeError) else type(x).__name__; failed += 1; print(f"YouTube upload failed: {why}"); notify.message(f"YouTube upload failed ({it['niche']}): {why[:300]}\nThe clip is in this chat: post it by hand."); continue
        h = yts.history()                                                  # upload() has just written it
        for q in h.get("vault", []):
            if q["file"] == it["file"]: q.update(youtube_id=v["youtube_id"], slot=slot.isoformat(), at=at.isoformat())
        yts.save(h)
    if not plan: print("Nothing is waiting.")
    if failed: raise RuntimeError(f"{failed} upload(s) failed")
    return plan

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("do", choices=["add", "plan", "run"]); ap.add_argument("file", nargs="?"); ap.add_argument("--urgent", action="store_true"); ap.add_argument("--niche", default="mixed"); ap.add_argument("--upload", action="store_true"); a = ap.parse_args()
    if a.do == "add": add(a.file or sys.exit("Which video?"), a.urgent, a.niche); run()
    else: run(a.do == "run" and a.upload)
