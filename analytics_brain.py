"""The weekly look at how the posted Reels did, and what to make more of. A first version: it learns and reports, it changes nothing by itself.
   python analytics_brain.py              reads the numbers, updates the memory and sends you the summary
   python analytics_brain.py --dry-run    the same, but nothing is saved or sent
How it learns: every choice (which kind of clip, which slot, how long, how fast the first cut, which song) is an "arm". Each Reel gives its arms a reward from 0 to 1:
45% how much of it people watched, 35% shares, 10% saves, 10% views against the account's middle. The next pick is drawn from what is known so far
(Thompson sampling), so good choices come up more often while others still get a chance. A choice needs 5 Reels before it counts.
Locked by the user and never an arm: colours, titles' place, the 82 gate, which account gets what. Numbers come from Meta's official API (permission instagram_manage_insights)."""
import argparse, json, math, os, random, statistics, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, notify, r2
MEMORY = "state/brain.json"
SETTLED, OLD, HALF = timedelta(days=2), timedelta(days=90), 30             # insights can be two days late; after 30 days a Reel counts half
ENOUGH = 5                                                                 # Reels before a choice counts
METRICS = "views,reach,shares,saved,ig_reels_avg_watch_time"
CI = bool(os.environ.get("GITHUB_ACTIONS"))

def when(t): return datetime.fromisoformat(t.replace("Z", "+00:00"))
def bucket(v, edges, names): return names[sum(v >= e for e in edges)]

def arms(reel):
    """{what was chosen: the choice} of one Reel."""
    f = reel.get("features") or {}; out = {"kind": f.get("kind"), "slot": reel.get("slot"), "song": f.get("song")}
    if f.get("length"): out["length"] = bucket(f["length"], (12, 16, 20), ("under 12 s", "12-16 s", "16-20 s", "over 20 s"))
    if f.get("first_cut"): out["first cut"] = bucket(f["first_cut"], (1.2, 2.3), ("under 1.2 s", "1.2-2.3 s", "over 2.3 s"))
    return {k: str(v) for k, v in out.items() if v}

def reward(m, length, middle):
    """0 to 1 for one Reel's numbers. middle: the account's middle view count."""
    reach = max(1, m.get("reach") or m.get("views") or 0); part = lambda v, good: min(1.0, max(0.0, v / good))
    watched = part((m.get("ig_reels_avg_watch_time") or 0) / 1000 / max(1.0, length or 15), 1.0); views = part(math.log1p(m.get("views") or 0), 2 * math.log1p(max(1, middle)))
    return round(.45 * watched + .35 * part((m.get("shares") or 0) / reach, .02) + .10 * part((m.get("saved") or 0) / reach, .02) + .10 * views, 4)

def insights(media, token):
    """{metric: value} of one Reel, or None when Meta has none yet."""
    got = {}
    for q in insta.graph(f"{media}/insights?metric={METRICS}", token).get("data", []):
        v = (q.get("values") or [{}])[0].get("value", (q.get("total_value") or {}).get("value"))
        if isinstance(v, (int, float)): got[q["name"]] = v
    return got or None

def learn(reels, now):
    """{account: {what: {choice: [good, bad, Reels]}}} from every Reel with numbers. Worked out afresh each week, so a Reel is never counted twice."""
    out = {}
    for c in {r["channel"] for r in reels}:
        R = [r for r in reels if r["channel"] == c]; middle = statistics.median([r["numbers"].get("views") or 0 for r in R]); A = out.setdefault(c, {})
        for r in R:
            w = .5 ** ((now - when(r["posted"])).total_seconds() / 86400 / HALF); y = reward(r["numbers"], (r.get("features") or {}).get("length"), middle)
            for what, choice in arms(r).items(): q = A.setdefault(what, {}).setdefault(choice, [0.0, 0.0, 0]); q[0] += w * y; q[1] += w * (1 - y); q[2] += 1
    return out

def choose(memory, channel, what, options, rng=random):
    """The next choice for one account, by Thompson sampling. A choice nobody tried yet is drawn from "could be anything", so it gets its turn."""
    known = memory.get("arms", {}).get(channel, {}).get(what, {}); draw = lambda o: rng.betavariate(1 + known.get(o, (0, 0, 0))[0], 1 + known.get(o, (0, 0, 0))[1]); return max(options, key=draw)

def advice(learned):
    """Lines for the owner: only choices with enough Reels, and only where there is something to compare."""
    out = []
    for c in sorted(learned):
        for what, A in learned[c].items():
            sure = {k: g / max(1e-9, g + b) for k, (g, b, n) in A.items() if n >= ENOUGH}
            if len(sure) < 2: continue
            best, worst = max(sure, key=sure.get), min(sure, key=sure.get)
            if sure[best] - sure[worst] >= .05: out.append(f"{c.removeprefix('channel_')}, {what}: {best} does best ({sure[best] * 100:.0f}/100, {A[best][2]} Reels), {worst} worst ({sure[worst] * 100:.0f}/100)")
    return out

def gather(now):
    """Every posted Reel with its numbers. Reels too new, too old or without an account login are left out."""
    accounts = insta.accounts(); out = []; refused = 0
    for key, _, _ in r2.listing("posted/"):
        c = key.split("/")[1]; r = r2.get_json(key)
        if not r or not accounts.get(c) or not SETTLED <= now - when(r["posted"]) <= OLD: continue
        try: numbers = insights(r["media"], accounts[c]["token"])
        except RuntimeError: refused += 1; continue                         # removed since, or the permission is missing
        if numbers: out.append({**r, "channel": c, "numbers": numbers})
    return out, refused

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--dry-run", action="store_true"); a = ap.parse_args(); now = datetime.now(timezone.utc)
    if not r2.ready() or not insta.accounts(): print("Nothing to learn from yet: the vault or the Instagram logins are not set up."); return 0
    reels, refused = gather(now)
    if not reels: print("No Reel has numbers yet (they need two days)." + (f" {refused} could not be read: is instagram_manage_insights allowed?" if refused else "")); return 0
    learned = learn(reels, now); L = advice(learned) or [f"Nothing is clear yet: a choice needs {ENOUGH} Reels."]
    text = f"Weekly look: {len(reels)} Reels" + (f", {refused} could not be read" if refused else "") + "\n" + "\n".join(f"• {x}" for x in L) + "\nOnly advice: nothing was changed."
    print(f"{len(reels)} Reels looked at, {refused} could not be read" if CI else text)
    if not a.dry_run:
        r2.put_json(MEMORY, {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "reels": len(reels), "arms": learned})
        if notify.ready(): notify.message(text)
    return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
