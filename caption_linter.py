"""Checks and drafts the white header captions.
   python caption_linter.py "Bro Tried To Jump The Fence 😂😂😂"            what is wrong with it
   python caption_linter.py --from "Guy tries to jump a fence" [--comment "..."]   three drafts and the pick
The checker is strict about form (short, casual lower case, at most 2 emojis, no robot words). It cannot know what is funny:
the drafts come from simple rules and the swipe file, so read them, or let Claude Code write them when preparing a plan."""
import argparse, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
from common import FONT
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
MIN_WORDS, MAX_WORDS, MAX_LINES, MAX_EMOJI = 5, 9, 2, 1                      # 5 to 9 words since 2026-12-31 (user)

def swipe(): return json.loads((ROOT / "config/caption_swipe_file.json").read_text(encoding="utf-8"))
def emojis(t): return len(EMOJI.findall(re.sub(r"\u200d" + EMOJI.pattern + "|\ufe0f|[\U0001F3FB-\U0001F3FF]", "", t)))
def words(t): return [w for w in EMOJI.sub(" ", t).replace("\ufe0f", " ").replace("\u200d", " ").split() if re.search(r"\w", w)]
def lines(t):
    from PIL import ImageFont
    f = next((p for p in (Path("C:/Windows/Fonts/arialbd.ttf"),) if p.exists()), FONT); f = ImageFont.truetype(str(f), 60); n, x = 1, 0
    for i, part in enumerate(t.split("\n")):
        if i: n += 1; x = 0
        for w in part.split():
            size = f.getlength(EMOJI.sub("", w)) + 66 * len(EMOJI.findall(w))
            if x and x + 17 + size > 960: n += 1; x = size
            else: x += (17 if x else 0) + size
    return n

def problems(t, cfg=None):
    cfg = cfg or swipe(); out = []; W = words(t)
    if not W: return ["it has no words"]
    if not MIN_WORDS <= len(W) <= MAX_WORDS: out.append(f"{len(W)} words, want {MIN_WORDS}-{MAX_WORDS}")
    if lines(t) > MAX_LINES: out.append(f"more than {MAX_LINES} lines")
    low = " " + re.sub(r"[^a-z0-9' ]+", " ", t.lower()) + " "
    out += [f'robot wording: "{b}"' for b in cfg["banned"] if f" {b} " in low]
    from hook_lab import FILLER
    if m := FILLER.search(t): out.append(f'worn-out wording: "{m[0].lower()}"')
    caps = [w for w in (re.sub(r"[^A-Za-z0-9]", "", w) for w in W) if w != w.lower()]
    if caps: out.append(f"capital letters: {', '.join(caps[:4])}")
    if emojis(t) and not EMOJI.search(t.rstrip(" \ufe0f")[-1:]): out.append("the emoji goes at the end")
    if emojis(t) > MAX_EMOJI: out.append(f"{emojis(t)} emojis, at most {MAX_EMOJI}")
    return out

def lower(t, cfg):
    """All lower case."""
    return t.lower()

def action(title, cfg):
    """'Guy tries to jump his fence' -> 'jump your fence', or None."""
    t = re.sub(r"\[[^\]]*\]|#\w+|\(oc\)", "", title or "", flags=re.I); t = " ".join(EMOJI.sub("", t).split()).strip(" .!?-:|")
    m = re.search(r"\b(?:tries|trying|tried|attempts|attempting|attempt) to (.+)", t, re.I)
    if not m: return None
    a = re.sub(r"\b(his|her|their|my)\b", "your", lower(m[1], cfg).split(",")[0]); return a if 1 <= len(a.split()) <= 7 else None

def candidates(title, comments=(), category=None, cfg=None):
    """[{style, text, source, problems, score}], one per style."""
    cfg = cfg or swipe(); C = cfg["categories"]; low = (title or "").lower(); act = action(title, cfg)
    category = category or max(C, key=lambda k: (len(re.findall(C[k]["words"], low)), k == "relatable_pov"))
    topic = {w for w in re.findall(r"[a-z0-9]{3,}", low)} - {"the", "and", "his", "her", "with", "this", "that", "guy", "man", "tries", "when"}
    blocked = [re.compile(l, re.I) for l in (ROOT / "config/blocked_words.txt").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    def make(style, text, source):
        p = problems(text, cfg) + (["blocked word"] if any(b.search(text) for b in blocked) else []); n = len(words(text))
        score = 2 * bool(topic & set(re.findall(r"[a-z0-9]{3,}", text.lower()))) + 3 * (source == "top comment") + 1 * (source == "from the title") + .5 * bool(re.match(r"(pov|me|when|bro)\b", text)) + .5 * ("you" in text.split()) - .15 * abs(n - 7)
        return {"style": style, "text": text, "source": source, "problems": p, "score": round(score, 2)}
    def shapes(cats, starts=None, avoid=()):
        T = [t for k in cats for t in C[k]["templates"] if not starts or re.match(starts, t)]
        fit = [make("", t.replace("{act}", act or ""), "swipe file") for t in T if t not in avoid and (act or "{act}" not in t)]
        seed = sum(map(ord, title or "")); ok = [q for q in fit if not q["problems"]]
        return max(ok, key=lambda q: (q["score"], (seed * 31 + sum(map(ord, q["text"]))) % 97)) if ok else None
    out = []
    pov = make("pov_style", f"pov: you try to {act} 💀", "from the title") if act else None
    if not pov or pov["problems"]: pov = {**(shapes([category], r"(pov|me|my|when|the)\b") or shapes(list(C), r"(pov|me|my|when|the)\b")), "style": "pov_style"}
    out.append(pov)
    bro = make("bro_style", f"bro really tried to {act} 😭", "from the title") if act else None
    if not bro or bro["problems"]: bro = {**(shapes([category, "bro_observation"], r"bro\b") or shapes(["bro_observation"], r"bro\b")), "style": "bro_style"}
    out.append(bro)
    remix = None
    for q in comments:
        t = lower(" ".join(str(q.get("body", q) if isinstance(q, dict) else q).split()).strip(' ."'), cfg)
        if 3 <= len(words(t)) <= MAX_WORDS and not re.search(r"http|/r/|\bu/|\bop\b|\bsub\b|edit:|reddit|upvote|>", t):
            m = make("comment_remix", t, "top comment")
            if not m["problems"]: remix = m; break
    out.append(remix or {**shapes([category], None, {pov["text"], bro["text"]}), "style": "comment_remix"})
    return out

def best(title, comments=(), category=None):
    C = candidates(title, comments, category); return max((q for q in C if not q["problems"]), key=lambda q: q["score"])["text"], C

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("caption", nargs="?"); ap.add_argument("--from", dest="title"); ap.add_argument("--comment", action="append", default=[]); a = ap.parse_args()
    if a.title:
        pick, C = best(a.title, a.comment)
        for q in C: print(f"  {q['style']:<14} {q['text']}   [{q['source']}, score {q['score']}]" + (f"  REJECTED: {'; '.join(q['problems'])}" if q["problems"] else ""))
        print("pick:", pick)
    elif a.caption:
        p = problems(a.caption); print("fine" if not p else "rejected: " + "; ".join(p)); sys.exit(1 if p else 0)
    else: ap.print_help()
