"""May a model decide about Doomroast's clips alone, on days when the others are used up? Measured before it gets the job (user, 2027-01-02).
Every clip the owner approved (taps in the private vault; the same footage once) is shown as it is and in three versions with a fault whose answer is known, because nobody has tapped Reject yet:
   cut: it stops after the first third, before the payoff    mixed: pieces of four different clips    dull: only its first second and a half, stretched
Each version gets the two questions that decide (visual_director.judge, 82; tools/golden.py, 8.5), two looks each. Lumacue and NEARR are not measured: no clip of theirs has been tapped.
   python tools/judge_check.py MODEL [MODEL ...]      numbers only (the log is public); the answers go to state/check/judge.json in the vault; nothing is sent or posted"""
import json, os, statistics as st, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
KINDS = ("whole", "cut", "mixed", "dull"); LOOKS, HANDS = 2, 4; MARKS = ("story", "payoff", "picture", "framing", "clean"); FLAGS = ("complete", "payoff", "clear_scene", "story_hook", "buildup", "ends_on_peak")

def approved(taps, about, there):
    """Ids of approved clips whose video is there, each footage once. about: {id: what is known}."""
    seen, out = set(), []
    for q in taps.get("liked", []):
        name = about.get(q["id"], {}).get("video") or q.get("video") or q.get("title") or q["id"]
        if q["id"] in there and name not in seen: seen.add(name); out.append(q["id"])
    return out

def pieces(kind, n, L):
    """[(clip, from, seconds, slower by)] of one version of clip n. L: the lengths."""
    if kind == "whole": return [(n, 0, L[n], 1)]
    if kind == "cut": return [(n, 0, round(max(2.0, L[n] / 3), 2), 1)]
    if kind == "dull": return [(n, 0, 1.5, 8)]
    return [(i, round(L[i] * .4, 2), 3.0 if L[i] * .6 > 3 else round(L[i] * .5, 2), 1) for i in ((n + k) % len(L) for k in range(4))]

def draw(files, P, out):
    """The pieces one after the other, small and silent: the judges see 320 px tiles."""
    args = [x for i, a, s, _ in P for x in ("-ss", str(a), "-t", str(s), "-i", str(files[i]))]
    chain = ";".join(f"[{k}:v]scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2,setsar=1,setpts={slow}*(PTS-STARTPTS),fps=30[v{k}]" for k, (*_, slow) in enumerate(P)) + ";" + "".join(f"[v{k}]" for k in range(len(P))) + f"concat=n={len(P)}:v=1[v]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex", chain, "-map", "[v]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], check=True, stdin=subprocess.DEVNULL); return out

def split(good, bad):
    """(share of the pairs in which the good clip stands above the bad one, [pass mark, good ones kept, bad ones let through]) with the mark that separates them best."""
    if not good or not bad: return None, None
    above = sum((g > b) + .5 * (g == b) for g in good for b in bad) / len(good) / len(bad)
    best = max(sorted({*good, *bad}), key=lambda m: (sum(g >= m for g in good) / len(good) - sum(b >= m for b in bad) / len(bad), m))
    return round(above, 2), [round(best, 2), round(sum(g >= best for g in good) / len(good), 2), round(sum(b >= best for b in bad) / len(bad), 2)]

def score(rows):
    """Numbers of one model. rows: [{"clip", "kind", "judge": [[points, every yes or no was yes]], "golden": [raw marks]}]."""
    out = {}
    for what in ("judge", "golden"):
        V = {k: [st.mean(q[0] if what == "judge" else q for q in r[what]) for r in rows if r["kind"] == k and r[what]] for k in KINDS}; n = [len(r[what]) for r in rows]
        out[what] = {"answered": round(sum(n) / LOOKS / len(rows), 2), "points": {k: [round(min(v), 1), round(st.median(v), 1), round(max(v), 1)] for k, v in V.items() if v}}
        out[what]["good above bad"], out[what]["best mark, good kept, bad let through"] = split(V["whole"], [x for k in KINDS[1:] for x in V[k]])
        out[what]["good above bad, each"] = {k: split(V["whole"], V[k])[0] for k in KINDS[1:]}
        both = [abs(a - b) for r in rows if len(r[what]) == 2 for a, b in [[q[0] if what == "judge" else q for q in r[what]]]]; out[what]["two looks differ by"] = round(st.mean(both), 1) if both else None
    out["judge"]["every yes or no was yes"] = {k: round(st.mean(q[1] for q in L), 2) for k in KINDS if (L := [q for r in rows if r["kind"] == k for q in r["judge"]])}
    return out

def main(models):
    import common, gemini, golden, hook_lab, r2, visual_director as eye, auto_director as brain
    os.environ.pop("OPENAI_API_KEY", None); brain.DOWN.add("OPENAI"); eye.LOOKS = LOOKS; hook_lab.fresh = lambda *a, **k: ""; mine = threading.local(); ask = eye.ask; W = golden.book()["weights"]; (ROOT / "work").mkdir(exist_ok=True)
    def heard(*a, **k): mine.got = [q for q in ask(*a, **k) if isinstance(q, dict)]; return mine.got
    eye.ask = heard; D = tempfile.TemporaryDirectory(); taps = r2.get_json("state/negative_patterns.json") or {}; there = {k[6:-4] for k, _, _ in r2.listing("clips/") if k.endswith(".mp4")}
    ids = approved(taps, {q["id"]: r2.get_json(f"review/{q['id']}.json") or {} for q in taps.get("liked", [])}, there); files, about = [], []
    for n, i in enumerate(ids): f = ROOT / f"work/approved{n}.mp4"; r2.get(f"clips/{i}.mp4", f); files.append(f); about.append(r2.get_json(f"clips/{i}.json") or {}); common.hear(f)
    L = [eye.length(f) for f in files]; words = [json.loads((ROOT / f"work/{f.stem}.json").read_text(encoding="utf-8"))["segments"] for f in files]; print(f"{len(ids)} approved clips, {len(taps.get('rejected', []))} rejected ones; {len(ids) * 4} versions", flush=True)
    V = [(n, k, draw(files, pieces(k, n, L), ROOT / f"work/check{n}_{k}.mp4")) for n in range(len(ids)) for k in KINDS]
    def one(x):
        n, k, f = x; q = about[n]; kind = "wasted_meme" if q.get("kind") == "wasted_meme" else "stream"; end = {"whole": L[n], "cut": L[n] / 3}.get(k, 0); said = " ".join(str(w.get("text", "")).strip() for w in words[n] if w.get("start", w.get("s", 0)) < end); r = {"clip": n, "kind": k, "judge": [], "golden": []}
        plan = {"channel": "channel_doomroast", "title": str(q.get("title") or ""), **({"style": "wasted_meme", "source": "reddit_x.mp4"} if kind == "wasted_meme" else {"preset": "streamer_hype"})}
        for what in ("judge", "golden"):
            mine.got = []
            try: eye.judge(f, said, kind, channel="channel_doomroast", easy=False, looks=LOOKS) if what == "judge" else golden.score(f, plan)
            except Exception as e: print(f"{what}: {type(e).__name__}", flush=True)
            for g in mine.got:
                try: r[what].append([float(g["visual_score"]), all(g.get(w) is True for w in FLAGS)] if what == "judge" else round(sum(min(10.0, max(0.0, float(g[m]))) * W[m] for m in MARKS), 2))
                except (KeyError, TypeError, ValueError): pass
        return r
    all_ = {"ids": ids}
    for m in models:
        gemini.MODELS = (m,); gemini.SCREENER = ""; gemini.PATIENCE = 400; t = time.time()
        with ThreadPoolExecutor(HANDS) as pool: R = list(pool.map(one, V))
        all_[m] = R; print(f"{m}: {round(time.time() - t)} s\n" + json.dumps(score(R), indent=1), flush=True)
        for r in R: print(f"  clip {r['clip']} {r['kind']}: {r['judge']} {r['golden']}", flush=True)
    r2.put_json("state/check/judge.json", all_)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(__doc__) if len(sys.argv) < 2 else main(sys.argv[1:])
