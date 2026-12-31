"""How much unused footage lies in the vault, and when it is enough (user, 2026-12-31: a buffer of 7 to 14 days, so that the engine never runs dry).
Counted are arcs, not files: one arc is the footage of one story, twelve or more single shots of one lead (raw/<channel>/shots/<id>_a1/) or one stretch of a film with its sound (raw/<channel>/packs/<id>_a1.mp4).
Each account may hold TARGET of them and SHARE bytes; the whole vault stays under its free 10 GB (r2.ROOM). vault.prune removes what is older than 14 days.
   python tools/stock.py              the numbers
   python tools/stock.py --tidy       first removes the arcs that were used already (harvest_vault.yml does this)
On GitHub the table is also written into the summary of the run. Numbers only: no titles, no sources."""
import os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import r2
TARGET, POSTS = 20, 12                                                     # arcs for each account, and Reddit posts for Doomroast
SHARE = {"channel_doomroast": 3e9, "channel_lumacue": 2.2e9, "channel_nearr": 1.8e9}      # 7 GB in all; the rest of the free 10 GB is for packages, finished clips and songs
USED = {"channel_doomroast": ("library_used_packs_channel_doomroast",), "channel_lumacue": ("library_used_lumacue", "library_used_sport"), "channel_nearr": ("library_used_nearr",)}      # what fetch_vault.remember() writes
ARC = re.compile(r"raw/(channel_[a-z]+)/(?:packs/([\w-]{4,40})\.(?:mp4|json)|shots/([\w-]{4,40})/[\w.]+)")

def spent(channel): return {i for n in USED[channel] for i in r2.get_json(f"state/{n}.json") or []}

def lying(channel):
    """{arc: {"keys", "bytes", "whole"}}: every arc of the account that is in the vault, used or not. whole: its description, which is uploaded last, is there."""
    out = {}
    for k, size, _ in r2.listing(f"raw/{channel}/"):
        m = ARC.fullmatch(k)
        if m: q = out.setdefault(m[2] or m[3], {"keys": [], "bytes": 0, "whole": False}); q["keys"].append(k); q["bytes"] += size; q["whole"] |= k.endswith(".json")
    return out

def arcs(channel): old = spent(channel); return {i: q for i, q in lying(channel).items() if q["whole"] and i not in old}
def full(channel):
    """Whether the account needs nothing more: enough arcs, or no room left for it."""
    return len(arcs(channel)) >= TARGET or sum(q["bytes"] for q in lying(channel).values()) >= SHARE[channel] or r2.used() >= r2.ROOM - 5e8

def posts(): return [k for k, _, _ in r2.listing("raw/channel_doomroast/reddit/") if k.endswith(".json")]

def tidy():
    """Removes the arcs that became a clip or were refused for good. Returns how many."""
    n = 0
    for c in USED:
        old = spent(c)
        for i, q in lying(c).items():
            if i in old: [r2.delete(k) for k in sorted(q["keys"], key=lambda k: not k.endswith(".json"))]; n += 1      # the description first: half an arc is never offered
    return n

def table():
    import vault
    L = ["| Account | Unused arcs | Ready packages | Reddit posts | Size |", "|---|---|---|---|---|"]
    for c in USED: A = arcs(c); L.append(f"| {c.removeprefix('channel_')} | {len(A)} of {TARGET} | {len(vault.waiting(c))} | {len(posts()) if c == 'channel_doomroast' else '-'} | {sum(q['bytes'] for q in A.values()) / 1e9:.2f} GB |")
    return "\n".join([*L, "", f"The whole vault: {r2.used() / 1e9:.2f} of 10 GB"])

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if not r2.ready(): sys.exit("The vault is not set up yet.")
    if "--tidy" in sys.argv: print(f"{tidy()} used arcs removed")
    t = table(); print(t); f = os.environ.get("GITHUB_STEP_SUMMARY")
    if f and "--quiet" not in sys.argv:
        with open(f, "a", encoding="utf-8") as g: g.write("## Footage in the vault\n" + t + "\n")
