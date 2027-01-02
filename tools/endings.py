"""One edit from files the owner picked (user, 2027-01-02): the first link is the film the edit is about, up to two more bring hard cuts for its ending. Lumacue and NEARR only (kdrama_velocity).
Build-up, drop and the first BODY shots after it come from the first film, with its one lead, as in every edit. Then the beat goes on with EACH shots of the other films, by turns, the strongest one last.
tools/drops.py asks here on GitHub. The shots come out of the arcs that shot_slicer.py stored, so every one was looked at for logos and text; the finished video passes every check, and only the check for the one lead stops where the ending begins ("ends" in the notes of kdrama.py)."""
import hashlib, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import r2
BODY, EACH = 5, {1: 4, 2: 3}                                              # shots of the first film after the drop; shots of each other film when there are one or two

def arcs(channel, vid):
    """The stored arcs of one file, the strongest first."""
    L = [k for k, _, _ in r2.listing(f"raw/{channel}/shots/{vid}_a") if re.fullmatch(rf"raw/{channel}/shots/{re.escape(vid)}_a\d\d?/index\.json", k)]
    return [q for k in sorted(L) if isinstance(q := r2.get_json(k), dict)]

def turns(films):
    """Shots of several films by turns, each film from good to best, the best of all at the very end. films: [[shot with "worth"]]."""
    F = sorted((sorted(f, key=lambda q: q["worth"]) for f in films if f), key=lambda f: f[-1]["worth"]); most = max(map(len, F), default=0)
    return [f[i - most + len(f)] for i in range(most) for f in F if i - most + len(f) >= 0]      # a film with fewer shots comes in later

def shots(channel, vids):
    """(the shots of the ending in their order, a few spare ones)."""
    import kdrama, scene_indexer, shot_slicer
    films, more = [], []; n = EACH[len(vids)]
    for vid in vids:
        P = []
        for arc in arcs(channel, vid)[:2]:
            pool = kdrama.shot_pool(shot_slicer.bring(arc))
            if pool: scene_indexer.rate(pool, kdrama.sheet(pool, ROOT / f"work/ending_{arc['id']}.jpg"), channel)
            P += [{"source": q["source"], "t": q["t"], "hold": round(q["hold"], 3), "end": True, "worth": kdrama.good(q)} for q in pool if q["power"] and q.get("clean", True)]
            if len(P) > n: break
        P.sort(key=lambda q: -q["worth"]); films.append(P[:n]); more += P[n:n + 1]
    slim = lambda L: [{k: v for k, v in q.items() if k != "worth"} for q in L]; return slim(turns(films)), slim(more)

def join(plan, tail, more, names, mark):
    """The plan of the first film with the ending behind it."""
    import kdrama
    L = [*plan["shots"][:BODY], *tail]; p = {**plan, "shots": kdrama.timed(L, plan.get("music", "auto")), "most": len(L), "ends": len(tail), "spares": [*plan.get("spares", []), *more]}
    p["credit"] = ", ".join(dict.fromkeys(x for x in (plan.get("credit"), *names) if x)); o = Path(plan["out"]); p["out"] = o.with_name(f"{o.stem}_{mark}{o.suffix}").as_posix(); return p

def make(channel, vids):
    """(key of the package, "") or (None, why not). vids: the first film, then those of the ending."""
    import fetch_vault as F, kdrama, sound_harvester
    sound_harvester.pull(); name = channel.removeprefix("channel_"); cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; used = F.memory(f"library_used_{name}"); first, *others = vids
    for d in ("plans", "work", "temp"): (ROOT / d).mkdir(exist_ok=True)
    L = sorted(arcs(channel, first), key=lambda a: a["id"] in used); L = L if others else [a for a in L if a["id"] not in used]; why = "its scenes were used in an earlier edit"
    tail, more = shots(channel, others) if others and L else ([], [])
    if others and L and len(tail) < 2: return None, "no sharp shot for the ending in the other files"
    for arc in L[:3]:
        try:
            q, why = kdrama.from_pack(arc, cfg, name)
            if q and others:
                names = [a[0].get("credit") for v in others if (a := arcs(channel, v))]; mark = hashlib.sha1("".join(others).encode()).hexdigest()[:8]
                q.write_text(json.dumps(join(json.loads(q.read_text(encoding="utf-8")), tail, more, names, mark), ensure_ascii=False, indent=1), encoding="utf-8")
            key = F.send(q) if q else None
        except F.SLOW as x: key, why = None, str(x)[:140] or type(x).__name__
        if (key or F.for_good(str(why))) and arc["id"] not in used: F.remember(f"library_used_{name}", arc["id"])
        if key: return key, ""
        if q and not why: return None, "the vault is full"
    return None, str(why)
