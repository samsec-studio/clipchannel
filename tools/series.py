"""Numbered series that make people open the profile for the next one (user, 2026-12-31): "Ego Check #07". Names, words and rules: config/series_state.json.
of() says which series a clip belongs to, by its own line, title and vibe. number() gives the episode number at the moment a clip goes into a posting queue: once for each clip,
the same one on YouTube and Instagram, and the same one again when a failed post is tried again. In preview nothing is posted, so nothing is counted.
The counter lies in the private vault (state/series.json). When the vault does not answer, the clip goes out without a number: no post is lost because of it.
   python tools/series.py     shows the counters"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FILE, KEY = ROOT / "config/series_state.json", "state/series.json"

def rows(channel): return json.loads(FILE.read_text(encoding="utf-8")).get(channel) or []
def entry(channel, sid): return next((q for q in rows(channel) if q["id"] == sid), None)
def name(channel, sid): return (entry(channel, sid) or {}).get("name", "")

def of(channel, *texts, vibe=""):
    """The id of the series a clip belongs to, or "" for an account without any."""
    L = rows(channel); said = " ".join(str(t) for t in texts if t).replace("’", "'")
    return next((q["id"] for q in L if q.get("match") and re.search(q["match"], said, re.I)), None) or next((q["id"] for q in L if vibe and vibe in q.get("vibes", ())), None) or next((q["id"] for q in L if q.get("default")), "")

def state():
    import r2
    far = (r2.get_json(KEY) or {}) if r2.ready() else {}
    return {"episodes": dict(far.get("episodes") or {}), "given": dict(far.get("given") or {})}
def count(channel, sid, st): return max(int(entry(channel, sid).get("episodes") or 0), int(st["episodes"].get(sid) or 0))

def number(vid, channel, sid):
    """The number of this clip in its series; a new clip gets the next one."""
    import notify, r2
    notify.stop_in_preview(); st = state()
    if vid in st["given"]: return st["given"][vid]
    n = count(channel, sid, st) + 1; st["episodes"][sid] = n; st["given"][vid] = [sid, n]; st["given"] = dict(list(st["given"].items())[-3000:]); r2.put_json(KEY, st); return [sid, n]

def write(channel, sid, n): return f"{name(channel, sid)} #{n:02d}" if n and name(channel, sid) else ""
def tag(vid, channel, sid):
    """"Ego Check #07" for a clip that is being posted now, or "" (no series, preview, the vault does not answer)."""
    import notify, r2
    if notify.preview_only() or not r2.ready() or not vid or not entry(channel, sid): return ""
    try: return write(channel, *number(vid, channel, sid))
    except (r2.R2Error, OSError, KeyError, ValueError, TypeError) as x: print(f"no episode number this time ({type(x).__name__})", flush=True); return ""
def coming(channel, sid):
    """The number the next clip of a series will get, for the owner's card."""
    import r2
    if not entry(channel, sid): return ""
    try: return write(channel, sid, count(channel, sid, state()) + 1)
    except (r2.R2Error, OSError, ValueError): return name(channel, sid)

def title(text, tag, most=91):
    """A YouTube title with the series at its end. The title is cut at a word, never the tag."""
    t = " ".join(str(text or "").split())
    if not tag or tag in t: return t
    room = most - len(tag) - 3
    if len(t) > room: t = t[:room + 1].rsplit(" ", 1)[0].rstrip(" ,.;:-|")
    return f"{t} | {tag}"
def under(text, tag):
    """A caption or description with the series right under its first paragraph: the hook stays the first thing people read."""
    if not tag or tag in str(text or ""): return text
    first, *rest = str(text or "").split("\n\n"); return "\n\n".join(x for x in (first, tag, *rest) if x)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); st = state()
    for c in ("channel_doomroast", "channel_lumacue", "channel_nearr"): [print(f"  {c.removeprefix('channel_'):<10} {q['name']:<20} {count(c, q['id'], st)} posted, next {write(c, q['id'], count(c, q['id'], st) + 1)}") for q in rows(c)]
