"""Where a talking clip may start and end: before a speaker begins, and a breath or two after the last line.
words: [{"s", "e", "w"}] on the clock of the cut. Everything here leaves the time alone when nobody is speaking."""
import numpy as np
import mixer

PAUSE = .45                 # a gap this long ends a phrase
MIN_HOLD = 1.5              # quiet wanted after the last line
MOST = 6.0                  # how far past the planned end it looks for that quiet

def phrases(words):
    """[(start, end)] of what is said in one breath: split at pauses and full stops."""
    out = []
    for w in sorted(words, key=lambda w: w["s"]):
        stop = w["w"].rstrip()[-1:] in (".", "?", "!")
        if out and not out[-1][2] and w["s"] - out[-1][1] < PAUSE: out[-1][1] = max(out[-1][1], w["e"]); out[-1][2] = stop
        else: out.append([w["s"], w["e"], stop])
    return [(a, b) for a, b, _ in out]

def clear(words, t):
    """t, moved back to the start of the word it would cut."""
    for w in sorted(words, key=lambda w: -w["s"]):
        if w["s"] + .03 < t < w["e"] - .03: t = w["s"] - .05
    return t

def end_after(words, end, hold, limit):
    """The end of the line being said at `end`, then `hold` seconds (at least 1.5) of what follows it. When somebody else starts
    talking sooner, their line is heard out too; when the talk never stops, the clip ends at its longest breath."""
    P = phrases(words); said = [i for i, (a, _) in enumerate(P) if a < end - .05]
    if not said: return min(end, limit)
    i = said[-1]; last = P[i][1]; best = None; held = last + MIN_HOLD        # a breath counts first if the line has had its 1.5 s by then
    if last > end + MOST:                                     # a line that runs on and on: stop at its longest breath near the planned end
        ws = sorted(words, key=lambda w: w["s"]); gaps = [(b["s"] - a["e"], a["e"] + min(.2, max(0.0, b["s"] - a["e"]) / 2)) for a, b in zip(ws, ws[1:]) if end - .05 <= a["e"] <= end + MOST]
        return clear(words, min(max(gaps, key=lambda g: (g[1] >= end + MIN_HOLD, g[0]))[1] if gaps else end + MIN_HOLD, limit))
    while True:
        after = P[i + 1][0] if i + 1 < len(P) else float("inf"); gap = after - last
        if gap >= MIN_HOLD + .1: t = min(last + max(MIN_HOLD, hold), after - .1, max(end + 5.5, last + MIN_HOLD)); break
        here = last + max(0.0, gap - .08); rank = (here >= held, gap)
        if best is None or rank > best[0]: best = (rank, here)
        if i + 1 >= len(P) or P[i + 1][1] > min(limit, end + MOST): t = best[1]; break
        i += 1; last = P[i][1]
    return clear(words, min(t, limit))

def quietest(source, a, b):
    """The quietest moment of the sound between a and b (seconds of the file)."""
    x = mixer.read(source, a, b - a); k = int(.02 * mixer.SR)
    if len(x) < 2 * k: return b
    level = [np.abs(x[i:i + k]).mean() for i in range(0, len(x) - k, k)]
    return a + (int(np.argmin(level)) + .5) * .02

def start_before(words, start, earliest, source=None, offset=0.0):
    """A start inside somebody's line moves back to just before it (2 s at most, else on to the next line)."""
    P = phrases(words); inside = next(((a, b) for a, b in P if a + .03 < start < b - .03), None)
    if not inside: return start
    a = inside[0]
    if start - a > 2.0:                                       # a long line: begin at the latest breath inside it that is close by
        a = next((w["s"] for w, b4 in reversed(list(zip(words[1:], words))) if start - 2.0 <= w["s"] <= start and w["s"] - b4["e"] > .15), None)
        if a is None: return clear(words, start)
    lo = max([earliest, a - .3] + [w["e"] for w in words if w["e"] <= a + .01]); hi = max(lo, a - .03)
    if source is not None and hi - lo > .04: return round(max(earliest, quietest(source, lo - offset, hi - offset) + offset), 3)
    return round(max(earliest, hi), 3)
