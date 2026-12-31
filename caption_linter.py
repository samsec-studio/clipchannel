"""Checks and drafts the white header captions.
   python caption_linter.py "Bro Tried To Jump The Fence 😂😂😂"            what is wrong with it
   python caption_linter.py --from "Guy tries to jump a fence" [--comment "..."]   one line for that scene
The checker is strict about form (4 to 7 words, casual, never in capitals, no label before it, at most one emoji, no robot words). It cannot know what is funny,
and it writes nothing itself: a line is written for its own scene by the model or by hand."""
import argparse, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
from common import FONT
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
from hook_lab import FILLER, LEAST as MIN_WORDS, MOST as MAX_WORDS, TENSE
import onscreen
MAX_LINES, MAX_EMOJI = 2, 1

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
    if m := FILLER.search(t): out.append(f'worn-out wording: "{m[0].lower()}"')
    if onscreen.shouting(t): out.append("written in capitals")
    if onscreen.LABEL.match(t): out.append("a label before the line")
    if emojis(t) and not EMOJI.search(t.rstrip(" \ufe0f")[-1:]): out.append("the emoji goes at the end")
    if emojis(t) > MAX_EMOJI: out.append(f"{emojis(t)} emojis, at most {MAX_EMOJI}")
    return out

def best(title, comments=()):
    """The top comment of the post when it can stand as the line, else "". There are no ready-made lines any more (user, 2026-12-31)."""
    for q in comments:
        t = " ".join(str(q.get("body", q) if isinstance(q, dict) else q).split()).strip(' ."').lower()
        if not re.search(r"http|/r/|\bu/|\bop\b|\bsub\b|edit:|reddit|upvote|>", t) and not problems(t):
            import auto_director
            if not auto_director.blocked(t): return t
    return ""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("caption", nargs="?"); ap.add_argument("--from", dest="title"); ap.add_argument("--comment", action="append", default=[]); a = ap.parse_args()
    if a.title: import hook_lab; print(best(a.title, a.comment) or hook_lab.fresh("", "channel_doomroast", title=a.title) or "no line: write one for this scene")
    elif a.caption:
        p = problems(a.caption); print("fine" if not p else "rejected: " + "; ".join(p)); sys.exit(1 if p else 0)
    else: ap.print_help()
