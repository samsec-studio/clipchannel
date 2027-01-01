"""What your taps teach (user, 2026-12-31). Reject under a clip in Telegram writes down where its footage came from (uploader, search words, video) and why it was no good; Approve writes down that the source is good.
The harvesters (fetch_vault.py, telethon_harvester.py, the Reddit job) ask blocked() before they download anything and fresh() before they search:
a rejected video never comes back; an uploader is out after 2 points, a search after 3 (config/negative_patterns.json), and every Approve takes a point away again.
The list lies in the private vault (state/negative_patterns.json), because the repository is public.
   python tools/patterns.py            how many points every source and search has, and what is out
   python tools/patterns.py forgive "name or search words"      gives a source or a search a new start"""
import json, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FILE, HERE, KEY, MOST = ROOT / "config/negative_patterns.json", ROOT / "state/negative_patterns.json", "state/negative_patterns.json", 1500
GUESS = {"picture": "blurry", "clean": "marks", "story": "story", "payoff": "story", "framing": "edit"}      # the weakest mark of tools/golden.py, until you say it yourself
_now = {}

def rules(): return json.loads(FILE.read_text(encoding="utf-8"))
def flat(s): return " ".join(re.sub(r"[^\w/@ ]", " ", str(s or "")).lower().split())

def load(again=False):
    """{"rejected": [...], "liked": [...]}: from the vault once a run, else the copy on this machine."""
    if _now and not again: return _now
    import r2
    got = None
    if r2.ready():
        try:
            got = r2.get_json(KEY)
            if got: HERE.parent.mkdir(exist_ok=True); HERE.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        except (r2.R2Error, ValueError): print("the list of rejected sources could not be loaded: the copy on this machine is used", flush=True)
    if not got and HERE.exists():
        try: got = json.loads(HERE.read_text(encoding="utf-8"))
        except (OSError, ValueError): got = None
    _now.clear(); _now.update({"rejected": [], "liked": [], **(got or {})}); return _now

def save(d):
    import r2
    for k in ("rejected", "liked"): d[k] = d[k][-MOST:]
    HERE.parent.mkdir(exist_ok=True); HERE.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    if r2.ready(): r2.put_json(KEY, dict(d))

def remember(vid, about):
    """What is known about a clip that goes to Telegram, so that a tap days later finds it."""
    import r2
    if r2.ready() and re.fullmatch(r"[0-9a-f]{16}", str(vid)): r2.put_json(f"review/{vid}.json", {**{k: about.get(k) for k in ("channel", "source", "query", "video", "title", "golden", "line", "look", "length")}, "at": time.strftime("%Y-%m-%d")})

def known(vid):
    import r2
    return r2.get_json(f"review/{vid}.json") or {} if r2.ready() else {}

def tell(vid, liked=False, reason=None):
    """One tap. The same clip counts once: a second tap changes the first one. Returns the entry."""
    d = load(again=True); old = next((q for q in d["rejected"] if q["id"] == vid), None); q = {**{k: v for k, v in (old or known(vid)).items() if k not in ("at", "golden")}, "id": vid, "at": time.strftime("%Y-%m-%d")}
    for k in ("rejected", "liked"): d[k] = [x for x in d[k] if x["id"] != vid]
    if not liked:
        marks = known(vid).get("golden") or {}; weakest = min((k for k in GUESS if isinstance(marks.get(k), (int, float))), key=lambda k: marks[k], default=None)
        q["reason"] = reason if reason in rules()["reasons"] else (old or {}).get("reason") or GUESS.get(weakest, "unsaid")
    d["liked" if liked else "rejected"].append(q); save(d); return q

def points(what):
    """{name: points} of all sources or searches. what: "source" or "query"."""
    d, r = load(), rules(); out = {flat(p[what]): 99.0 for p in r["patterns"] if p.get(what)}
    for q in d["rejected"]:
        if q.get(what): k = flat(q[what]); out[k] = out.get(k, 0) + r["reasons"].get(q.get("reason"), r["reasons"]["unsaid"])[what]
    for q in d["liked"]:
        if q.get(what): k = flat(q[what]); out[k] = out.get(k, 0) - 1
    return out

def out(name, what): return bool(flat(name)) and points(what).get(flat(name), 0) >= rules()["limits"][what]

def blocked(source="", video=""):
    """Why footage from this uploader, or this very video, is not taken any more, or ""."""
    if video and any(q.get("video") == video for q in load()["rejected"]): return "you rejected a clip from this video"
    return "you rejected this source's clips" if out(source, "source") else ""

def fresh(queries):
    """The searches that are still worth asking. Never an empty list: when all of them are out, the ones with the fewest points stay."""
    L = list(queries or []); good = [q for q in L if not out(q, "query")]
    if good or not L: return good
    P = points("query"); return sorted(L, key=lambda q: P.get(flat(q), 0))[:2]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["forgive"] and len(sys.argv) == 3:
        d = load(); n = len(d["rejected"]); d["rejected"] = [q for q in d["rejected"] if flat(sys.argv[2]) not in (flat(q.get("source")), flat(q.get("query")))]; save(d); print(f"{n - len(d['rejected'])} entries taken out"); sys.exit(0)
    print(f"{len(load()['rejected'])} rejected, {len(load()['liked'])} approved")
    for what in ("source", "query"):
        for k, v in sorted(points(what).items(), key=lambda q: -q[1]): print(f"  {what:<7}{v:>5.1f}  {'OUT ' if out(k, what) else '    '}{k}")
