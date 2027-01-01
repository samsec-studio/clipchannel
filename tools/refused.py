"""Why a clip was refused, in full (user, 2027-01-01): account, id, title, what was asked and the exact reason. Only in the private vault, state/refused/<day>/<run>.json; the public log gets no titles.
The footage of a refused set stays KEEP days, so that it can be used again when a rule changes (tools/stock.py tidies up after that).
   python tools/refused.py [days]                       the list of the last days, newest first
   python tools/refused.py --again channel_lumacue ID   takes a refused set off the list of used ones, so that the next run looks at it once more"""
import os, sys, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import r2
KEEP = 14; MINE = []; NAME = f"{os.environ.get('GITHUB_RUN_ID', 'pc')}_{uuid.uuid4().hex[:8]}"

def note(channel, id_, title, why, stage, **more):
    """One refusal more. A vault that does not answer never stops the work."""
    now = datetime.now(timezone.utc); MINE.append({"at": now.isoformat(timespec="seconds"), "channel": channel, "id": str(id_), "title": str(title or "")[:200], "stage": stage, "why": str(why)[:400], **{k: v for k, v in more.items() if v not in (None, "")}})
    try: r2.put_json(f"state/refused/{now:%Y-%m-%d}/{NAME}.json", MINE)
    except (r2.R2Error, OSError, ValueError, KeyError): pass

def lately(days=KEEP):
    """Every refusal of the last days, newest first."""
    first = f"{datetime.now(timezone.utc) - timedelta(days=days):%Y-%m-%d}"
    return sorted((q for k, _, _ in r2.listing("state/refused/") if k.split("/")[2] >= first for q in r2.get_json(k) or []), key=lambda q: q["at"], reverse=True)

def sweep(days=45):
    first = f"{datetime.now(timezone.utc) - timedelta(days=days):%Y-%m-%d}"; [r2.delete(k) for k, _, _ in r2.listing("state/refused/") if k.split("/")[2] < first]

def again(channel, id_):
    """Offers a refused set once more. Returns whether it was on a list."""
    import stock; hit = False
    for n in stock.USED[channel]:
        L = r2.get_json(f"state/{n}.json") or []
        if id_ in L: r2.put_json(f"state/{n}.json", [x for x in L if x != id_]); hit = True
    return hit

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS"): sys.exit("Not on GitHub: its logs are public.")
    if "--again" in sys.argv: print("offered again" if again(*sys.argv[2:4]) else "not on the list")
    else:
        for q in lately(int(sys.argv[1]) if sys.argv[1:] else KEEP): print(f"{q['at'][:16]}  {q['channel'].removeprefix('channel_'):9} {q['stage']:9} {q['id']:20} {q['title'][:50]:50} {q['why']}")
