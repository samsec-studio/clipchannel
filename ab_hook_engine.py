"""Two openings for one strong moment, to compare 3-second retention.
  a: deadpan caption on a white bar (wasted_meme)      b: the climax first, frozen, with a loud hook line, then the story
   python ab_hook_engine.py plans/auto_x.json          writes plans/ab_auto_x_a.json and _b.json from the plan's #1 moment
viral_score is 0-100 against the best candidate of the same run. It ranks moments; it does not predict views."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import cover_maker
THRESHOLD = 85
HOOKS = ["NO WAY HE DID THAT", "WATCH HIS FACE", "IT GETS WORSE", "HE REALLY SAID THAT"]

def viral_score(score, best): return round(100 * max(score, 0) / best) if best > 0 else 0

def variants(plan, name):
    """plan: a normal or ranking plan. Uses its climax story. Returns [(file, plan)]."""
    S = plan["segments"]; top = next((s for s in S if s.get("climax_time") is not None), S[-1]); story = [s for s in S if s.get("rank") == top.get("rank") and s["source"] == top["source"]]
    parts = [(p[0], p[1]) for s in story for p in (s.get("parts") or [(s.get("start", s.get("start_time")), s.get("end", s.get("end_time")))])]
    climax = top.get("climax_time") if top.get("climax_time") is not None else parts[-1][0]; off = top.get("offset", 0)
    f = Path(top["source"]); w = ROOT / f"work/{f.stem}.json"; said = " ".join(q["w"] for g in json.loads(w.read_text(encoding="utf-8"))["segments"] for q in g["words"] if parts[0][0] <= q["s"] + off <= parts[-1][1]) if w.exists() else ""
    import auto_director; pick, drafts = auto_director.best_caption(said, category="streamer_chaos"); pov = next((d["text"] for d in drafts if d["text"].startswith("pov")), pick); seed = int(parts[-1][1])
    a = {"style": "wasted_meme", "variant": "a", "caption": pov, "caption_drafts": [d["text"] for d in drafts], "source": top["source"], "offset": off, "segments": [{"start": x, "end": y} for x, y in parts], "punch": climax,
         "title": cover_maker.title("clip", said, seed), "out": f"output/{name}_a.mp4"}
    seg = [{"source": top["source"], "offset": off, "start": x, "end": y, **({"transition": "cut"} if i else {}), **({"climax_time": climax} if x <= climax < y else {})} for i, (x, y) in enumerate(parts)]
    b = {"style": "hype", "variant": "b", "music": "auto", "gate": "edges", "segments": seg, "climax_time": climax, "hook_cold_open": {"start": max(parts[0][0], climax - .3), "dur": 1.2, "freeze": .4, "text": HOOKS[seed % len(HOOKS)]},
         "title": cover_maker.title("clip", said, seed + 1), "out": f"output/{name}_b.mp4"}
    out = []
    for letter, p in (("a", a), ("b", b)):
        q = ROOT / f"plans/ab_{name}_{letter}.json"; q.parent.mkdir(exist_ok=True); q.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8"); out.append((q, p))
    return out

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); f = Path(sys.argv[1])
    for q, p in variants(json.loads(f.read_text(encoding="utf-8")), f.stem): print(f"{q.name}: {p.get('caption') or p['hook_cold_open']['text']}")
