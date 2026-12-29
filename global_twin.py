"""A Spanish or Portuguese copy of a finished clip: same video and voice, translated header, pills, captions and subtitles.
   python global_twin.py plans/x.json --lang es      (the English clip must have been rendered first)
No translator is installed. The first run writes plans/twins/x.es.json listing every text; fill in the empty "text" values
(Claude can do it in a session, or a speaker of the language), then run the same command again to render output/x_es.mp4."""
import argparse, json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import promo
LANGS = {"es": "Spanish", "pt": "Portuguese"}
KEYS = ("hook_title", "header", "cta_text", "debate_tag", "hook", "caption", "rank_label")

def phrases(words):
    """Words on the clip's clock -> short lines: [{s, e, piece, lim, en}]."""
    out = []; g = []
    def close():
        if g: out.append({"s": round(g[0]["s"], 3), "e": round(g[-1]["e"], 3), "piece": g[0]["piece"], "lim": round(g[0]["lim"], 3), "en": " ".join(w["w"] for w in g), "text": ""})
    for w in words:
        if g and (len(g) >= 6 or w["s"] - g[-1]["e"] > .45 or g[-1]["w"][-1:] in ".?!" or w["piece"] != g[-1]["piece"]): close(); g = []
        g.append(w)
    close(); return out

def split(P):
    """Translated lines back into timed words: each line's time is shared by the length of its words."""
    out = []
    for p in P:
        W = p["text"].split(); total = sum(len(w) + 1 for w in W); t = p["s"]
        for w in W: d = (p["e"] - p["s"]) * (len(w) + 1) / total; out.append({"w": w, "s": t, "e": t + d, "piece": p["piece"], "lim": p["lim"]}); t += d
    return out

def texts(node, found):
    """Every on-screen string in a plan."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in KEYS and isinstance(v, str) and v.strip(): found[v] = ""
            else: texts(v, found)
    elif isinstance(node, list):
        for v in node: texts(v, found)
    return found

def swap(node, table):
    if isinstance(node, dict): return {k: table.get(v, v) if k in KEYS and isinstance(v, str) else swap(v, table) for k, v in node.items()}
    return [swap(v, table) for v in node] if isinstance(node, list) else node

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("plan"); ap.add_argument("--lang", required=True, choices=LANGS); a = ap.parse_args()
    f = Path(a.plan); plan = json.loads(f.read_text(encoding="utf-8")); out = Path(plan.get("out", f"output/{f.stem}.mp4")); todo = ROOT / f"plans/twins/{f.stem}.{a.lang}.json"
    if "cta_text" not in plan and plan.get("style") not in ("wasted_meme", "wasted_trilogy"):      # the app pill is added while rendering, so it is listed here
        kind = plan.get("niche") or plan.get("preset") or ("top5" if any("rank" in s for s in plan.get("segments", [])) else None)
        if kind: plan["cta_text"] = promo.badge(kind)
    if not todo.exists():
        w = ROOT / f"work/{out.stem}.words.json"
        if not w.exists() and plan.get("style") not in ("wasted_meme", "wasted_trilogy"): sys.exit(f"Render the English clip first: python tools/make_clip.py {a.plan}")
        data = {"language": LANGS[a.lang], "strings": texts(plan, {}), "lines": json.loads(w.read_text(encoding="utf-8")) if w.exists() else []}
        todo.parent.mkdir(parents=True, exist_ok=True); todo.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Wrote {todo.relative_to(ROOT)}: {len(data['strings'])} titles and {len(data['lines'])} subtitle lines to translate into {LANGS[a.lang]}. Fill them in and run this again."); return
    data = json.loads(todo.read_text(encoding="utf-8")); empty = [k for k, v in data["strings"].items() if not v.strip()] + [p["en"] for p in data["lines"] if not p["text"].strip()]
    if empty: sys.exit(f"{len(empty)} texts in {todo.relative_to(ROOT)} are still empty, for example: {empty[0]}")
    twin = swap(plan, data["strings"]); twin["out"] = str(out.with_name(f"{out.stem}_{a.lang}.mp4")); twin["caption_lint"] = False
    if data["lines"]: twin["subtitle_twin"] = data["lines"]
    p = todo.with_name(f"{f.stem}_{a.lang}.plan.json"); p.write_text(json.dumps(twin, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(p), *(["--mode", "ranking"] if any("rank" in s for s in twin.get("segments", [])) else [])], cwd=ROOT).returncode)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); main()
