"""Builds edit plans by itself, without asking anything: picks moments, finds setup, punchline and reaction, writes labels, title and tags.
Used by auto_ranker.py. By hand:  python auto_director.py "https://www.youtube.com/watch?v=..." [--niche football]   (prints the moments it would pick, downloads captions only)"""
import argparse, json, re, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools")); TEMP = ROOT / "temp"
import extract_signals, score_windows as sw, viral_radar as radar
FOOTBALL = r"ronaldo|messi|mbapp|yamal|neymar|haaland|football|soccer|penalty|goalkeeper|free ?kick|\bgoal\b|\bsiu+\b|\bsui+\b|world cup|champions league|takra|header|juggl"
TOPICS = [(r"bathroom|toilet|\bpee\b", "BATHROOM EMERGENCY"), (r"back ?flip", "BACKFLIP TIME"), (r"ronaldo|\bsiu+\b|\bsui+\b", "RONALDO MOMENT"), (r"messi", "MESSI TALK"), (r"penalty|free ?kick|goalkeeper|\bgoal\b", "FOOTBALL TEST"), (r"\$\d|dollars|money", "MONEY MOMENT"), (r"marry|girlfriend|\bdate\b|\bkiss", "RIZZ MOMENT"),
          (r"scar(ed|y)|ghost|haunted", "HE GOT SCARED"), (r"spicy|eat this|taste|noodle|food", "FOOD TEST"), (r"danc(e|ing)", "DANCE BREAK"), (r"police|security", "SECURITY MOMENT"), (r"\bbark", "BARKING AGAIN"), (r"haircut|barber", "HAIRCUT GONE WRONG"), (r"sing|song", "SINGING LIVE")]
BLOCK = [re.compile(l, re.I) for l in (ROOT / "config/blocked_words.txt").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
def blocked(t): return any(b.search(t) for b in BLOCK)
def react(w):
    k = sw.norm(w); return sw.REACT.get(k, 0) + (.5 if len(k) > 2 and w.strip(".,!?").isupper() else 0)
def text(ws): return " ".join(w["w"] for w in ws)

def moments(streams, niche="streamers", used=(), viral=(), n=6):
    """The best n moments over all streams, from captions, replay heatmap and viral words. Each is a 22-second stretch."""
    out = []
    for s in streams:
        segs = radar.captions(s["id"])
        if not segs: print(f"  no English captions yet: {s['title'][:50]}"); continue
        W = [w for q in segs for w in q["words"]]; starts = [q["start"] for q in segs]
        for c in sw.score(15, s["id"], FOOTBALL if niche == "football" else None)["candidates"]:
            lo, hi = c["hot"][0] - 8, c["hot"][1] + 8; best = None
            for t in [t for t in starts if lo <= t <= hi - 15]:
                ws = [w for w in W if t <= w["s"] < t + 22]
                if len(ws) < 18: continue
                v = sum(react(w["w"]) for w in ws) + .15 * min(len(ws), 60) + (2 * len(re.findall(FOOTBALL, text(ws), re.I)) if niche == "football" else 0)
                if best is None or v > best[0]: best = (v, t, ws)
            if not best: continue
            v, t, ws = best; tx = text(ws)
            if blocked(tx) or tx.count("[Music]") > 2 or any(u["video"] == s["id"] and u["start"] - 20 < t + 22 and t < u["end"] + 20 for u in used): continue
            hits = len({w for w in viral if len(w) > 4 and w in tx.lower()}); out.append({"video": s["id"], "who": s["who"], "full": s["full"], "stream": s["title"], "posted": s["posted"], "url": f"https://www.youtube.com/watch?v={s['id']}", "start": t, "end": t + 22, "score": round(c["score"] + .25 * v + .8 * hits, 2), "text": tx, "why": c["why"]})
    out.sort(key=lambda m: -m["score"]); return out[:n]

def phrases(ws):
    """[(start, end, words)] split at pauses and sentence ends."""
    P = []; g = []
    for w in ws:
        if g and (w["s"] - g[-1]["e"] > .45 or g[-1]["w"][-1:] in ".?!"): P.append(g); g = []
        g.append(w)
    return [(g[0]["s"], g[-1]["e"], g) for g in P + ([g] if g else [])]

def loudness(f): F = extract_signals.features(f); n = len(F) // 10; v = np.percentile(F[:n * 10].reshape(n, 10, 3)[:, :, 0], 80, axis=1); return v - np.median(v)

def label(ws, peak, taken):
    tx = text(ws).lower()
    for rx, l in TOPICS:
        if re.search(rx, tx) and l not in taken: return l
    P = next((g for a, b, g in phrases(ws) if a <= peak <= b), ws); i = next((k for k, w in enumerate(P) if w["s"] <= peak <= w["e"] + .01), 0); q = [re.sub(r"[^\w$']", "", w["w"]).upper() for w in P[max(0, i - 1):i + 3]]; q = " ".join([x for x in q if x][:4])
    while len(q) > 20 and " " in q: q = q.rsplit(" ", 1)[0]
    return f"\u201c{q}\u201d" if len(q) > 3 else "WAIT FOR IT"

def story(f, off, ws, lo=9, hi=13):
    """Setup, punchline, reaction inside one downloaded part, on sentence edges. Long silences are cut out. Times are in the original stream."""
    P = phrases([w for w in ws if not re.fullmatch(r"\W*", w["w"])]); L = loudness(f); loud = lambda t: float(np.max(L[max(0, int(t * 10) - 2):int(t * 10) + 5], initial=0)); best = None
    if len(P) < 2: return None
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            a, b = P[i][0], P[j][1]; idle = sum(max(0, P[k + 1][0] - P[k][1] - .5) for k in range(i, j)); d = b - a - idle
            if d > hi: break
            if d < lo - 1.5: continue
            g = [w for q in P[i:j + 1] for w in q[2]]; val = [(react(w["w"]) + max(0, min(loud(w["s"]), 15)) / 7, w["s"]) for w in g]; top, at = max(val); place = (at - a) / (b - a)
            v = top * 1.6 + sum(x for x, _ in val) / len(val) * 3 + (1.2 if .35 <= place <= .88 else -1.2) + (.5 if g[-1]["w"][-1:] in ".?!" else 0) + (.4 if i and P[i][0] - P[i - 1][1] > .5 else 0) - .12 * idle
            if best is None or v > best[0]: best = (v, i, j, at, g)
    if not best: return None
    v, i, j, at, g = best; parts = []; a = P[i][0] - .12
    for k in range(i, j):
        if P[k + 1][0] - P[k][1] > .9: parts.append([a, P[k][1] + .25]); a = P[k + 1][0] - .12
    end = min(P[j][1] + .7, P[j + 1][0] - .05 if j + 1 < len(P) else P[j][1] + .7, len(L) / 10); parts.append([a, max(end, P[j][1] + .1)]); parts = [[round(max(0, x) + off, 2), round(y + off, 2)] for x, y in parts]
    if parts[0][1] - off < at and parts[0][1] - parts[0][0] > 1.5: parts[0].append(1.2)      # setup a little faster
    hot = sorted({sw.norm(w["w"]): react(w["w"]) for w in g if len(sw.norm(w["w"])) > 2}.items(), key=lambda q: -q[1])[:3]; hot = [w for w, x in hot if x > 0] or [sw.norm(next(w["w"] for w in g if w["s"] == at))]
    return {"score": v, "parts": parts, "climax": round(at + off, 2), "hype_words": {w: ("red", "green", "yellow")[k % 3] for k, w in enumerate(hot)}, "words": g}

def place(ms):
    """'irl stream in Malaysia' -> 'Malaysia', when all moments come from the same place."""
    p = {(re.search(r"\bin ([A-Z][a-z]+(?: [A-Z][a-z]+)?)", m["stream"]) or [None, None])[1] for m in ms}; return p.pop() if len(p) == 1 else None

def names(ms): w = list(dict.fromkeys(m["who"] for m in ms)); return w[0] if len(w) == 1 else "Streamer"
def meta(ms, niche, labels, kind="ranking"):
    """Title, description and tags. Only says what is true: whose stream it is, that this is a fan edit, and where the original is."""
    who, where = names(ms), place(ms); week = all(time.time() - m["posted"] < 8 * 86400 for m in ms); seed = int(ms[-1]["start"]); fun = {"football": "Football", "streamers": "Funniest", "mixed": "Craziest"}[niche]; top = labels[-1].strip("\u201c\u201d").title()
    T = [f"Top 5 {fun} {who} Moments{' in ' + where if where else ''} 💀", f"Wait For #1 😭 {who}{' in ' + where if where else ''} Top 5", f"Top 5 {who} Moments{' This Week' if week else ''}: {top} 😂"] if kind == "ranking" else [f"{top} 💀 {who}{' in ' + where if where else ''}", f"{who}{' in ' + where if where else ''} was not ready 😭"]
    full = list(dict.fromkeys(m["full"] for m in ms)); tags = [x.lower() for x in dict.fromkeys([*full, *[m["who"] for m in ms], *([where] if where else []), *({"football": ["football", "football funny moments"], "streamers": ["streamer clips", "funny moments"], "mixed": ["funny moments", "viral moments"]}[niche]), "shorts"])]
    hashes = " ".join("#" + re.sub(r"\W", "", t) for t in ["Shorts", *full[:2], "football" if niche == "football" else "funny"]); d = f"Fan-made edit. Not run by {' or '.join(full)}.\nOriginal stream{'s' if len({m['video'] for m in ms}) > 1 else ''}:\n" + "\n".join(dict.fromkeys(f"{m['full']}: https://youtu.be/{m['video']}?t={int(m['start'])}" for m in ms)) + "\n\n" + hashes
    return {"title": T[seed % len(T)][:90] + " #Shorts", "description": d, "tags": tags}

def header(ms, niche):
    who, where = names(ms), place(ms)
    return f"TOP 5 {who.upper()} IN {where.upper()} 💀" if where else {"football": f"TOP 5 {who.upper()} FOOTBALL MOMENTS ⚽", "streamers": f"TOP 5 {who.upper()} MOMENTS 💀", "mixed": f"TOP 5 {who.upper()} AURA MOMENTS 💀"}[niche]

def plan(ms, files, niche, out, cta=None, want=5):
    """ms: moments, files: [(part, offset)] with words ready. Best story becomes #1. Returns (plan, moments used, meta) or None."""
    S = []
    for m, (f, off) in zip(ms, files):
        ws = [w for q in json.loads((ROOT / f"work/{Path(f).stem}.json").read_text(encoding="utf-8"))["segments"] for w in q["words"]]; ws = [w for w in ws if m["start"] - 1 <= w["s"] + off <= m["end"] + 3]
        if blocked(text(ws)): print(f"  skipped (blocked word): {m['text'][:50]}"); continue
        s = story(f, off, ws)
        if s: S.append((s["score"] + .3 * m["score"], s, m, str(f), off))
    if len(S) < want: return None
    S = sorted(sorted(S, key=lambda q: -q[0])[:want], key=lambda q: q[0]); seg, labels = [], []
    for k, (_, s, m, f, off) in enumerate(S):
        r = want - k; l = label(s["words"], s["climax"] - off, labels); labels.append(l); c = s["climax"]
        seg.append({"rank": r, "rank_label": l, "source": f, "offset": off, "source_url": m["url"], "parts": s["parts"], "climax_time": c if r == 1 else None, "hype_words": s["hype_words"], "punch": [c], "shake": [c], "tension": round(.4 + .6 * k / max(1, want - 1), 2)})
    used = [q[2] for q in S]; return {"hook_title": header(used, niche), "music": "auto", "out": out, "cta_text": cta, "page": json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")).get("page") or None, "segments": seg}, used, meta(used, niche, labels)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); ap = argparse.ArgumentParser(); ap.add_argument("url"); ap.add_argument("--niche", default="streamers"); a = ap.parse_args(); vid = re.search(r"(?:v=|youtu\.be/|live/)([\w-]{11})", a.url)[1]
    for m in moments([{"id": vid, "who": "Speed", "full": "IShowSpeed", "title": "", "posted": time.time()}], a.niche): print(f"{radar.hms(m['start'])}  score {m['score']:.1f}  {m['text'][:230]}\n")
