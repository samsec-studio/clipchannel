"""Lines for a few days of the year, such as New Year (user, 2026-12-31): one in the post description, another one under the first comment, never on the picture. Words and days: config/waves.json.
hook_lab.add puts them in while the wave runs. A clip can wait in a queue for days, so whatever posts asks settle() with the moment of posting: a line whose days are over is taken out there (youtube_scheduler, instagram_publisher; the Worker does the same in src/index.js)."""
import hashlib, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
CONFIG = Path(__file__).resolve().parents[1] / "config/waves.json"; WAT = timezone(timedelta(hours=1))

def waves(): return json.loads(CONFIG.read_text(encoding="utf-8"))["waves"]
def runs(w, now=None): return w["from"] <= f"{(now or datetime.now(timezone.utc)).astimezone(WAT):%Y-%m-%d}" <= w["to"]

def lines(channel, key, now=None):
    """(line for the description, line for the first comment) of today, or ("", ""). The same clip always gets the same two."""
    w = next((w for w in waves() if runs(w, now)), None); k = int(hashlib.md5(f"wave{key}".encode()).hexdigest(), 16)
    pick = lambda part: L[k % len(L)] if w and (L := w[part].get(channel)) else ""; return pick("description"), pick("comment")

def settle(text, now=None):
    """The text as it may be posted at that moment: without the lines of a wave that does not run then. Other text is given back untouched."""
    old = {t for w in waves() if not runs(w, now) for part in ("description", "comment") for L in w[part].values() for t in L}; parts = str(text or "").split("\n\n")
    return "\n\n".join(p for p in parts if p.strip() not in old) if any(p.strip() in old for p in parts) else text
