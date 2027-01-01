"""What kind of story a streamer clip tells, and how much of it is shown (user, 2027-01-01, after a clip of a New Year celebration that lasted 9 s and ended on a skull).
  DARK   humiliation_revenge, instant_karma, chaos_fail: told in three acts (tools/acts.py) with the paler opening, the white flash, the bass and the skull at the end
  WARM   emotional_celebration, wholesome, hype_speech: none of that. Warm natural colours, a soft cinematic song, no flash, no shake, no bass hit, and the end dissolves into the opening
  FLEX   epic_flex: three acts as well, a tense bed instead of the sad one, and a green AURA counter that runs up instead of the skull (user, 2027-01-02)
  ROAST  savage_roast: neither. Its usual colours and captions, a hard song, no skull, no flash at the end (user, 2027-01-01, later the same evening)
The vision model names the type in the same answer in which it judges the footage (visual_director.judge); it travels in the plan as "story_arc_type". A clip without a type gets no skull either.
Length: 20 to 40 s, from what led up to the moment (story_setup_start) to the end of the whole reaction (story_payoff_end). Less is a fragment and no clip.
The edit list (user, 2027-01-01): in the same answer the model gives two to six pieces (segments) of that stretch, a setup, short beats and the climax with its reaction. script() gives it the talk with times and silences, segments() reads the list, cut() puts every cut on the edge of a sentence. Pieces stay in the order in which they happened: in another order people would seem to answer something they were never asked."""
import re

DARK = ("humiliation_revenge", "instant_karma", "chaos_fail"); FLEX = ("epic_flex",); ROAST = ("savage_roast",); WARM = ("emotional_celebration", "wholesome", "hype_speech"); TYPES = (*DARK, *FLEX, *ROAST, *WARM)
LEAST, MOST, WANT = 20.0, 40.0, 26.0                                        # seconds; WANT: what a story that came out too short is opened up to
BACK, ON = 32.0, 20.0                                                       # how much is fetched and looked at before and after the place
DULL, BREATH = 4.0, .7                                                      # a pause longer than this in which nobody talks and nothing is loud is shortened to a breath on each side

QUESTION = ("story_arc_type: which one of these tells best what this moment is: humiliation_revenge (somebody is looked down on or embarrassed and answers), instant_karma (somebody gets what he asked for at once), chaos_fail (something goes wrong, a fall, a fail, a mess, a fright), savage_roast (somebody is roasted or loses an argument), epic_flex (somebody shows real skill, status or wealth and everybody around is stunned: the cold, cool kind of triumph, no tears, no fail and nobody made small), "
            "emotional_celebration (somebody celebrates something big: a success, New Year, a dream that came true), wholesome (kindness, a gift, fans, friends, family), hype_speech (somebody speaks from the heart or fires people up). Look at the faces and the mood, not at how loud it is: screaming for joy is a celebration and no chaos. For the last three also give warm_line, 4 to 7 words in lowercase for the first four seconds: what makes this moment big, amazed or moved, true to the frames and the words, never mocking, no \"bro\", no skull; \"\" for the other types. "
            "For every line: check the deed in it against the frames and the words that are said, and never name one that neither of them shows (nobody jumped, fell, hit or stole unless it is seen). ")
SAMPLE = ', "story_arc_type": "", "warm_line": ""'
ROLES = ("setup", "hardcut_beat", "climax_linger"); MANY = 6; BEAT = (1.2, 3.5); LINGER = (2.0, 3.0); SHORT = .6; NEAR = (1.12, 1.22); MOST_NEAR = 3; LOOK = 4.0      # NEAR: how close a closer look goes, LOOK: how long it lasts at most on the climax; pieces at most; seconds of a beat; quiet seconds after the last word; a gap smaller than this is not worth a cut
EDL = ("segments: the edit list, two to six tight pieces of this stretch in the order in which they happen, never overlapping, together 20 to 40 seconds; what lies between two pieces is thrown away, so leave out dead air, repetition and waiting, and nothing a viewer needs in order to follow. Take the times from the frame labels and from the transcript. "
       "role setup: the true beginning of the story, from the start of a sentence, as long as it needs; the first piece, and setup_start is its start. role hardcut_beat: 1.2 to 3.5 seconds of a strong reaction or action that raises the tension. role climax_linger: the last piece, with climax_sec in it: the payoff, the punchline or the confession, and then 2 to 3 seconds of the reaction after the last word; end_sec is its end. "
       "Never leave out the thing the story is about (what he looks at, what he talks about, what he reacts to), and never end on credits, a title card or a black picture. Never leave out words in such a way that somebody seems to say or to answer something he did not. zoom_scale: 1.0 for the normal view; 1.12 to 1.22 on at most three pieces whose face, hand or object deserves a closer look (the punchline, the reaction, the thing somebody reacts to). focus_x and focus_y: where the middle of that face or thing lies in the picture of that moment, from 0.0 (left, top) to 1.0 (right, bottom) of one single frame of the grid, not of the whole grid; 0.5 and 0.42 when the piece has no closer look. ")
EDL_SAMPLE = ', "segments": [{"start_sec": "00:00.0", "end_sec": "00:00.0", "role": "", "zoom_scale": 1.0, "focus_x": 0.5, "focus_y": 0.42}]'

def arc(plan): t = (plan or {}).get("story_arc_type"); return t if t in TYPES else None
def dark(plan): return arc(plan) in DARK
def flex(plan): return arc(plan) in FLEX
def warm(plan): return arc(plan) in WARM
def read(got): t = re.sub(r"[^a-z]+", "_", str((got or {}).get("story_arc_type") or "").lower()).strip("_"); return t if t in TYPES else None
def music(kind):
    """The name under which vibe_matcher.ALLOWED keeps the songs of this story, or None: the song and the end are bound to the type and nothing else."""
    return "stream_warm" if kind in WARM else "stream_dark" if kind in DARK else "stream_flex" if kind in FLEX else "stream_roast" if kind in ROAST else None
def line(text, kind):
    """The line without a skull when the story is a warm one."""
    return " ".join(re.sub("[\U0001F480\u2620\uFE0F]", "", str(text or "")).split()) if kind in WARM else text

def soft_line(got):
    """The line of a warm story, or None: it may not mock."""
    import hook_lab
    t = hook_lab.good_line(line(got.get("warm_line"), WARM[0])) if isinstance(got, dict) and read(got) in WARM else None
    return t if t and not re.search(r"(?i)\bbro\b|really th(?:inks|ought)|clown|delusional|embarrass|humiliat|confidence left", t) else None

def still(f, a, b, step=.5):
    """Where the live picture ends between a and b: credits, a title card or a black screen that stands still to the end. b when there is none. A camera's picture always moves a little, a card does not."""
    import subprocess, numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, a):.2f}", "-t", f"{max(1, b - a):.2f}", "-i", str(f), "-an", "-vf", f"fps={1 / step:g},scale=160:90,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    F = np.frombuffer(raw[:len(raw) // 14400 * 14400], np.uint8).reshape(-1, 90, 160).astype(np.int16); n = len(F)
    while n > 1 and float(np.abs(F[n - 1] - F[n - 2]).mean()) < .25: n -= 1
    return b if len(F) - n < 2 else round(a + (n - 1) * step - .6, 2)

def extent(lo, hi):
    """How the model chooses the length of a streamer's story."""
    return (f"The clip is put together from the segments between setup_start and end_sec and nothing else is shown; complete and payoff are about them only. It tells a whole story of {lo:.0f} to {hi:.0f} seconds, best 25 to 35: a fragment out of the middle is useless. "
            "setup_start is the story_setup_start: go back to what led up to the moment, to the first thing somebody has to see or hear in order to understand why it matters, and begin there with something already happening. end_sec is the story_payoff_end: the peak has passed and the whole reaction to it, of the person and of the people around, has been seen. Setup, then the turn, then the payoff. Leave out only what belongs to another subject. ")

def bounds(start, end, climax, W, lo, hi):
    """(start, end) of at least LEAST seconds, or None when the footage has no room. Too short: more of what led up to it first, from the start of a sentence, then more of what follows. W: words on the same clock; lo, hi: the footage."""
    import story_gate
    a, b = max(lo, min(start, climax - 4)), min(hi, max(end, climax + 3))
    if b - a < LEAST:
        S = [max(lo, u["s"] - story_gate.PRE) for u in story_gate.units([w for w in W if lo <= w["s"] < a]) if u["first"]]; near = [s for s in S if WANT - 3 <= b - s <= MOST]; a = max(near) if near else max(lo, b - WANT)
    if b - a < LEAST: b = min(hi, a + WANT)
    return (round(a, 2), round(b, 2)) if b - a >= LEAST - .05 else None

def script(W, L, a, b, most=6000):
    """What is said between a and b, a sentence a line with its times, and the silences. W, a, b: on the clock of the file; L: story_gate.energy."""
    import cut_points, visual_director as eye
    x = cut_points.smooth(L); out = []; at = a; mark = lambda s, e, t: f"[{eye.clock(max(0, s))}-{eye.clock(max(0, e))}] {t}"
    for s, e, t in [*cut_points.sentences([w for w in W if w["e"] > a and w["s"] < b]), (b, b, "")]:
        if s - at >= 1: z = x[max(0, int(at * 10)):max(0, int(s * 10))]; out.append(mark(at, s, f"[SILENCE {s - at:.1f}s" + (", but something loud: a scream, a laugh or a crowd]" if len(z) and float(z.max()) > 6 else "]")))
        if t: out.append(mark(s, e, t[:300]))
        at = max(at, e)
    return "\n".join(out)[:most]

def near(g):
    """{"zoom": [scale, x, y]} of a piece with a closer look, or {}. Odd numbers give none."""
    try: z, x, y = (float(g[k]) for k in ("zoom_scale", "focus_x", "focus_y"))
    except (KeyError, TypeError, ValueError): return {}
    return {"zoom": [round(min(NEAR[1], z), 3), round(x, 3), round(y, 3)]} if 1.05 <= z <= 2 and 0 <= x <= 1 and 0 <= y <= 1 else {}

def focal(S, parts, climax, off, kind=None):
    """[{"start", "end", "scale", "x", "y", "cut"}] on the clock of the stream: the closer looks of the edit list that are really in the cut. A beat is near from its cut to its end, the last piece from the climax on, LOOK seconds at most. cut: it starts on a hard cut, so the camera is there at once. Warm stories go no nearer than NEAR[0]."""
    out = []
    for i, q in enumerate(S or []):
        if not q.get("zoom") or i == 0 and q["end"] - q["start"] > BEAT[1]: continue
        last = q["role"] == "climax_linger"; a, b = (max(q["start"], climax - off - .1), min(q["end"], climax - off + LOOK)) if last else (q["start"], min(q["end"], q["start"] + BEAT[1])); a, b = a + off, b + off
        p = next((p for p in parts if p[0] < b - .4 and p[1] > a + .4), None)
        if not p: continue
        x, y = max(a, p[0]), min(b, p[1]); z = q["zoom"]
        if y - x >= .5: out.append({"start": round(x, 2), "end": round(y, 2), "scale": min(z[0], NEAR[0]) if kind in WARM else z[0], "x": z[1], "y": z[2], "cut": x - p[0] < .05 and p is not parts[0]})
    return sorted(sorted(out, key=lambda f: -f["scale"])[:MOST_NEAR], key=lambda f: f["start"])

def segments(got, start, end):
    """The edit list of one answer: [{"start", "end", "role", "zoom"}] in the order of time, or None when it cannot be used. Seconds of the file."""
    import visual_director as eye
    out = []; G = got.get("segments") if isinstance(got, dict) else None
    for g in G if isinstance(G, list) else []:
        if not isinstance(g, dict): return None
        s, e = eye.seconds(g.get("start_sec")), eye.seconds(g.get("end_sec"))
        if s is None or e is None or g.get("role") not in ROLES: return None
        s, e = max(start, s), min(end, e)
        if e - s > .3: out.append({"start": round(s, 2), "end": round(e, 2), "role": g["role"], **near(g)})
    out.sort(key=lambda q: q["start"])
    if not 2 <= len(out) <= MANY or out[0]["role"] != "setup" or out[-1]["role"] != "climax_linger" or any(q["role"] == "climax_linger" for q in out[:-1]): return None
    return out if all(p["end"] <= q["start"] + .3 for p, q in zip(out, out[1:])) else None

def gaps(S, W, a, b, climax):
    """[(from, to)] of what the edit list leaves out between a and b, every edge moved to the edge of a sentence; nothing within two seconds of the climax."""
    import cut_points, story_gate
    T = cut_points.sentences(W); out = []; P = [dict(q) for q in S or []]
    for i, q in enumerate(P):
        if q["role"] == "hardcut_beat": q["end"] = min(max(q["end"], q["start"] + BEAT[0]), q["start"] + BEAT[1], P[i + 1]["start"] if i + 1 < len(P) else 1e9)
    for p, q in zip(P, P[1:]):
        u, v = max(a + .5, p["end"]), min(b - .5, q["start"])
        u = next((e + .15 for s, e, _ in T if s < u - .03 and u < e + .15), u); v = next((s - story_gate.PRE for s, e, _ in T if s - story_gate.PRE < v < e), v)
        if v - u >= SHORT and not (u < climax + 2 and v > climax - 1): out.append((round(u, 2), round(v, 2)))
    return out

def linger(b, W, L, climax, hi):
    """The end with 2 to 3 s of reaction after the last word. Somebody who talks on within these two seconds is let finish, twice at most; a scream is never cut off."""
    import cut_points
    T = cut_points.sentences(W); x = cut_points.smooth(L); last = max((e for s, e, _ in T if s < b - .05), default=None)
    if last is None: return b
    for _ in range(2):
        more = next((e for s, e, _ in T if last < s < last + LINGER[0]), None)
        if more is None or more + LINGER[0] > hi: break
        last = more
    top = min(next((s - .1 for s, _, _ in T if s > last), hi), hi); most = max(last + LINGER[1], climax + LINGER[1]); i = int(most * 10)
    if b > most and not (i < len(x) and x[i] > 6): b = most
    return round(max(min(max(b, last + LINGER[0]), top), min(last + .2, hi)), 2)

def cut(S, W, a, b, climax):
    """[[start, end]] after the edit list, or None when it does not give 20 to 40 s. Too short: the smallest gaps are filled again."""
    G = sorted(gaps(S, W, a, b, climax), key=lambda g: g[0] - g[1]); size = lambda: b - a - sum(v - u for u, v in G)
    while G and size() < LEAST: G.pop()
    if not S or not LEAST - .05 <= size() <= MOST + .05: return None
    out = [[a, b]]
    for u, v in sorted(G): out[-1:] = [[out[-1][0], u], [v, out[-1][1]]]
    return out

def parts(a, b, W, L, climax, off=0.0):
    """[[start, end]] of the clip: one piece, only long pauses in which nobody talks and nothing is loud are shortened, and never so far that it gets shorter than LEAST. L: story_gate.energy of the file, ten values a second; off: the file's start on this clock."""
    import cut_points
    x = cut_points.smooth(L); said = sorted((w["s"], w["e"]) for w in W if w["e"] > a and w["s"] < b); cuts = []; at = a
    for s, e in [*said, (b, b)]:
        u, v = at + BREATH, s - BREATH
        if s - at > DULL and not u - 2 < climax < v + 2:
            loud = x[max(0, int((u - off) * 10)):max(0, int((v - off) * 10))]
            if len(loud) and float(loud.max()) < 2: cuts.append((u, v))
        at = max(at, e)
    out = [[a, b]]
    for u, v in cuts:
        if sum(q - p for p, q in out) - (v - u) < LEAST: continue
        out[-1:] = [[out[-1][0], round(u, 2)], [round(v, 2), out[-1][1]]]
    return out
