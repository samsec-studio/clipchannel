"""Who has been in the drama edits: state/characters.json. It keeps the main person of one edit the same from Act 1 to the drop, and gives other people and other shows a turn next time.
   python tools/characters.py       shows what is remembered
A person is remembered as a few words about the look ("short black hair, blue boxing gloves"), taken from the same frame grid the vision director already sees. No face recognition and no names."""
import json, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; FILE = ROOT / "state/characters.json"

def load(): return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {"edits": []}

def show_of(title, words):
    """The show a video is about: the first of the channel's match words found in its title."""
    return next((w for w in sorted(words, key=len, reverse=True) if w.lower() in str(title).lower()), "")

def clean(text): return " ".join(re.sub(r"[^\w ,'-]", " ", str(text)).split())[:120]

def people(got, count):
    """The model's list of people, checked: [{"look", "shots"}], most shots first. A shot belongs to one person only."""
    out, seen = [], set()
    for q in got if isinstance(got, list) else []:
        if not isinstance(q, dict): continue
        L = q.get("shots"); shots = [int(n) for n in (L if isinstance(L, list) else []) if str(n).isdigit() and 1 <= int(n) <= count and int(n) not in seen]; seen.update(shots)
        if shots and clean(q.get("look")): out.append({"look": clean(q["look"]), "shots": shots})
    return sorted(out, key=lambda q: -len(q["shots"]))[:5]

def lead(crowd, act2):
    """The person most of Act 2 shows, or None."""
    best = max(crowd, key=lambda q: len(set(q["shots"]) & set(act2)), default=None); return best if best and len(set(best["shots"]) & set(act2)) >= 3 else None

def before(show, channel, most=3):
    """The looks that led this account's last edits from the show."""
    return [e["look"] for e in load()["edits"] if e["show"] == show and e["channel"] == channel and e["look"]][-most:] if show else []

def order(videos, channel, words):
    """The same videos, but shows this account used lately go to the back of their group."""
    last = {e["show"]: i for i, e in enumerate(load()["edits"]) if e["channel"] == channel and e["show"]}; return sorted(videos, key=lambda v: last.get(show_of(v.get("title"), words), -1))

def remember(video, show, channel, look, others=()):
    D = load(); D["edits"] = [e for e in D["edits"] if e["video"] != video or e["channel"] != channel]; D["edits"].append({"video": video, "show": show, "channel": channel, "look": look or "", "others": list(others), "when": time.strftime("%Y-%m-%d")})
    D["edits"] = D["edits"][-300:]; FILE.parent.mkdir(exist_ok=True); t = FILE.with_suffix(".tmp"); t.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding="utf-8"); t.replace(FILE)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8"); E = load()["edits"]
    for e in E: print(f"  {e['when']}  {e['channel']:<8} {e['show'] or '?':<18} lead: {e['look'] or '?'}" + (f"   also: {'; '.join(e['others'])}" if e["others"] else ""))
    if not E: print("Nothing remembered yet.")
