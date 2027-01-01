"""Turns a plan into a finished 9:16 clip.
   python tools/make_clip.py plans/clip.json [--preview SECONDS] [--mode ranking]
The plan format is described in PLAN_FORMAT.md."""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
import cv2, numpy as np
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import caps, look, mixer, onscreen, speech as talk, story_gate, style
import hud as overlays
import acts, branding, cover_maker, hook_lab, promo, routing, series, signatures, story_arc
import beat_physics, extras, hook_optimizer, notify, split_hook, sponsor
from common import CAS, FLASH, FONTS, LOOP, POP, SWS, hear, master, payoff_first, rate, tags
from caps import key
from global_twin import phrases, split
from look import U, W, H

ROOT = Path(__file__).resolve().parent.parent; SR = mixer.SR
DENOISE, SHARP = "hqdn3d=1.2:1.2:5:5", CAS          # light denoise, then sharpen; on the footage only, never on text
WARM = "colortemperature=temperature=5700:mix=0.4:pl=0.4,vibrance=intensity=0.15"      # a warm story (tools/story_arc.py; user, 2027-01-01): its natural colours, a touch warmer, instead of POP
SOFT = 20                                                                  # pictures in which it dissolves into its opening
CUT_SOUND = {"flash": "camera_flash_snap", "glitch": "glitch", "white": "sub_bass_impact"}      # a moving cut is silent: no whoosh anywhere (user, 2027-01-02)
EMO = look.EMO
def run(c, **k): return subprocess.run(c, check=True, capture_output=True, **k).stdout
def path(p): p = Path(p); return p if p.is_absolute() else ROOT / p

def probe(src):
    s = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(src)]))["streams"][0]
    n, d = map(int, s["r_frame_rate"].split("/")); return s["width"], s["height"], n / d

def frames(src, start, n, fps, w, h, pre="", post="", speed=1.0, smooth=False, late=False):
    """late: the footage has fewer pictures than fps, so they are repeated at the end, after the work on each one is done."""
    clock = f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:vsbmc=1" if smooth else f"fps={fps}"; late = late and not smooth          # smooth: invent the missing in-between pictures of slow motion
    vf = ",".join(q for q in ((f"setpts=(PTS-STARTPTS)/{speed}" if abs(speed - 1) > .001 else ""), *((pre, clock) if smooth else (pre,) if late else (clock, pre)), f"scale={w}:{h}:flags={SWS if pre else 'bilinear'}", post, clock if late else "") if q)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.4f}", "-i", str(src), "-an", "-vf", vf, "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=w * h * 3, cwd=ROOT / "tools"); last = None
    for _ in range(n):
        b = p.stdout.read(w * h * 3)
        if len(b) == w * h * 3: last = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        if last is None: break
        yield last
    p.stdout.close(); p.wait()

def steady_closeup(src, st, dur):
    """Invented in-between pictures (minterpolate) are clean only on a still shot of a near face; on a pan they smear."""
    b = run(["ffmpeg", "-v", "error", "-ss", f"{max(0, st):.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-an", "-vf", "fps=8,scale=480:270", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]); n = len(b) // (480 * 270 * 3)
    if n < 2: return False
    F = np.frombuffer(b[:n * 480 * 270 * 3], np.uint8).reshape(n, 270, 480, 3); move = max(np.abs(F[i].astype(np.int16) - F[i - 1]).mean() for i in range(1, n))
    return move < 9 and max((q[2] for q in look.faces(F[n // 2])), default=0) / 1080 >= .1

def lift(src, st, dur):
    """Dark footage gets brighter before the colour look, normal footage stays as it is."""
    o = run(["ffmpeg", "-v", "error", "-ss", f"{max(0, st):.2f}", "-t", f"{dur:.2f}", "-i", str(src), "-an", "-vf", "fps=1,scale=32:18,format=gray", "-f", "rawvideo", "-"]); m = np.frombuffer(o, np.uint8).mean() / 255 if o else .5
    return f"eq=gamma={min(1.45, np.log(max(m, .05)) / np.log(.27)):.3f}" if m < .2 else ""

def ranking(r):
    """ranking_plan.json -> normal plan plus the leaderboard. Several segments can tell one rank."""
    import slices
    preset = style.load(r.get("preset")); T = {**(preset["render"] if preset else {}), **r.get("tune", {}).get("render", {})}.get("transitions", ["whip", "flash", "vblur", "whip"])
    segs = sorted(slices.expand(r)["segments"], key=lambda s: -s["rank"]); p = {"style": "hype", "music": "auto", "flashes": "auto", **{k: v for k, v in r.items() if k not in ("segments", "hook_title")}, "segments": [], "ranks": []}; n = 0
    for i, s in enumerate(segs):
        new = not i or segs[i - 1]["rank"] != s["rank"]
        if new: p["ranks"].append((i, s["rank"], onscreen.quiet(s["rank_label"]))); n += 1
        q = {**s, "start": s["start_time"], "end": s["end_time"]}
        if new: q["transition"] = s.get("rank_transition", T[(n - 2) % len(T)])
        p["segments"].append(q)
    for i, s in enumerate(segs):                                       # no rank is cut off before its action or punchline ends; "buffer": 0 keeps a hand-checked end
        if i + 1 == len(segs) or segs[i + 1]["rank"] != s["rank"]: p["segments"][i]["linger"] = s.get("buffer", r.get("top_buffer", 2.5) if s["rank"] == 1 else r.get("rank_buffer", 1.8))
    c = next((i for i, s in enumerate(segs) if s.get("climax_time") is not None and s["start_time"] <= s["climax_time"] < s["end_time"]), len(segs) - 1); top = segs[c]; p.setdefault("climax_time", top.get("climax_time", top["start_time"] + .6 * (top["end_time"] - top["start_time"]))); p["climax_seg"] = c; p["header"] = r.get("hook_title"); return p

def whole_words(s, ws):
    """Move a start or end that would cut a spoken word."""
    for a, b in ws:
        if a + .03 < s["start"] < b - .03: s["start"] = a - .05 if s["start"] - a < b - s["start"] or b >= s["end"] else b + .02
        if a + .03 < s["end"] < b - .03: s["end"] = b + .08

def joined(segs, src_of):
    """Which segments run straight on from the one before: the same footage with no gap."""
    return [bool(i) and src_of(x) == src_of(y) and x.get("rank") == y.get("rank") and abs(x["end"] - y["start"]) < .06 for i, (x, y) in enumerate(zip([segs[0], *segs], segs))]

def keep_words(segs, src_of, words_of):
    """whole_words() for every real cut. Where the footage runs on nothing is cut, so that join stays put: moving its two sides apart played the word twice."""
    on = [*joined(segs, src_of), False]
    for i, s in enumerate(segs):
        a, b = s["start"], s["end"]; whole_words(s, words_of(*src_of(s)))
        if on[i]: s["start"] = a
        if on[i + 1]: s["end"] = b
    for x, y in zip(segs, segs[1:]):                                       # a real cut must not go back over what was already said
        if src_of(x) == src_of(y) and x.get("rank") == y.get("rank") and x["start"] < y["start"] < x["end"] < y["end"]: y["start"] = x["end"]

def slide(b4, q, side, new, ok):
    """Puts the cut between two pieces on a beat. Where the footage runs on, both sides move together, so nothing is heard twice or lost. True when it moved."""
    if b4["kind"] == q["kind"] == "main" and b4["src"] == q["src"] and abs(b4["b"] - q["a"]) < .02:
        if new - b4["a"] <= .3 or q["b"] - new <= .3: return False
        b4["b"] = q["a"] = new; return True
    c = q if side == "a" else b4
    if not ok(c, side, new): return False
    c[side] = new; return True

def transcript(src):
    f = ROOT / f"work/{src.stem}.json"; return [w for q in json.loads(f.read_text(encoding="utf-8"))["segments"] for w in q["words"] if w["w"]] if f.exists() else []

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("plan"); ap.add_argument("--seconds", type=float, help="only the first seconds, for a quick look"); ap.add_argument("--preview", action="store_true", help="also save a small 480p copy"); ap.add_argument("--cloud-quality", action="store_true", help="stronger clean-up; always on in GitHub Actions"); ap.add_argument("--mode", choices=["clip", "ranking"], default="clip"); ap.add_argument("--no-qa", action="store_true"); ap.add_argument("--style", choices=["hype", "wasted_meme", "kdrama_velocity", *style.START], help="override the style in the plan"); a = ap.parse_args(); t0 = time.time()
    cloud = a.cloud_quality or bool(os.environ.get("GITHUB_ACTIONS")); denoise, crisp = ("hqdn3d=1.8:1.8:6:6", SHARP) if cloud else (DENOISE, SHARP)
    raw = json.loads(path(a.plan).read_text(encoding="utf-8")); name = path(a.plan).stem
    if a.style: raw.update({"preset": a.style} if a.style in style.START else {"style": a.style})
    if raw.get("style") == "wasted_trilogy" and not raw.get("allow_trilogy"): sys.exit('wasted_trilogy is off: one meme per video ("style": "wasted_meme").')
    raw = routing.route(raw)                                                # Lumacue and NEARR: the NO MERCY layout, whatever the plan says (user, 2026-12-31)
    if why := branding.wrong_channel(raw): sys.exit("Not rendered: " + why + ".")
    if raw.get("style") == routing.WIDE: import landscape; landscape.render(raw); return
    if raw.get("style") == "kdrama_velocity":
        import kdrama; out = kdrama.render(raw, name, t0, a.preview)
        if not a.no_qa: import qa_check; qa_check.check(out)
        return
    if raw.get("style") in ("wasted_meme", "wasted_trilogy"):
        import meme; out = (meme.trilogy if raw["style"] == "wasted_trilogy" else meme.render)(raw, name, lambda f: transcript(path(f)), t0, a.preview)
        if not a.no_qa: import qa_check; qa_check.check(out)
        return
    p = ranking(raw) if a.mode == "ranking" or "rank" in raw["segments"][0] else raw; info = {}
    preset = style.load(p.get("preset")); R = {**(preset["render"] if preset else {}), **p.get("tune", {}).get("render", {})}; hyped = p.get("style") == "hype" or bool(preset)

    # ---- pieces: every stretch of source footage, in order
    talky = p.get("preset") in ("streamer_hype", "football_aura")           # these styles always have kinetic captions, whatever the plan says
    def src_of(s):
        f = path(s.get("source") or p["source"])
        if talky and not (ROOT / f"work/{f.stem}.json").exists(): hear(f)
        info.setdefault(f, (probe(f), transcript(f))); return f, s.get("offset", p.get("offset", 0) if not s.get("source") else 0)
    P = []; sf = info; first = src_of(p["segments"][0])[0]; fps = rate(info[first][0][2]); frames_of = lambda q: max(1, int(round((q["b"] - q["a"]) / q["speed"] * fps)))
    def piece(kind, seg, s, x, y, speed=1.0, trans=None): f, o = src_of(s); P.append({"kind": kind, "seg": seg, "src": f, "offset": o, "a": x, "b": y, "speed": speed, "trans": trans, "focus": s.get("focus", "auto"), "bias": s.get("face_bias"), "tension": s.get("tension", p.get("tension", .5)), "fps": fps, "mute": s.get("mute", False), "see": s.get("see"), "smooth": s.get("smooth", False)})
    for s in p["segments"]: src_of(s)
    p, story = story_gate.enforce(p, src_of, lambda f: info[f][1], R.get("hold_speed", 1.0))
    keep_words(p["segments"], src_of, lambda f, o: [(w["s"] + o, w["e"] + o) for w in info[f][1]])
    if p.get("gate") != "off" and not p.get("montage"):                # a montage was cut on the edges of phrases already (tools/montage.py); talk: start before the line, end after it ("gate": "off" is for music edits)
        said = lambda f, o: [{**w, "s": w["s"] + o, "e": w["e"] + o} for w in info[f][1]]
        for i, s in enumerate(p["segments"]):
            f, o = src_of(s); first = not i or p["segments"][i - 1].get("rank") != s.get("rank"); last = i + 1 == len(p["segments"]) or p["segments"][i + 1].get("rank") != s.get("rank")
            if first: s["start"] = talk.start_before(said(f, o), s["start"], o, f, o)
            elif src_of(p["segments"][i - 1]) == (f, o) and s["start"] - (b4 := p["segments"][i - 1]["end"]) > .06: s["start"] = max(b4, talk.start_before(said(f, o), s["start"], b4))      # after a cut inside the clip: from the start of the sentence, if there is room
            if last and s.get("linger", 2.0):                              # "buffer": 0 on a segment keeps an end checked on frames
                length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout)
                planned, top = s["end"], p.get("climax_time"); s["end"] = talk.end_after(said(f, o), planned, s.get("linger", 2.0), o + length - .05)
                if top is not None and s["start"] <= top < planned: s["end"] = max(s["end"], min(planned, top + 2.5))      # something that happens in silence after the last word is not cut away
        def spoken(g):
            W = []
            for f, o in sorted({src_of(s) for s in g}, key=lambda q: q[1]): W += [w for w in said(f, o) if not W or w["s"] > W[-1]["s"] + .02]
            return W
        story_gate.recheck(story, p["segments"], spoken)
    if p.get("montage"): story = [{**r, "ok": not (w_ := [x for x in r.get("why") or [] if "inside a word" in x]), "why": w_} for r in story]      # its pieces are phrases, not whole sentences
    climax = p.get("climax_time"); cs = p.get("climax_seg", next((i for i, s in enumerate(p["segments"]) if climax is not None and s["start"] <= climax < s["end"]), None)); cold = p.get("hook_cold_open")
    if cold:
        s = p["segments"][cs or 0]; st = cold.get("start", (climax if climax is not None else s["end"]) - 1.1); piece("cold", -1, s, st, st + cold.get("dur", 1.5)); piece("freeze", -1, s, st, st + cold.get("freeze", .4))
    warm = story_arc.warm(p) and onscreen.streamer(p) and a.mode != "ranking"      # a celebration, something kind, a speech (tools/story_arc.py; user, 2027-01-01): no flash, no shake, no bass, no skull; it dissolves into its opening
    three = onscreen.three_acts(p) and a.mode != "ranking"                   # a streamer or IRL clip told in three acts (tools/acts.py; user, 2027-01-01): it begins with its setup, without a flash of the climax
    ahead = None                                                           # Doomroast (user, 2026-12-31): the action of the climax for 0.75 s, a white flash of two frames, then the video from its start
    if not cold and climax is not None and cs is not None and branding.channel_of(p) == "channel_doomroast" and not (p.get("ranks") or p.get("four_acts") or p.get("variant") or three or story_arc.arc(p)) and p.get("flash_first", True):
        s = p["segments"][cs]; f, o = src_of(s); ahead = payoff_first(climax, p["segments"][0]["start"] if src_of(p["segments"][0]) == (f, o) else climax - 99, sum(q["end"] - q["start"] for q in p["segments"]), [(w["s"] + o, w["e"] + o) for w in info[f][1]])
        if ahead is not None and ahead + FLASH <= s["end"]: piece("ahead", -1, {**s, "mute": True, "see": None, "smooth": False}, ahead, ahead + FLASH)
        else: ahead = None
    if three and climax is not None and cs is not None and not any(q.get("speed_ramp") for q in (p, *p["segments"])):      # the payoff runs at 0.6x for a moment in which nobody speaks (user, 2027-01-02)
        f, o = src_of(p["segments"][cs]); ramp = acts.slow(climax, p["segments"][cs]["end"], [(w["s"] + o, w["e"] + o) for w in info[f][1]])
        if ramp: p["segments"][cs]["speed_ramp"] = [ramp]
    for i, s in enumerate(p["segments"]):
        x = s["start"]; tr = s.get("transition", "zoom") if i else ("flash" if cold else "white" if ahead is not None else None)
        for r in sorted(s.get("speed_ramp", p.get("speed_ramp", [])), key=lambda r: r["start"]):
            u, v = max(x, r["start"]), min(s["end"], r["end"])
            if v - u < .15: continue
            if u - x > .05: piece("main", i, s, x, u, 1.0, tr); tr = None
            piece("main", i, s, u, v, float(np.clip(r["speed"], .5, 2)), tr); tr = None; x = v
        if s["end"] - x > .05: piece("main", i, s, x, s["end"], 1.0, tr)
    def layout():
        t = 0
        for q in P: q["n"] = frames_of(q); q["at"] = t / fps; t += q["n"]
        return t / fps
    def to_out(t, seg=None):
        for q in P:
            if q["kind"] == "main" and (seg is None or q["seg"] == seg) and q["a"] - .02 <= t < q["b"]: return q["at"] + max(0, t - q["a"]) / q["speed"]
    more = p.get("extras") or {}                                            # what the one answer about the footage brought along (tools/extras.py)
    total = layout(); D = None; pin, pin_seg, pins = climax, cs, []           # pin: the moment of the footage on which the song's drop lands
    def heard():
        W = []
        for k, q in enumerate(P):
            if q["kind"] != "main": continue
            for w in info[q["src"]][1]:
                s, e = w["s"] + q["offset"], w["e"] + q["offset"]
                if q["a"] <= (s + e) / 2 < q["b"]: W.append({**w, "piece": k, "s": q["at"] + max(0, s - q["a"]) / q["speed"], "e": q["at"] + (e - q["a"]) / q["speed"]})
        return W
    def pinned():
        """Where the drop lands on the clip's clock. A cut that moved onto a beat may have gone a little past the turn: then the turn is that cut."""
        x = to_out(pin, pin_seg) if pin is not None else None
        return x if x is not None or not D else min((e for q in P if q["kind"] == "main" and q["seg"] == pin_seg for e in (q["at"], q["at"] + q["n"] / fps)), key=lambda e: abs(e - D["turn"]))
    def source(t):
        """The footage at second t of the clip: (its second on the clock of the plan, the segment, the piece)."""
        q = next((q for q in P if q["kind"] == "main" and q["at"] <= t < q["at"] + q["n"] / fps), None); return (q["a"] + (t - q["at"]) * q["speed"], q["seg"], q) if q else None
    if three and P:                                                        # it stops on its last word (or on the climax, when that comes later) and stands still there; a story whose end was looked for (story_arc_type) stops where its reaction is over
        W_ = heard(); q = P[-1]; last = max((w["e"] for w in W_ if w["piece"] == len(P) - 1), default=None); stop = [q["a"] + (last - q["at"]) * q["speed"] + .3] if last is not None else []
        if climax is not None and q["a"] <= climax < q["b"]: stop.append(climax + 1.5)
        if stop and not story_arc.arc(p) and q["a"] + 1 < max(stop) < q["b"] - .1: q["b"] = max(stop); total = layout()
        def look_at(times):
            O = []
            for t in times:
                g = source(t)
                if g: O += [(t, x) for x in frames(g[2]["src"], g[0] - g[2]["offset"], 1, 30, 640, 360)]
            return O
        D = acts.direct(p, name, heard(), to_out(climax, cs) if climax is not None else None, total, look_at)
        if D and source(D["turn"]):
            pin, pin_seg = source(D["turn"])[:2]; pins = [(c, *source(c["t"])[:2]) for c in D["cues"] if source(c["t"])]
            if total + acts.hold(p) <= 58: q = P[-1]; piece("stamp", q["seg"], p["segments"][q["seg"]], q["b"], q["b"] + acts.hold(p))
            total = layout()
            if D["cues"] and p.get("hook_banner"): p["title"] = p.get("title") or p["hook_banner"]; p["hook_banner"] = None      # the directions stand there instead: never two texts at once
        else: D = None
    co = to_out(climax, cs) if climax is not None else None; po = pinned(); cut = None if D else p.get("music_cutout"); ct = (cut.get("t", climax) if isinstance(cut, dict) else climax) if cut else None; at_climax = cut and ct == climax

    # ---- music and beat alignment: the drop lands on the climax, and cuts move onto beats
    music = None; snaps = 0; hold = .9
    want = p.get("music"); anchor = (po + (hold if at_climax else 0)) if po is not None else total * .6
    clean = p.get("layout") == routing.LAYOUT
    import vibe_matcher
    if want in (None, "off"): want = "auto"            # no video goes out with its raw sound alone (user, 2026-12-31)
    if want == "auto":
        import mood_matcher, weights
        weights.at(branding.channel_of(p))
        want = mood_matcher.choose(p.get("preset") or "streamer_hype", quiet=False, anchor=anchor, total=total, kind=story_arc.music(story_arc.arc(p)) or p.get("scene") or p.get("preset") or "streamer_hype", vibe=p.get("vibe"))
        if not want: sys.exit("Not rendered: " + vibe_matcher.NO_SONG + ".")      # no song of the right feeling: no video, never a wrong one
    if want:
        music = mixer.pick(anchor, total, want); beat = music[1]
        if p.get("beat_snap", True):
            def ok(q, side, new):                                          # never cut through a word
                ws = info[q["src"]][1]; return not any(w["s"] + q["offset"] + .03 < new < w["e"] + q["offset"] - .03 for w in ws) and .3 < (q["b"] - new if side == "a" else new - q["a"])
            c = next((i for i, q in enumerate(P) if po is not None and q["kind"] == "main" and q["seg"] == pin_seg and q["a"] <= pin < q["b"]), len(P) - 1 if po is None else 0); near = lambda x, g: g[np.abs(g - x).argmin()] - x
            for i in range(c, 0, -1):                                      # before the climax: count back from it
                q = P[i]
                if not q["trans"]: continue
                layout(); po = pinned(); an = po + (hold if at_climax else 0) if po is not None else anchor; d = near(q["at"], mixer.hit_grid(music[0], beat, music[2] + anchor - an, total + 2)); new = q["a"] + d * q["speed"]
                if abs(d) <= .18 and slide(P[i - 1], q, "a", new, ok): snaps += 1
            for i in range(c + 1, len(P)):                                 # after it: stretch or trim the piece before the cut
                q = P[i]; b4 = P[i - 1]
                if not q["trans"]: continue
                layout(); po = pinned(); an = po + (hold if at_climax else 0) if po is not None else anchor; d = near(q["at"], mixer.hit_grid(music[0], beat, music[2] + anchor - an, total + 2)); new = b4["b"] + d * b4["speed"]
                if abs(d) <= .18 and slide(b4, q, "b", new, ok): snaps += 1
        total = layout(); co = to_out(climax, cs) if climax is not None else None; po = pinned(); an = po + (hold if at_climax else 0) if po is not None else anchor; music = (music[0], beat, music[2] + anchor - an)
    still_at = None
    if D:                                                                  # the cuts may have moved a little: the turn and the directions move with them
        D["turn"] = po; still_at = next((q["at"] for q in P if q["kind"] == "stamp"), None)
        for c, t, g in pins: d = (to_out(t, g) if to_out(t, g) is not None else c["t"]) - c["t"]; c["t"], c["end"] = max(.1, c["t"] + d), min(po - .08, c["end"] + d)
    if a.seconds: total = min(total, a.seconds)
    grid = mixer.beat_grid(music[1], music[2], total) if music else None; real = mixer.hit_grid(*music, total) if music else None      # real: the kicks and snares themselves
    def snap(t): return float(real[np.abs(real - t).argmin()]) if t is not None and real is not None and len(real) and p.get("beat_snap", True) and np.abs(real - t).min() <= .18 else t
    def events(k):
        """(clip time, item) for a list given for the whole plan or inside one segment."""
        o = []
        for seg, L in [(None, p.get(k))] + [(i, s.get(k)) for i, s in enumerate(p["segments"])]:
            for q in L if isinstance(L, list) else []:
                x = to_out(q["t"] if isinstance(q, dict) else q, seg)
                if x is not None and x < total: o.append((x, q))
        return sorted(o, key=lambda q: q[0])

    # ---- words on the clip's clock
    work_ = ROOT / "work"; work_.mkdir(exist_ok=True)
    words = []
    for k, q in enumerate(P):
        if q["kind"] in ("freeze", "ahead", "stamp"): continue
        for w in info[q["src"]][1]:
            s, e = w["s"] + q["offset"], w["e"] + q["offset"]
            if q["a"] <= (s + e) / 2 < q["b"]: words.append({"w": p.get("fix", {}).get(w["w"], w["w"]), "piece": k, "lim": q["at"] + q["n"] / fps, "s": q["at"] + max(0, s - q["a"]) / q["speed"], "e": min(q["at"] + q["n"] / fps, q["at"] + (e - q["a"]) / q["speed"])})
    words = [w for w in words if w["s"] < total]; loop = not a.seconds and p.get("loop", True)
    if loop and not D: total -= max(0, int(fps * min(LOOP, total - max(max((w["e"] for w in words), default=0) + 1.0, (co or 0) + 2.0)))) / fps      # it stops in the middle of the movement and the first picture follows (user, 2026-12-31), but never within a second of the last word or the climax
    colors = {key(k): v for k, v in p.get("colors", {}).items()}; hype = {}
    for L in [p.get("hype_words", [])] + [s.get("hype_words", []) for s in p["segments"]]: hype.update({key(k): v for k, v in (L.items() if isinstance(L, dict) else [(x, "red" if i % 2 == 0 else "green") for i, x in enumerate(L)])})

    # ---- timed effects, on the beat where one is close
    want = [(w["s"], {**hype, **colors}[key(w["w"])]) for w in words if key(w["w"]) in (hype if p.get("ranks") else colors) and R.get("flashes", True)] if p.get("flashes") == "auto" else [(x, q["color"]) for x, q in events("flashes")]; flashes = []
    for x, c in sorted((snap(x), c) for x, c in want):
        if not flashes or x - flashes[-1][0] >= (2.4 if p.get("ranks") and p.get("flashes") == "auto" else .5): flashes.append((x, c))                  # never strobe: unsafe for some viewers
    punch = [x for x, _ in events("punch")]
    if not punch and p.get("punch", "auto") == "auto":
        for i, w in enumerate(words):
            if (i == 0 or words[i - 1]["w"][-1:] in ".?!") and w["s"] - (punch[-1] if punch else 0) > R.get("punch_every", 4): punch.append(w["s"])
    punch = sorted({snap(x) for x in punch}); shakes = [snap(x) for x, _ in events("shake")]
    if p.get("shake", "auto") == "auto" and co is not None and co < total: shakes.append(co)
    if p.get("shake", "auto") == "auto" and R.get("shakes_per_10s"):       # as often as the preset wants, on the zoom punches first
        for x in punch:
            if len(shakes) >= round(R["shakes_per_10s"] * total / 10): break
            if all(abs(x - y) > 1.5 for y in shakes): shakes.append(x)
    jumps = []                                                             # no new cut for a while: jump closer or back out, like a second camera
    if R.get("cut_every"):
        marks = sorted({0.0, total, *[q["at"] for q in P if q["trans"]], *punch})
        for x, y in zip(marks, marks[1:]):
            n = int((y - x) / R["cut_every"]); jumps += [x + (y - x) * k / (n + 1) for k in range(1, n + 1)]
        jumps = sorted(snap(x) for x in jumps)
    exposures = [x for x, _ in events("exposures")]; slam = []
    if D:                                                                  # act 1 is calm; the turn comes closer like a second camera; the colours of tools/acts.py replace the beat flashes
        flashes, exposures = [], []; quiet = lambda L: [x for x in L if x > D["turn"] + .5 and (still_at is None or x < still_at)]; punch = sorted([*quiet(punch), D["turn"]]); jumps, shakes = quiet(jumps), sorted([*quiet(shakes), D["turn"]])
    slam = [co] if acts.payoff(D, co, still_at or total) else []             # the payoff with its whole build-up (tools/acts.py)
    if warm: flashes, exposures, punch, jumps, shakes, hype = [], [], [], [], [], {}
    pulse = R.get("pulse"); pulse_at = []                                   # a calm preset: no bursts or beat flicker, one soft push-in on the climax
    if pulse: flashes, exposures = [], []; pulse_at = [co] if co is not None and co < total else []
    tight = p.get("max_zoom", 1.02 if p.get("ranks") else None)             # a ranking keeps the natural framing: 100% to 102%, never more
    natural = p.get("preset") in ("cinematic_drama", "action_cinema") or p.get("scene") in ("movie_action", "romance", "cinema")      # films and dramas fill the frame at 1.00x; 1.03x only for three frames on the music's drop (user, 2026-12-30)
    if natural:
        for q in P: q["trans"] = "whip" if q["trans"] == "zoom" else q["trans"]
    def placed(f):
        """Where a closer look starts on the clip's clock; a cut that was moved onto a beat takes it along."""
        x = next((x for d in (0, .1, .2, .3) if (x := to_out(f["start"] + d)) is not None), None)
        return min((q["at"] for q in P if q["trans"] and abs(q["at"] - x) < .35), key=lambda c: abs(c - x), default=x) if x is not None and f["cut"] else x
    focal = [] if natural or tight or p.get("ranks") or routing.letterbox(p) or not onscreen.streamer(p) else [(x, y, f) for f in p.get("focal") or [] for x in [placed(f)] if x is not None for y in [min(total, x + f["end"] - f["start"])] if y - x > .4 and (not D or x >= D["turn"] - .05)]      # closer looks at a face or a thing (story_arc.focal; user, 2027-01-01), on Doomroast's streamer clips alone: everything for Lumacue and NEARR keeps its 1.02x
    def looks_at(t):
        """(the closer look, how far the camera is in, 0 to 1) at second t."""
        for x, y, f in focal:
            if x - 1e-6 <= t < y + .45: go = .6 if warm else .18; k = 1.0 if f["cut"] and t < y else min(1.0, (t - x) / go) if t < y else 1 - (t - y) / .45; return (f, k * k * (3 - 2 * k)) if t < y or not any(0 <= c["at"] - y < .1 for c in P if c["trans"]) else (None, 0.0)
        return None, 0.0
    near = sorted({x for x, _ in events("punch")} | ({co} if co is not None and co < total else set())) if p.get("scene") in ("movie_action", "anime") else []      # the blows of a fight or a chase: the picture comes 7% nearer there and goes back. Talk and love scenes stay at 1.00x
    soft = [] if natural or tight or p.get("ranks") or routing.letterbox(p) else [x for x in (to_out(t) for t in more.get("zooms") or []) if x is not None and x < total]      # a slow push-in on the punchline or the feeling, 8% at most (user, 2027-01-01); films and dramas stay at 1.00x
    box = onscreen.BOX if routing.letterbox(p) else None; y0, y1 = (int(round(v * H)) // 2 * 2 for v in box) if box else (0, H)      # the whole wide picture on black
    if box:                                                                # a cinema picture (2.39:1) stays whole too: it is as wide as the screen and a little lower
        w_, h_ = min((info[q["src"]][0][:2] for q in P), key=lambda d: d[0] / d[1]); tall = min(y1 - y0, int(W * h_ / w_ / 2) * 2); y0 = (H - tall) // 4 * 2; y1 = y0 + tall
    view = (W, y1 - y0); aspect = view[0] / view[1]
    stickers = [look.Sticker(q, x) for x, q in events("stickers")]; labels = events("labels"); freeze = next((q for q in P if q["kind"] == "freeze"), None)
    if freeze and cold.get("text"): labels.insert(0, (freeze["at"], {"text": onscreen.quiet(cold["text"]), "dur": freeze["n"] / fps, "color": "red", "size": 150, "y": .6}))
    for k in ("hook_banner", "header"):                                    # 4 to 7 words for this scene, or none at all (user, 2026-12-31)
        if p.get(k): p[k] = hook_lab.good_line(p[k])
    ranks = [(next(q["at"] for q in P if q["seg"] == i), r, l) for i, r, l in p.get("ranks", [])]; board = look.RankList(ranks) if ranks else None; words_on_top = p.get("hook_banner") or (p.get("header") if box else None); top_text = look.banner(words_on_top, at=float(p.get("hook_at", onscreen.HOOK_Y)), size=p.get("hook_px", 60)) if words_on_top else None; hook_end = onscreen.gone(min(total, max(1.5, co)) if co is not None else total); header = look.Header(p["header"]) if p.get("header") and not box else None; hud = look.Hud(header, board) if board or header else None; banner = p.get("banner")
    if banner and EMO.search(banner): stickers.append(look.Sticker({"emoji": EMO.search(banner)[0].replace("\u200d", "")[:2], "dur": 2.2, "x": .5, "y": .172, "size": 100}, 0)); banner = EMO.sub("", banner).strip()

    badge = None; kind = p.get("niche") or p.get("preset") or ("top5" if p.get("ranks") else None)
    promos = notify.setting("PROMO_CTA_ENABLED").lower() == "true"          # off while training: no app pill and no comment pill
    if not promos: p["cta_text"] = p["debate_tag"] = None
    elif "cta_text" not in p and kind: p["cta_text"] = promo.badge(kind)    # the app that goes with this kind of clip; a plan's own text wins
    if p.get("cta_text"):                                                  # last 3 seconds, and never before the climax has landed
        x = max(0, total - 3, min(co + .4, total - 1.5) if co is not None else 0); badge = look.Badge(p["cta_text"], x, total + 1, p.get("cta_y", 1190))
    debate = None
    if p.get("debate_tag"):                                                # last 2 seconds of a ranking: something to argue about
        x = max(0, total - 2); mine = hook_optimizer.asks(p.get("cta_text"))
        if mine and badge: badge.end = x
        debate = look.Badge(p["debate_tag"], x, total + 1, p.get("cta_y", 1190) if mine else 1040)

    # ---- sounds: a riser that ends on the climax, a deep hit on it
    cutout = None; cues = [(x, q["sound"], q.get("db", -11)) for x, q in events("sfx")]
    if cut and to_out(ct, cs if at_climax else None) is not None:
        x = to_out(ct, cs if at_climax else None); g = mixer.beat_grid(music[1], music[2], total + 2, "downbeats") if music else np.array([]); g = g[(g >= x + .6) & (g <= x + 1.2)]; b = grid[(grid >= x + .6) & (grid <= x + 1.2)] if grid is not None else []
        end = x + hold if at_climax else float(g[0]) if len(g) else float(b[0]) if len(b) else x + .9; cutout = (x, end); cues += [(x, cut.get("sound", "record_stop") if isinstance(cut, dict) else "record_stop", -9), (end, "sub_bass_impact", -7)]
    if p.get("auto_sfx", True):
        cues += [(q["at"], CUT_SOUND[q["trans"]], -13) for q in P if q["trans"] in CUT_SOUND] + [(x, "impact", -15) for x, _ in flashes]
        if co is not None: cues.append((co, "tension_riser", -15)); cues += [] if at_climax else [(co, "sub_bass_impact", -6)]
        if ahead is not None: cues.append((P[1]["at"], "riser_1s", -16))   # it rises under the flash and hits on the white frames
        if freeze: cues += [(freeze["at"], "riser_1s", -13), (freeze["at"], "boom", -8)]
        cues += [(x, "boom" if r == 1 else "ding", -12 if r == 1 else -16) for x, r, _ in ranks]
    bed = None; strong = []
    if warm: cues, cutout = [(x, q["sound"], q.get("db", -11)) for x, q in events("sfx")], None      # the song and the real voices alone
    if D:                                                                  # the words leave the middle when faces are there and none lower down (user, 2027-01-01): measured, and where no face is found the vision model's word counts
        F = extras.faces([(q["src"], q["a"] - q["offset"], q["b"] - q["offset"], (0, 0, *info[q["src"]][0][:2])) for q in P if q["kind"] == "main"][:6]); c_ = more.get("covered") or {}
        if (extras.over_face(F, .46, .54) or not any(F) and c_.get("center")) and not extras.over_face(F, .63, .71) and not c_.get("bottom"): p["words_low"] = True
        strong = acts.write(work_ / f"{name}.ass", D, [w for w in words if not D["cues"] or w["s"] >= D["turn"] - .05], still_at or total, {**{k: c for k, c in hype.items() if c in acts.TONES}, **D["hot"]}, onscreen.places(p)["y"], slam); bed = None if more.get("mood") in ("raw_original_only", "comedic_pause") else acts.underscore(D["turn"], SR, more["mood"] if more.get("mood") in ("tense_synth", "sad_piano") else "tense_synth" if story_arc.flex(p) else None); cutout = (0, max(0, D["turn"] - .02))
        cues = [(q["at"], CUT_SOUND[q["trans"]], -15) for q in P if q["trans"] in CUT_SOUND] + [(x, q["sound"], q.get("db", -11)) for x, q in events("sfx")] + [(D["turn"], "tension_riser", -14), (D["turn"], "sub_bass_impact", -6), (D["turn"], "camera_flash_snap", -15)] + [(x, "sub_bass_impact", -19) for x, _ in strong] + ([(still_at, "sub_bass_impact", -5)] if still_at is not None else [])
        for x in slam: cues += [(x - 1.15, "heartbeat_thump", -11), (x - .6, "heartbeat_thump", -9), (x, "tension_riser", -12), (x, "sub_bass_impact", -4), (x, "camera_flash_snap", -14)]
    if clean: import dsp, zlib; cues = [(x, n, d - 4) for x, n, d in dsp.snap(co if co is not None else .6 * total, (), (), zlib.crc32(name.encode()))]      # one quiet riser into the drop and one hit on it, nothing else
    cues += [] if warm else signatures.cue(branding.channel_of(p), co)                        # the short sound of the account (config/brand_signatures.json)
    cues = [q for q in cues if q[0] < total]; P = [q for q in P if q["at"] < total]
    for q in P: q["n"] = min(q["n"], int(round((total - q["at"]) * fps)))
    pause = (max(0, co - .7), co + .03) if more.get("mood") == "comedic_pause" and not natural and not warm and onscreen.streamer(p) and co is not None and co < total - .5 and (not D or co > D["turn"] + 1.5) else None      # the song holds its breath before the punchline
    if slam: pause = (co - acts.SUSPENSE, co)                              # user, 2027-01-02
    drop = still_at if D else to_out(p["music_drop"]) if p.get("music_drop") is not None else None; work = ROOT / "work"; work.mkdir(exist_ok=True); sound, log = mixer.mix(P, words, cues, total, music, cutout, drop, extras.ducked(more, (-22, -13) if clean else tuple(R.get("music_db", (-26, -16)))), clean, co, loop and not warm, bed, pause)
    if warm and loop: n_ = min(len(sound) // 4, int(.9 * SR)); sound[-n_:] *= np.linspace(1, 0, n_, dtype=np.float32)[:, None] ** .7      # it goes out softly
    loud = mixer.finish(sound, work / f"{name}.wav", limit=R.get("limit", .75), loop=loop)
    (work / f"{path(p.get('out', f'output/{name}.mp4')).stem}.words.json").write_text(json.dumps(phrases(words), ensure_ascii=False), encoding="utf-8")      # for global_twin.py
    if p.get("subtitle_twin"): words = split(p["subtitle_twin"])          # translated subtitles; cuts and effects stay as they were
    behind = [look.BehindText(p["hook"], freeze["at"] + freeze["n"] / fps if freeze else 0, 2.6)] if p.get("text_behind_subject") and p.get("hook") else []; h0 = freeze["at"] + freeze["n"] / fps if freeze else 0
    if talky and not words: sys.exit(f"{p['preset']} needs spoken words for its captions, and none were found in the chosen moments. Pick moments with talking.")
    said_ = words if talky or p.get("captions", True) else []
    if clean and said_ and routing.title(p.get("title"), p.get("vibe"), branding.channel_of(p)): said_ = [w for w in said_ if w["s"] >= hook_end]      # NEARR with real speech: the line first, then the words in the same place, never both
    place = onscreen.places(p)
    if not D: caps.write(work / f"{name}.ass", said_, total, hype, labels, None if behind else p.get("hook"), (h0, min(total, h0 + onscreen.GONE)), p.get("page"), hyped, p.get("caption_y", caps.CAPTION_Y), banner, place["accent"], place)
    print(f"{total:.1f}s, {len(P)} pieces, sound {loud:.1f} LUFS" + (f", {music[0].name} at {music[1]['bpm']} BPM, {snaps} cuts and events moved onto beats, climax {co and round(co, 2)}" if music else "") + (f", music silent {cutout[0]:.2f}-{cutout[1]:.2f}" if cutout else ""), flush=True)

    # ---- picture
    part = series.of(branding.channel_of(p), p.get("title"), p.get("hook_banner"), p.get("source_title"), vibe=p.get("vibe") or "") if not p.get("page") else ""; mark = None if p.get("page") else branding.mark({**raw, **p, "series": part}); mark_x, mark_y = W / 2, (onscreen.UNDER_Y if box else place["handle"]) * H
    if box:
        for q in P: q["focus"] = "fit"                                     # nothing is cropped, so nobody has to be followed
    card = None; line = routing.title(p.get("title"), p.get("vibe"), branding.channel_of(p)) if clean else ""
    if line: import kdrama; card = kdrama.title_layer(line, place["title"] if box else float(p.get("title_y") or onscreen.LOW_Y))      # the line at y 64%, gone before the climax
    step = min(R.get("step", .13), place["step"]); peak = co if co is not None and co < total else .6 * total; peak_img = None
    clip_title = line if clean else p.get("title") or p.get("hook_banner") or p.get("header") or ""
    out = path(p.get("out", f"output/{name}.mp4")); out.parent.mkdir(parents=True, exist_ok=True); vig = look.Vignette() if p.get("vignette", hyped and not warm) else None; speech = np.zeros(int(total * fps) + 2, bool); t1 = time.time(); shot = None
    for w in words: speech[int(w["s"] * fps):int(w["e"] * fps) + 3] = True
    logo = sponsor.logo(); pip = None; pip_x, pip_y = int(36 * U), int((.40 if p.get("ranks") else .16) * H)        # a ranking keeps its leaderboard on top
    if not D and split_hook.wanted(p, co):
        r_at = co + .3; q = next((q for q in P if q["kind"] == "main" and q["at"] <= r_at < q["at"] + q["n"] / fps), None)
        if q: pip = split_hook.card(split_hook.grab(q["src"], q["a"] - q["offset"] + (r_at - q["at"]) * q["speed"]))
    blur_at = {q["at"]: q["trans"] == "vblur" for q in P if q["trans"] in ("whip", "vblur")}                 # whip cuts and rank switches get a short motion blur
    blur_at.update({x: False for x, _, _ in ranks if x > 0 and x not in blur_at})
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", f"{fps:.5f}", "-i", "-", "-i", f"{name}.wav", "-vf", f"ass={name}.ass:fontsdir=../{FONTS.relative_to(ROOT).as_posix()}", "-sws_flags", SWS, *master(), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), *tags(clip_title, branding.handle(p), p.get("credit")), "-movflags", "+faststart", "-shortest", str(out)], stdin=subprocess.PIPE, cwd=work)
    pic = None if still_at is None else acts.Aura(name) if story_arc.flex(p) else acts.skull()
    film = onscreen.Loop(lambda img: enc.stdin.write(np.ascontiguousarray(img).tobytes()), loop, soft=SOFT if warm or story_arc.arc(p) in story_arc.ROAST else 0)
    import speaker
    grade = p.get("tune", {}).get("grade"); table = f"lut3d={style.lut(grade)}" if grade else WARM if warm else POP      # one look for every preset; "tune" is only for tests
    for k, q in enumerate(P):
        safe = 0; sw, sh, _ = info[q["src"]][0]; dh = min(sh, 2160) // 2 * 2; own = info[q["src"]][0][2]; own = own if own <= 60.5 else own / 2; dw = int(round(sw * dh / sh / 2) * 2); shown = q["a"] if q.get("see") is None else q["see"]; st = shown - q["offset"];      # see: the picture of another moment (a listener) while the voices run on
        nxt = P[k + 1] if k + 1 < len(P) else None; f0 = int(round(q["at"] * fps))
        if q["kind"] == "freeze": base = look.frozen(shot); src = (base for _ in range(q["n"])); cx = None
        elif q["kind"] == "stamp": src = acts.ending(shot, q["n"], fps); cx = None
        else:
            ah = int(960 * sh / sw / 2) * 2; half = 2 if fps > 31 else 1; m = -(-q["n"] // half); cx = speaker.crop_path(frames(q["src"], st, m, fps / half, 960, ah, speed=q["speed"]), m, fps / half, 960, ah, q["focus"], speech[f0:f0 + q["n"]][::half], start=shown, speed=q["speed"], far=bool(p.get("scene"))); cx = [cx[min(m - 1, i // half)] for i in range(q["n"])]
            for i in range(1, q["n"] - 1, 2):                              # 60 fps: the camera path is made at 30, fill in between
                if half == 2 and None not in (cx[i - 1], cx[i + 1]) and abs(cx[i + 1] - cx[i - 1]) < .03: cx[i] = (cx[i - 1] + cx[i + 1]) / 2
            if p.get("ranks"): cx = [c if c is None else c - (p.get("face_bias", .12) if q["bias"] is None else q["bias"]) * min(sw, sh * aspect) / sw for c in cx]       # faces a little to the right, clear of the leaderboard
            if focal:                                                      # the camera goes to the point; where the speaking face is close to it, it stays with the face
                mid = lambda i: cx[i] if cx[i] is not None else .5
                W_ = [looks_at(q["at"] + i / fps) for i in range(q["n"])]; far_ = {id(f): float(np.median([abs(mid(i) - f["x"]) for i, (g, k) in enumerate(W_) if g is f])) >= .09 for f, k in W_ if k}
                if far_: cx = [mid(i) + (f["x"] - mid(i)) * k if k and far_[id(f)] else mid(i) for i, (f, k) in enumerate(W_)]
            found = overlays.boxes(q["src"]) if p.get("hud", "auto") == "auto" else (); safe = overlays.SAFE_ZOOM if found or p.get("hud") is True else 0      # stream boxes near the edges: stay clear and zoom in a little
            if found: cx = [c if c is None else overlays.keep_clear(c, found, min(sw, sh * aspect) / sw) for c in cx]
            cut = ""; x0, ww = 0, sw
            if None not in cx:                                             # take only the part of the picture the camera path needs, enlarged once with Lanczos
                cw = min(sw, sh * aspect); x0 = int(max(0, min(np.clip(c * sw - cw / 2, 0, sw - cw) for c in cx))) // 2 * 2; ww = min(sw - x0, int(max(np.clip(c * sw - cw / 2, 0, sw - cw) for c in cx) + cw + 3 - x0) // 2 * 2); cut = f"crop={ww}:{sh // 2 * 2}:{x0}:0"; dh = view[1]; dw = int(round(ww * view[1] / sh / 2) * 2); cx = [(np.clip(c * sw - cw / 2, 0, sw - cw) + cw / 2 - x0) / ww for c in cx]
            sharp = p.get("sharpen", True); src = frames(q["src"], st, q["n"], fps, dw, dh, ",".join(x for x in (cut, denoise if sharp else "") if x) or "null", ",".join(x for x in (lift(q["src"], st, q["b"] - q["a"]) if hyped else "", table, crisp if sharp else "") if x), q["speed"], (cloud or p.get("preset") == "cinematic_drama" and q["smooth"] and q["speed"] < 1) and info[q["src"]][0][2] * q["speed"] < own * .95 and steady_closeup(q["src"], st, q["b"] - q["a"]), own * q["speed"] < fps * .9)
        for i, fr in enumerate(src):
            t = q["at"] + i / fps; mx, my = look.drift(t); qx, qy = look.shake(t, shakes, fps, 11 if D else 18); z = safe + .01 * i / max(1, q["n"]) if safe else 1.035 + (.03 if hyped else .02) * i / max(1, q["n"]); z = max(z, R.get("base_zoom", 0))
            for x in punch:
                d = t - x
                z += step * beat_physics.punch(d)
            if sum(x <= t for x in jumps) % 2: z += .55 * step
            for x in pulse_at:
                if 0 <= t - x < .3: z += pulse * (1 - (t - x) / .3) ** 2
            if tight: z = 1.0 + (tight - 1.0) * min(1.0, sum(beat_physics.punch(t - x) for x in punch))
            if natural:                                                     # no drift, no push-in; a shake only as far as the three-frame punch leaves room
                beat = (t - co) * 30 + 1e-3 if music and co is not None else -1; z = 1 + .03 * (1 - int(beat) / 3) if 0 <= beat < 3 else 1.0; room = z - 1
                mx, my = float(np.clip(qx, -room * view[0] / 2, room * view[0] / 2)), float(np.clip(qy, -.58 * room * view[1], .42 * room * view[1])); qx = qy = 0
            if near: z = max(z, 1 + .07 * max(beat_physics.push(t - x) for x in near))
            if soft: z = max(z, 1.035 * (1 + extras.ZOOM * max(beat_physics.push(t - x) for x in soft)))
            look_, k_ = looks_at(t) if focal and cx is not None and q["kind"] == "main" else (None, 0.0); there = (cx[min(i, len(cx) - 1)], look_["y"], k_) if k_ else None
            if k_: z = max(z, 1.035 + (1.035 * look_["scale"] - 1.035) * k_)
            img = fr if q["kind"] == "stamp" else look.warp(fr, 1.0 if natural else 1.04 + .05 * i / q["n"], mx, my) if cx is None and not box else look.reframe(fr, .5 if cx is None else cx[min(i, len(cx) - 1)], z, mx + qx, my + qy, 1, view, there)
            if cx is not None: shot = img
            if D and t < D["turn"] - .004: img = acts.moody(img)
            if box: canvas = np.zeros((H, W, 3), np.uint8); canvas[y0:y1] = img; img = canvas
            if peak_img is None and t >= peak: peak_img = img.copy()              # clean picture for the cover
            if q["trans"]: img = look.transition(img, q["trans"], t - q["at"])
            if nxt and nxt["trans"]: img = look.transition(img, nxt["trans"], t - nxt["at"])
            for c, vertical in blur_at.items(): img = beat_physics.cut_blur(img, t - c, vertical)
            if vig:
                e = .22 + .45 * q["tension"] + R.get("vignette", 0)
                if co is not None and 0 < co - t < 2.5: e += .3 * (1 - (co - t) / 2.5)
                if grid is not None and len(grid) and not pulse: b = t - grid[grid <= t + 1e-6]; e += .2 * q["tension"] * np.exp(-7 * b[-1]) if len(b) else 0
                img = vig(img, e)
            for b in behind: img = b.draw(img, t)
            img = look.flash(img, t, flashes, fps)
            for x in exposures:                                             # short white burst, like an over-exposed frame
                if 0 <= t - x < .12: k = .75 * (1 - (t - x) / .12); img = cv2.addWeighted(img, 1 - k, np.full_like(img, 255), k, 0)
            if D: img = acts.over(img, t, D["turn"], strong, slam)
            if box: img = img.copy(); img[:y0] = 0; img[y1:] = 0           # effects stay inside the frame; the margins stay pure black
            if card: img = img.copy(); onscreen.draw(img, card[0], card[1] + card[0].shape[1] / 2, card[2] + card[0].shape[0] / 2, t, hook_end)
            if top_text or mark is not None or logo or pip is not None or hud or badge and t >= badge.at or debate and t >= debate.at or any(s.at <= t < s.end for s in stickers): img = img.copy()
            if hud: hud.draw(img, t)
            if q["kind"] == "stamp": img = img.copy(); pic.draw(img, t - q["at"]) if isinstance(pic, acts.Aura) else acts.stamp(img, pic, t - q["at"])
            for s in stickers: s.draw(img, t)
            if badge: badge.draw(img, t)
            if debate: debate.draw(img, t)
            if pip is not None: split_hook.draw(img, pip, t, pip_x, pip_y)
            if logo: look.paste(img, logo[0], logo[1], logo[2])
            if mark is not None: look.paste(img, mark, mark_x, mark_y)
            if top_text: onscreen.draw(img, top_text[0], W / 2, top_text[1], t, hook_end)
            film.add(img)
    film.close(); enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg failed")
    ui = []                                                                # where the other graphics are, so the checker can see whether captions touch them
    if top_text: ui.append({"name": "hook", "from": 0, "to": hook_end, "box": top_text[2]})
    if card: ui.append({"name": "title", "from": 0, "to": hook_end, "box": [card[1] / W, card[2] / H, (card[1] + card[0].shape[1]) / W, (card[2] + card[0].shape[0]) / H]})
    if header: ui.append({"name": "header", "from": 0, "to": onscreen.gone(total), "box": [(header.x + 26 * U) / W, (header.y - 55 * U) / H, (header.x + header.g.im.shape[1] - 26 * U) / W, (header.y + 55 * U) / H]})
    if board: ui.append({"name": "leaderboard", "from": onscreen.GONE if header else 0, "to": total, "box": [0, board.TOP / H, (board.X + board.h + board.GAP + max(g.im.shape[1] for g in board.pill.values()) - 48 * U) / W, board.END / H]})
    if badge: ui.append({"name": "badge", "from": badge.at, "to": total, "box": [.5 - badge.im.shape[1] / W / 2, (badge.y - 60 * U) / H, .5 + badge.im.shape[1] / W / 2, (badge.y + 60 * U) / H]})
    if mark is not None: ui.append({"name": "watermark", "from": 0, "to": total, "box": [(mark_x - mark.shape[1] / 2) / W, (mark_y - 24 * U) / H, (mark_x + mark.shape[1] / 2) / W, (mark_y + 24 * U) / H]})
    if debate: ui.append({"name": "debate line", "from": debate.at, "to": total, "box": [.5 - debate.im.shape[1] / W / 2, (debate.y - 60 * U) / H, .5 + debate.im.shape[1] / W / 2, (debate.y + 60 * U) / H]})
    if pip is not None: ui.append({"name": "reaction preview", "from": 0, "to": split_hook.SHOW, "box": split_hook.box(pip_x, pip_y)})
    cut_words = []
    for key_ in dict.fromkeys((s.get("rank"), str(src_of(s)[0])) for s in p["segments"]):
        g = [s for s in p["segments"] if (s.get("rank"), str(src_of(s)[0])) == key_]; f, o = src_of(g[0])
        if p.get("gate") != "off": cut_words += [x for x in story_gate.edge_problems([[s["start"], s["end"]] for s in g], [{**w, "s": w["s"] + o, "e": w["e"] + o} for w in info[f][1]]) if "word" in x]
    (work / f"{out.stem}.qa.json").write_text(json.dumps({"ass": f"{name}.ass", "ui": ui, "cuts": [round(q["at"], 3) for q in P if q["trans"]], "beats": [round(float(x), 3) for x in grid] if grid is not None else [], "focal": [[round(x, 2), round(y, 2), f["scale"]] for x, y, f in focal], "story": story, "gate": p.get("gate", "strict"), "edge_problems": cut_words, "source_height": min(max(info[q["src"]][0][1], info[q["src"]][0][0] * 9 // 16 if box else 0) for q in P), "preset": p.get("preset"), "stream": onscreen.streamer(p), "source_least": __import__("quality_gate").least_lines(p), "layout": p.get("layout"), "caption_bottom": place["bottom"], "boxed": bool(box), **({"flash": round(P[1]["at"], 3)} if ahead is not None else {}), "spoken": bool(clean and said_), **({"warm": True} if warm else {}), "arc": story_arc.arc(p), **({"montage": True} if p.get("montage") else {}), **({"acts": {"turn": round(D["turn"], 3), "still": still_at and round(still_at, 3), "cues": [c["text"] for c in D["cues"]], "washes": strong, "payoff": [round(x, 3) for x in slam], "slow": [[round(q["at"], 3), q["speed"]] for q in P if q["speed"] < 1], "hold": acts.hold(p), "flex": story_arc.flex(p)}} if D else {}), "film": natural and p.get("scene") != "couples", "music": Path(music[0]).resolve().relative_to(ROOT).as_posix() if music and Path(music[0]).resolve().is_relative_to(ROOT) else None, "peak": round(peak, 2), "title": clip_title, "series": part}, ensure_ascii=False), encoding="utf-8")
    cover = cover_maker.make(out, clip_title, clean=peak_img)
    print("cover made" if os.environ.get("GITHUB_ACTIONS") else f"title: {clip_title}\ncover: {cover}"); (work / f"{name}.wav").unlink(); print("sounds:", ", ".join(f"{t}s {n}" for t, n in log)); print(f"DONE {out} in {time.time() - t0:.0f}s ({(time.time() - t1) / total:.1f}s per second of video)")
    if not a.no_qa and not a.seconds:
        import qa_check; qa_check.check(out)

if __name__ == "__main__": sys.stdout.reconfigure(encoding="utf-8", errors="replace"); main()      # titles carry emoji, and a redirected Windows console cannot
