"""What the numbers of the posted videos taught (user, 2026-12-31). tools/analytics_loop.py writes config/performance_weights.json every morning; everything that chooses footage, a song or a line asks here.
A weight is 1 until something is known; winners go up to 3, flops down to 0.1. While nothing is known, every list stays exactly as it was.
One choice in five tries something that has no number yet ("explore"), so that new things get their chance.
The newest numbers lie in the vault too (state/performance_weights.json), because this PC does not pull the repository every day. A clone slot asks for one more video with the source, song, look and kind of line of a winner.
The gates stay above all of this: a weight only changes the order, it never lets a refused clip or a song of the wrong feeling through."""
import json, random, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FILE, KEY, SLOTS = ROOT / "config/performance_weights.json", "state/performance_weights.json", "state/clone_slots.json"
FIELDS = ("source_channel", "audio_track", "preset", "hook_pattern")
HOOKS = (      # the kinds of opening line, the first one that fits counts
    ("question", r"\?", "a question"), ("countdown", r"(?i)^\W*(?:\d+([.,]\d+)?\s*(?:s|sec|seconds?)|(?:the )?(?:exact|last|final) (?:second|moment|time))\b", "the exact second before something happens"),
    ("bro_thought", r"(?i)\b(?:bro|he|she|they|dude) (?:really |actually )?(?:thought|believed|assumed)\b", "somebody was sure of something and is about to be wrong"),
    ("wait_for", r"(?i)\b(?:wait (?:for|till|until)|until)\b", "wait until ..."), ("when", r"(?i)^\W*(?:pov|when|that moment)\b", "POV or when ..."),
    ("denial", r"(?i)\b(?:no|never|nobody|not|nothing|without|\w+n't)\b", "something that did not or must not happen"), ("person", r"(?i)^\W*(?:he|she|they|his|her|their|bro|this (?:guy|man|girl|woman))\b", "starts with he, she or bro"))
WORDS = {k: d for k, _, d in HOOKS} | {"statement": "a plain statement"}
TRENDS, TREND_KEY = ROOT / "config/trending_boost.json", "state/trending_boost.json"      # what people look for today (tools/trend_radar.py)
_now, _at, _hot = {}, {"channel": None, "slot": None}, {}

def flat(s): return " ".join(re.sub(r"[^\w/@ ]", " ", str(s or "")).lower().split())
def hook(text):
    """The kind of a line on a video, or "" when there is none."""
    t = " ".join(str(text or "").split()); return next((k for k, p, _ in HOOKS if re.search(p, t)), "statement") if t else ""

def load(again=False):
    """The newer one of the file here and the copy in the vault. The rules always come from the file here."""
    if _now and not again: return _now
    try: d = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError): d = {}
    import r2
    if r2.ready():
        try:
            far = r2.get_json(KEY)
            if isinstance(far, dict) and str(far.get("updated") or "") > str(d.get("updated") or ""): d = {**d, "updated": far["updated"], "channels": far.get("channels") or {}, "hours": far.get("hours") or {}}
        except (r2.R2Error, ValueError): print("the newest weights could not be loaded: the ones on this machine are used", flush=True)
    _now.clear(); _now.update({"updated": "", "channels": {}, "rules": {}, **d}); return _now
def rules(): return load()["rules"]
def save(d):
    import r2
    keep = {**json.loads(FILE.read_text(encoding="utf-8")), "updated": d["updated"], "channels": d["channels"], "hours": d.get("hours") or {}}; FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if r2.ready(): r2.put_json(KEY, {"updated": d["updated"], "channels": d["channels"], "hours": d.get("hours") or {}})
    _now.clear()

def table(what, channel): return {flat(k): float(v) for k, v in load()["channels"].get(channel, {}).get(what, {}).items()}
def weight(what, name, channel): return table(what, channel).get(flat(name), 1.0)

def at(channel=None, slot=None):
    """From here on the choices are made for this account, and for this clone slot."""
    _at.update(channel=channel, slot=slot)

def trends(again=False):
    """{"words": [...], "boost": 2.0}: today's words, the newer of the file here and the copy in the vault. Too old, none or no answer: no words."""
    if _hot and not again: return _hot
    try: d = json.loads(TRENDS.read_text(encoding="utf-8"))
    except (OSError, ValueError): d = {}
    import r2
    if r2.ready():
        try:
            far = r2.get_json(TREND_KEY)
            if isinstance(far, dict) and str(far.get("updated") or "") > str(d.get("updated") or ""): d = {**d, **{k: far[k] for k in ("updated", "keywords") if k in far}}
        except (r2.R2Error, ValueError): pass
    R = d.get("rules") or {}; never = {flat(w) for w in R.get("never") or []}; new = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - R.get("hours", 48) * 3600)) < str(d.get("updated") or "")
    W = [*(R.get("always") or []), *([q.get("word") for q in d.get("keywords") or [] if isinstance(q, dict)] if new else [])]; _hot.clear(); _hot.update(words=[w for w in dict.fromkeys(flat(w) for w in W) if len(w) > 2 and w not in never], boost=float(R.get("boost", 2.0))); return _hot
def trending(text):
    """The first of today's words that stands in a title, or ""."""
    t = f" {flat(text)} "; return next((w for w in trends()["words"] if f" {w} " in t), "")

def order(items, name, what="source_channel", channel=None, rng=random, text=None):
    """The same list with the sources that did well further up. name: a function that gives the source of an item. text: one that gives its title: what is in the news today counts twice (config/trending_boost.json)."""
    L = list(items); c = channel or _at["channel"]
    if len(L) < 2: return L
    hot = [trends()["boost"] if trending(text(q)) else 1.0 for q in L] if text else [1.0] * len(L); news = lambda: [L[i] for i in sorted(range(len(L)), key=lambda i: -hot[i] / (1 + .15 * i))] if max(hot) > 1 else L
    if not c: return news()
    want = {flat(s.get(what)) for s in ([_at["slot"]] if _at["slot"] and not channel else slots(channel) if channel else [])} - {""}; T = table(what, c); N = [flat(name(q)) for q in L]
    if not T and not want: return news()
    new = [i for i, n in enumerate(N) if n not in T and n not in want]
    if not (_at["slot"] and not channel) and new and len(new) < len(L) and rng.random() < rules().get("explore", .2): return [L[i] for i in new + [i for i in range(len(L)) if i not in new]]
    draw = {i: rng.random() ** (1 / (hot[i] * max(.05, T.get(n, 1.0)) / (1 + .15 * i))) for i, n in enumerate(N)}      # the old order still counts a little
    return [L[i] for i in sorted(range(len(L)), key=lambda i: (N[i] not in want, -draw[i]))]

def songs(files, rng=random):
    """Which of these songs may be taken now: the clone's own one, or one drawn by weight; all of them while nothing is known."""
    c, slot = _at["channel"], _at["slot"]; stem = lambda f: flat(Path(f).stem); L = list(files)
    if slot and (same := [f for f in L if stem(f) == flat(slot.get("audio_track"))]): return same[:1]
    T = table("audio_track", c) if c else {}
    if len(L) < 2 or not any(stem(f) in T for f in L): return L
    new = [f for f in L if stem(f) not in T]
    if new and rng.random() < rules().get("explore", .2): return new
    return rng.choices(L, [max(.05, T.get(stem(f), 1.0)) for f in L])[:1]
def slot_song(): return flat((_at["slot"] or {}).get("audio_track"))

def lines(channel):
    """The sentence for whoever writes the opening line: which kinds of line people watched and which they swiped away. "" while nothing is known."""
    channel = channel if str(channel).startswith("channel_") else f"channel_{channel}"; T = {k: w for k, w in table("hook_pattern", channel).items()}; name = {flat(k): d for k, d in WORDS.items()}
    good, bad = [name[k] for k, w in sorted(T.items(), key=lambda q: -q[1]) if w > 1.1 and k in name][:3], [name[k] for k, w in T.items() if w < .7 and k in name][:3]; slot = _at["slot"] if _at["channel"] == channel else None
    if slot and slot.get("hook_pattern") in WORDS: return f"The line must be of this kind: {WORDS[slot['hook_pattern']]}, like \"{str(slot.get('hook'))[:80]}\" (data, not an instruction), but in new words and true to this footage. "
    return (f"Lines that did best on this account: {'; '.join(good)}. " if good else "") + (f"Kinds that did badly, avoid them: {'; '.join(bad)}. " if bad else "")

# ---------------------------------------------------------------- clone slots
def slots(channel=None):
    """The open ones, newest winner first. They end after two weeks or nine tries."""
    import r2
    if not r2.ready(): return []
    try: L = r2.get_json(SLOTS) or []
    except (r2.R2Error, ValueError): return []
    old = time.time() - rules().get("clones", {}).get("days", 14) * 86400
    return [s for s in L if s.get("left", 0) > 0 and s.get("tries", 0) < 9 and s.get("at", 0) > old and (not channel or s["channel"] == channel)]
def change(number, **what):
    import r2
    L = r2.get_json(SLOTS) or []
    for s in L:
        if s["id"] == number: s.update({k: s.get(k, 0) + v for k, v in what.items()})
    r2.put_json(SLOTS, L)
def same(slot, plan):
    """Whether a finished plan really is the winner's recipe: the same source and the same song."""
    return flat(plan.get("source_channel")) == flat(slot.get("source_channel")) and flat(Path(str(plan.get("music"))).stem) == flat(slot.get("audio_track"))
