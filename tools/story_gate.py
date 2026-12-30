"""The story gate. Every clip and every rank must be: setup 3-4 s, punchline 3-5 s, reaction hold 1.0-1.5 s, and no piece may start or end inside a word or a sentence.
A story that breaks the rules is rebuilt around its climax from the same footage. If that is impossible, rendering stops ("gate": "warn" in the plan only warns).
   python tools/story_gate.py plans/x.json      shows the result without rendering (the footage must be downloaded already)"""
import json, re, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
SETUP, CLIMAX, HOLD, TOL = (3.0, 4.0), (3.0, 5.0), (1.0, 1.5), .2; PAUSE, PRE, FAST, SLOW = .45, .1, 1.3, .72

def units(words):
    """Clauses: [{s, e, words, first, last}]. first / last: a sentence starts / ends here (full stop, or a pause)."""
    W = [w for w in words if re.search(r"\w", w["w"])]; U = []; gap = 2.0 if sum(w["w"][-1:] in ".?!" for w in W) > len(W) / 25 else PAUSE       # with punctuation, a pause alone ("I'm ... sorry") does not end a sentence
    for i, w in enumerate(W):
        b4 = W[i - 1] if i else None; stop = b4 is None or b4["w"][-1:] in ".?!" or w["s"] - b4["e"] > gap; soft = b4 is not None and (b4["w"][-1:] in ",;:" or w["s"] - b4["e"] > .25)
        if stop or soft:
            if U: U[-1]["last"] = stop
            U.append({"words": [], "first": stop, "last": True})
        U[-1]["words"].append(w)
    for u in U: u["s"], u["e"] = u["words"][0]["s"], max(u["words"][-1]["e"], u["words"][0]["s"] + .1)
    return U

def edge_problems(parts, words):
    """Which starts and ends cut a word or a sentence. Neighbouring parts without a gap count as one."""
    U = units(words); J = []; out = []
    for p in parts:
        if J and abs(p[0] - J[-1][1]) < .06: J[-1][1] = p[1]
        else: J.append(list(p[:2]))
    W = [w for u in U for w in u["words"]]; S = []
    for u in U:
        if u["first"] or not S: S.append([u["s"], u["e"]])
        else: S[-1][1] = u["e"]
    for a, b in J:
        for t, side in ((a, "starts"), (b, "ends")):
            if any(w["s"] + .06 < t < w["e"] - .06 for w in W): out.append(f"{side} inside a word at {t:.2f}")
            elif any(s + .06 < t < e - .06 for s, e in S): out.append(f"{side} inside a sentence at {t:.2f}")
    return out

def recheck(rep, segments, words):
    """The starts and ends of long clips once more, after the speech step has moved them. The first report is about the draft."""
    for r in rep:
        if r.get("note") != "starts and ends only": continue
        g = [s for s in segments if (f"#{s['rank']} {s['rank_label']}" if s.get("rank") else "clip") == r["story"]]
        e = edge_problems([[s["start"], s["end"]] for s in g], words(g)); r.update(ok=not e, why=e)
        print(f"after the speech step: {r['story']}: {'ok' if not e else '; '.join(e[:3])}")

length = lambda parts: sum((p[1] - p[0]) / (p[2] if len(p) > 2 else 1) for p in parts)
def clock(parts, t):
    """Source time -> seconds from the start of the story."""
    x = 0
    for p in parts:
        v = p[2] if len(p) > 2 else 1
        if t < p[0]: return x
        if t <= p[1]: return x + (t - p[0]) / v
        x += (p[1] - p[0]) / v
    return x

def phases(parts, words, climax):
    """(setup, punchline, hold) in seconds of the finished clip, for the best place where the punchline can begin and stop; all inside the limits when that is possible."""
    U = [u for u in units(words) if any(p[0] - .05 <= (u["s"] + u["e"]) / 2 <= p[1] + .05 for p in parts)]; T = length(parts); best = None
    if not U: return None
    c = min(range(len(U)), key=lambda i: 0 if U[i]["s"] - .02 <= climax <= U[i]["e"] else min(abs(U[i]["s"] - climax), abs(U[i]["e"] - climax)))
    for k in range(c + 1):
        for e in range(c, len(U)):
            a, b = clock(parts, U[k]["s"] - PRE), clock(parts, U[e]["e"]); q = (a, b - a, T - b); miss = sum(max(0, lo - v, v - hi) for v, (lo, hi) in zip(q, (SETUP, CLIMAX, HOLD)))
            if best is None or miss < best[0] - 1e-6: best = (miss, q)
    return tuple(round(v, 2) for v in best[1])

def problems(parts, words, climax):
    out = edge_problems(parts, words); q = phases(parts, words, climax)
    if q is None: return out + ["no speech in this story"], None
    for n, v, (lo, hi) in zip(("setup", "punchline", "reaction hold"), q, (SETUP, CLIMAX, HOLD)):
        if not lo - TOL <= v <= hi + TOL: out.append(f"{n} is {v:.1f}s, should be {lo:g}-{hi:g}s")
    return out, q

def _join(U, i, j, cut=.6, keep=.4):
    """One stretch from clause i to j; silences longer than cut are left out."""
    P = []; a = U[i]["s"] - PRE
    for k in range(i, j):
        if U[k + 1]["s"] - U[k]["e"] > cut and U[k]["last"]: P.append([a, U[k]["e"] + keep / 2]); a = U[k + 1]["s"] - keep / 2
    return P + [[a, U[j]["e"]]]

def build(words, climax=None, value=None, lo=-1e9, hi=1e9, slow_hold=1.0, cover=None):
    """Best story in these words. climax: a time that must be the punchline; without it the strongest word is found with value(word) (reaction words + loudness).
    Returns {"parts", "climax", "phases", "score"} or None. All times on the words' own clock; hi = end of the footage; cover = [(start, end)] of the downloaded parts."""
    U = [u for u in units(words) if u["s"] >= lo and u["e"] <= hi]; best = None; n = len(U); value = value or (lambda w: 0)
    if not n: return None
    have = lambda a, b: cover is None or any(x - .01 <= a and b <= y + .01 for x, y in cover)
    val = [max(value(w) for w in u["words"]) for u in U]
    if climax is not None: C = [min(range(n), key=lambda i: 0 if U[i]["s"] - .05 <= climax <= U[i]["e"] else min(abs(U[i]["s"] - climax), abs(U[i]["e"] - climax)))]
    else: C = sorted(range(n), key=lambda i: -val[i])[:10]
    for c in C:
        for k in range(c, -1, -1):                                         # where the punchline part begins
            if U[c]["e"] - U[k]["s"] > CLIMAX[1]: break
            for e in range(c, n):                                          # and where it stops
                punch = U[e]["e"] - U[k]["s"] + PRE
                if punch > CLIMAX[1]: break
                if not U[e]["last"] or punch < CLIMAX[0]: continue
                j = e; nxt = U[e + 1]["s"] if e + 1 < n else hi            # hold: the quiet after it, or a short reaction that fits completely
                while nxt - U[e]["e"] < HOLD[1] and j + 1 < n and U[j + 1]["e"] - U[e]["e"] <= HOLD[1] - .1:
                    j += 1; nxt = U[j + 1]["s"] if j + 1 < n else hi
                while j > e and not U[j]["last"]: j -= 1; nxt = U[j + 1]["s"]
                room = min(nxt - .06, hi) - U[e]["e"]; v = slow_hold
                if room / v < HOLD[0] + .1: v = max(SLOW, room / (HOLD[0] + .1))
                if room / v < HOLD[0]: continue
                hold = min(room, HOLD[1] * .9 * v); hold = max(hold, U[j]["e"] - U[e]["e"] + .08)
                if hold / v > HOLD[1] or not have(U[k]["s"] - PRE, U[e]["e"] + hold): continue
                for m in range(k - 1, -1, -1):                             # last clause of the setup; whole sentences may be skipped before the punchline
                    if m < k - 1 and not (U[m]["last"] and U[k]["first"]): continue
                    if U[k]["s"] - U[m]["e"] > 12: break
                    for i in range(m, -1, -1):
                        if not U[i]["first"]: continue
                        P = _join(U, i, m); d = length(P)
                        if d > SETUP[1] * FAST: break
                        if d < SETUP[0] or not all(have(x, y) for x, y in P): continue
                        speed = 1.0 if d <= 3.7 else min(FAST, d / 3.7); skip = 0 if m == k - 1 else U[k]["s"] - U[m]["e"]
                        s = 1.6 * val[c] + .5 * max(val[k:e + 1]) + .25 * sum(val[i:m + 1]) / (m - i + 1) - .12 * skip - .8 * (speed - 1) - 1.5 * (1 - v) - .3 * abs(punch - 4.5) - .25 * len(P) + (.4 if i == 0 or U[i]["s"] - U[i - 1]["e"] > .5 else 0)
                        if best is None or s > best[0]: best = (s, i, m, k, e, c, P, speed, hold, v)
    if not best: return None
    s, i, m, k, e, c, P, speed, hold, v = best; a = U[k]["s"] - PRE
    if m == k - 1 and a - P[-1][1] < .6: P[-1][1] = a
    else: P[-1][1] = min(P[-1][1] + .2, a)
    w = max(U[c]["words"], key=value); at = climax if climax is not None and U[c]["s"] - .05 <= climax <= U[c]["e"] else w["s"]
    parts = [[round(x, 2), round(y, 2)] + ([round(speed, 2)] if speed > 1.02 else []) for x, y in P] + [[round(a, 2), round(U[e]["e"] + (0 if v < .99 else hold), 2)]]
    if v < .99: parts.append([round(U[e]["e"], 2), round(U[e]["e"] + hold, 2), round(v, 2)])
    return {"parts": parts, "climax": round(at, 2), "phases": phases(parts, words, at), "score": s}

def energy(src):
    """Loudness over the usual level, 10 values a second."""
    import extract_signals; F = extract_signals.features(src); n = len(F) // 10; v = np.percentile(F[:n * 10].reshape(n, 10, 3)[:, :, 0], 80, axis=1); return v - np.median(v)
def valuer(src, off=0):
    import auto_director as d; L = energy(src); return lambda w: d.react(w["w"]) + max(0, min(float(np.max(L[max(0, int((w["s"] - off) * 10) - 2):int((w["s"] - off) * 10) + 5], initial=0)), 15)) / 7

def enforce(p, src_of, words_of, hold_speed=1.0):
    """p: plan with segments that have start and end (after ranking()). Checks each story, rebuilds broken ones, returns (plan, report)."""
    mode = p.get("gate", "strict"); rep = []
    if mode == "off": return p, rep
    G = []
    for s in p["segments"]:                                                # one story = all segments of one rank, or the whole clip
        if G and s.get("rank") == G[-1][-1].get("rank"): G[-1].append(s)
        else: G.append([s])
    out = []; bad = []; moved = False; top = p.get("climax_seg"); t_all = p.get("climax_time")
    for g in G:
        f, off = src_of(g[0]); files = list(dict.fromkeys(src_of(s) for s in g)); W = []
        for ff, oo in sorted(files, key=lambda q: q[1]): W += [w for w in ({**w, "s": w["s"] + oo, "e": w["e"] + oo} for w in words_of(ff)) if not W or w["s"] > W[-1]["s"] + .02]
        cover = [(oo, oo + words_end(ff)) for ff, oo in files]; name = f"#{g[0]['rank']} {g[0]['rank_label']}" if g[0].get("rank") else "clip"; first = len(out)
        def sp(s): r = next((r for r in s.get("speed_ramp", []) if r["start"] <= s["start"] + .05 and r["end"] >= s["end"] - .05), None); return [r["speed"]] if r else []
        parts = [[s["start"], s["end"], *sp(s)] for s in g]
        said = [w for w in W if any(a <= (w["s"] + w["e"]) / 2 < b for a, b, *_ in parts)]; long_clip = mode == "edges" or not g[0].get("rank") and length(parts) > 15
        if not said or long_clip:                                          # silent scene: nothing to protect; long or meme clip: only its starts and ends are checked
            e = edge_problems(parts, W) if said else []; rep.append({"story": name, "ok": not e, "changed": False, "why": e, "phases": None, "climax": None, "note": "starts and ends only" if said else "no speech"}); out += g
            if e: bad.append(f"{name}: " + "; ".join(e))
            continue
        c = next((s["climax_time"] for s in g if s.get("climax_time") is not None), None)
        if c is None and t_all is not None and any(a <= t_all < b for a, b, *_ in parts): c = t_all
        val = None
        if c is None: val = valuer(f, off); inside = [w for w in W if any(a <= w["s"] < b for a, b, *_ in parts)]; c = max(inside, key=val)["s"] if inside else parts[-1][0]
        pr, q = problems(parts, W, c)
        if not pr: rep.append({"story": name, "ok": True, "changed": False, "phases": q, "climax": c}); out += g; new = g
        else:
            r = build(W, c, val or valuer(*next((q for q, (x, y) in zip(files, cover) if x <= c <= y), (f, off))), parts[0][0] - 9, min(max(y for _, y in cover), parts[-1][1] + 6), hold_speed, cover)
            left = problems(r["parts"], W, r["climax"])[0] if r else pr
            if r and not left:
                keep = {k: v for k, v in g[0].items() if k not in ("start", "end", "start_time", "end_time", "speed_ramp", "climax_time", "transition", "parts")}; new = []
                for i, x in enumerate(r["parts"]):
                    fo = next(q for q, (u, v) in zip(files, cover) if u - .01 <= x[0] and x[1] <= v + .01); s = {**keep, "source": str(fo[0]), "offset": fo[1], "start": x[0], "end": x[1], "start_time": x[0], "end_time": x[1]}
                    if len(x) > 2: s["speed_ramp"] = [{"start": x[0], "end": x[1], "speed": x[2]}]
                    if i == 0 and "transition" in g[0]: s["transition"] = g[0]["transition"]
                    if i: s["transition"] = "none" if abs(x[0] - r["parts"][i - 1][1]) < .06 else g[0].get("inner_transition", "cut")
                    if x[0] <= c < x[1]: s["climax_time"] = c
                    new.append(s)
                rep.append({"story": name, "ok": True, "changed": True, "why": pr, "phases": r["phases"], "climax": c}); out += new; moved = True
            else: rep.append({"story": name, "ok": False, "changed": False, "why": left, "phases": q, "climax": c}); bad.append(f"{name}: " + "; ".join(left)); out += g; new = g
        if t_all is not None and any(s["start"] <= t_all < s["end"] for s in new) and (top is None or p["segments"][top] in g): p["climax_seg"] = first + next(i for i, s in enumerate(new) if s["start"] <= t_all < s["end"])
    if p.get("ranks"):                                                     # segment numbers have changed
        p["ranks"] = [(next(i for i, s in enumerate(out) if s["rank"] == r), r, l) for _, r, l in p["ranks"]]
    p["segments"] = out
    for r in rep: print(f"gate: {r['story']}: {'rebuilt' if r['changed'] else 'ok' if r['ok'] else 'NOT OK'}" + (f", setup {r['phases'][0]:.1f}s, punchline {r['phases'][1]:.1f}s, hold {r['phases'][2]:.1f}s" if r["phases"] else "") + (f"  ({'; '.join(r['why'][:3])})" if r.get("why") else "") + (f"  [{r['note']}]" if r.get("note") else ""), flush=True)
    if bad and mode == "strict": sys.exit("The story gate stopped this render:\n  " + "\n  ".join(bad) + "\nChoose other parts, or set \"gate\": \"warn\" in the plan.")
    return p, rep

def words_end(f):
    import subprocess; return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout or 0)
