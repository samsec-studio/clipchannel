"""A second life for the strongest videos (user, 2026-12-31): a clip that passes 50,000 views on any platform is made again 21 days later, with a new line and another song, and comes to Telegram for a tap like every clip.
Every clip that was drawn leaves its package in masters/<account>/<clip>.tar (footage, plan) and a note with its words. analytics_loop.py calls winners(), the daily batch release(), the drawing freshen() and result().
A remaster is really another edit: a new line of 4 to 7 words, a song nobody heard under it before, and all cuts set anew on the hits of that song. It passes every check again. When no new line or no fitting second song is found, there is no remaster.
Not built, on purpose: hidden noise, small shifts of pitch, speed or colour and other changes nobody sees, made only so that a platform does not recognise the file. That is a way past duplicate and copyright checks (CLAUDE.md, "Lines, loops and pushes").
Memory: one file for each clip, state/remaster/<clip>.json, so that two drawings never overwrite each other."""
import io, json, re, sys, tarfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import r2, weights
CONFIG = ROOT / "config/engagement.json"; LIST, MASTERS = "state/remaster/", "masters/"
ROOM, UNPOSTED, KEEP = 14e9, 14, 45                                         # bytes for all masters (the arcs may take 3 x 62 of the 200 GB); days a clip without a post keeps its master; days a posted one does
LINES = ("title", "hook_banner", "header", "caption")
def rules(): return json.loads(CONFIG.read_text(encoding="utf-8"))["remaster"]
def iso(t): return t.strftime("%Y-%m-%dT%H:%M:%SZ")
def key_of(channel, clip): return f"{MASTERS}{channel}/{clip}.tar"

def keep(tar, meta, line):
    """Called when a clip went to Telegram: its package stays for a possible remaster. Never spoils the clip."""
    try:
        if meta.get("remaster"): return False                              # one second life, not a third
        size = Path(tar).stat().st_size
        if r2.used() + size > r2.ROOM: return False
        r2.put(key_of(meta["channel"], meta["id"]), tar); r2.put_json(key_of(meta["channel"], meta["id"]).replace(".tar", ".json"), {"line": line, **{k: meta[k] for k in ("title", "instagram", "tiktok", "comment", "youtube_title", "debate") if meta.get(k)}}); return True
    except (r2.R2Error, OSError, KeyError) as x: print(f"the package was not kept for a remaster ({type(x).__name__})"); return False

def entries(): return [q for k, _, _ in r2.listing(LIST) if (q := r2.get_json(k))]
def save(q): r2.put_json(f"{LIST}{q['clip']}.json", q)

def winners(M, now=None):
    """Puts every clip of ours that passed the mark on any platform on the list, once. M: the memory of tools/dashboard.py."""
    now = now or datetime.now(timezone.utc); R = rules(); known = {q["clip"] for q in entries()}; have = None; n = 0
    for key, q in (M.get("posts") or {}).items():
        made = (M.get("made") or {}).get(key) or {}; clip = q.get("clip") or made.get("clip")
        if ((q.get("n") or {}).get("views") or 0) <= R["views"] or not clip or clip in known or q.get("remaster_of") or made.get("remaster_of"): continue
        have = {k for k, _, _ in r2.listing(MASTERS)} if have is None else have; channel = f"channel_{q['account'].split(':')[0]}"; there = key_of(channel, clip) in have
        save({"clip": clip, "channel": channel, "platform": q["account"].split(":")[1], "crossed": iso(now), "due": iso(now + timedelta(days=R["days"])), "state": "waiting" if there else "no footage", "tries": 0}); known.add(clip); n += 1
    if n: print(f"remaster: {n} new on the list")
    return n

def again(tar, out, clip):
    """The kept package as a new one: another number, and the note that it is a remaster. Only the two text files change."""
    import hashlib
    with tarfile.open(tar) as a, tarfile.open(out, "w") as b:
        meta = json.loads(a.extractfile("meta.json").read()); vid = hashlib.sha256(f"remaster|{clip}".encode()).hexdigest()[:16]
        for m in a.getmembers():
            if m.name == "meta.json": s = json.dumps({**meta, "id": vid, "remaster": clip}, ensure_ascii=False).encode(); q = tarfile.TarInfo(m.name); q.size = len(s); b.addfile(q, io.BytesIO(s))
            elif m.isfile(): b.addfile(m, a.extractfile(m))
    return vid

def release(now=None):
    """The packages of the remasters that are due, at most one an account a day: [{"key", "channel"}]."""
    import tempfile
    now = now or datetime.now(timezone.utc); rows = []
    for q in sorted(entries(), key=lambda q: q["due"]):
        if q["state"] != "waiting" or q["due"] > iso(now) or any(r["channel"] == q["channel"] for r in rows): continue
        with tempfile.TemporaryDirectory() as d:
            try: old = r2.get(key_of(q["channel"], q["clip"]), Path(d) / "old.tar"); vid = again(old, Path(d) / "new.tar", q["clip"]); key = f"raw/{q['channel']}/{vid}.tar"; r2.put(key, Path(d) / "new.tar")
            except (r2.R2Error, OSError, KeyError, ValueError, tarfile.TarError) as x: print(f"remaster: a package could not be read ({type(x).__name__})"); save({**q, "tries": q["tries"] + 1, "state": "given up" if q["tries"] >= 2 else "waiting", "due": iso(now + timedelta(days=1))}); continue
        save({**q, "state": "drawing", "tries": q["tries"] + 1, "new": vid, "drawn": iso(now)}); rows.append({"key": key, "channel": q["channel"]})
    if rows: print(f"remaster: {len(rows)} today")
    return rows

def other_line(plan, note, channel):
    """A line nobody saw on this clip, about the same things, or None."""
    import hook_lab
    old = str(note.get("line") or next((plan[k] for k in LINES if plan.get(k)), "")); has = set(weights.flat(old).split()); seen = "; ".join(str(note[k]) for k in ("instagram", "tiktok", "debate", "comment", "youtube_title") if note.get(k))
    for _ in range(2):
        new = hook_lab.fresh(f"{seen[:260]}. NOT this line again, another angle: {old[:60]}", channel, title=plan.get("source_title") or "")
        W = set(weights.flat(new).split())
        if new and len(W & has) <= len(W) / 2: return new
    return None

def other_song(plan, kind):
    """The plan cut to a song it never had, or None."""
    import story_arc, vibe_matcher
    old = weights.flat(Path(str(plan.get("music"))).stem); other = lambda k, t: weights.flat(Path(k).stem) != old; style = plan.get("style")
    if style == "cinema_landscape_90": return wide_song(plan, other)
    where = plan.get("climax_time") and plan.get("segments") and max(0.0, plan["climax_time"] - plan["segments"][0].get("start", 0))
    key = vibe_matcher.match(story_arc.music(plan.get("story_arc_type")) or plan.get("world") or plan.get("scene") or plan.get("preset") or kind, plan.get("vibe"), where or None, only=other)
    if not key: return None
    plan = {**plan, "music": key}
    if style == "kdrama_velocity": import kdrama; plan["shots"] = kdrama.timed(plan["shots"], key)
    return plan

def wide_song(plan, other):
    """A sport edit on another song: the same story in the same order, every cut on the new song's hits. Only where each shot is long enough for its new place."""
    import landscape as L, vibe_matcher
    a, d = plan["beats"]; S = plan["shots"]; A = vibe_matcher.wanted(L.STYLE); ok = vibe_matcher.cleared()
    for key, t in sorted(vibe_matcher.songs().items(), key=lambda q: -vibe_matcher.strength(q[1])):
        if not (t.get("licence") and t.get("id") in ok and vibe_matcher.fits(t, A) and other(key, t) and (ROOT / key).is_file()): continue
        drop = t["drop_timestamp"]; end = min(t["duration"] - .3, drop + L.MOST_SECONDS - L.BUILD)
        for one, two, three in [(o, x, c) for c in (*L.PACE.values(), L.CALM) for o in (*L.PACE.values(), L.CALM) for x in (L.DEED, None)]:
            C, a2, d2 = L.story_cuts(ROOT / key, drop, end, one, two, three); n = min(len(C) - 1, len(S)); C = C[:n + 1]
            if (a2, d2) != (a, d) or n <= a + d or C[-1] - C[0] < L.LEAST_SECONDS or L.beside(ROOT / key, C) > L.BESIDE or any(y - x > q["hold"] + .01 for x, y, q in zip(C, C[1:], S)): continue
            return {**plan, "music": key, "drop": drop, "cuts": [round(x, 3) for x in C], "shots": S[:n]}
    return None

def freshen(plan_file, meta):
    """Changes the unpacked plan into the new edit. Returns "" or why there is none."""
    import sound_harvester, vault
    note = r2.get_json(key_of(meta["channel"], meta["remaster"]).replace(".tar", ".json")) or {}; plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); wide = plan.get("style") == "cinema_landscape_90"
    new = other_line(plan, note, meta["channel"])
    if not new: return "no new line for the remaster"
    sound_harvester.pull(songs=True); plan = other_song(plan, meta["kind"])
    if not plan: return "no second song fits the remaster"
    if not wide: at = [k for k in LINES if plan.get(k)] or ["title"]; plan.update({k: new for k in at})
    Path(plan_file).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8"); T = json.loads(vault.MANIFEST.read_text(encoding="utf-8"))["tracks"]
    meta.update(title=new, tracks={plan["music"]: T[plan["music"]]} if plan["music"] in T else {}); return ""

def result(meta, sent):
    """What became of it: in Telegram, or once more tomorrow, three times at most."""
    q = r2.get_json(f"{LIST}{meta['remaster']}.json")
    if q: save({**q, "state": "in Telegram" if sent else "given up" if q["tries"] >= 3 else "waiting", **({} if sent else {"due": iso(datetime.now(timezone.utc) + timedelta(hours=20))})})

def prune(now=None):
    """Masters nobody needs any more: of clips that were never posted, old ones, and the oldest when all together get too large. Those on the list stay."""
    now = now or datetime.now(timezone.utc); L = [q for q in r2.listing(MASTERS)]
    if not L: return 0
    wanted = {q["clip"] for q in entries() if q["state"] in ("waiting", "drawing")}; used = {Path(k).stem for p in ("posted/", "published/tiktok/") for k, _, _ in r2.listing(p)} | {k.rsplit("_", 1)[-1][:16] for p in ("queue/", "tiktok/", "youtube/") for k, _, _ in r2.listing(p)}; gone = set(); size = 0
    for k, n, at in sorted(L, key=lambda q: q[2], reverse=True):
        clip = Path(k).stem
        if clip in wanted: size += n; continue
        if at < now - timedelta(days=KEEP if clip in used else UNPOSTED) or size + n > ROOM: gone.add(clip)
        else: size += n
    for k, _, _ in L:
        if Path(k).stem in gone: r2.delete(k)
    return len(gone)
