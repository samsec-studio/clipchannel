"""Whole scenes for the three accounts: one moment of a film, a drama, an anime or a sketch, as long as its story needs (14 to 58 seconds).
What to look for is in config/vault_sources.json ("pillars"). fetch_vault.py calls plan(); nothing is posted from here.
A wide window (75 s) around the most replayed spot is fetched, never a full film or episode. The vision model says where the story starts and ends,
and bounds() moves both to a camera cut or a breath, so no line is cut in half. A logo or subtitles burned into the picture: passed over, never cropped away."""
import concurrent.futures as cf, json, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import cut_points, routing, speech
from common import speaks, ytdlp

FILM = ("movie_action", "romance", "cinema")       # real films and dramas: never zoomed, and never mostly tight faces (user, 2026-12-30)
TIGHT = .35                                        # the share of the clip in which a face may fill the picture
DARK = .10                                         # darker than this on average, a phone shows only shadows
WINDOW, LEAST, LONGEST = 75.0, 14.0, 57.5          # the last half second is room for rounding: nothing over 58 s is ever made
NOT_A_SCENE = re.compile(r"trailer|teaser|preview|interview|behind the|making of|reaction|review|recap|explained|breakdown|\bamv\b|\bfmv\b|#shorts|\bedits?\b|gameplay|lyrics|\bost\b|soundtrack|full (?:movie|episode|film)|"
                         r"compilation|\btop ?\d+|ranking|tutorial|how to|eng ?sub|with sub|sub(?:titulado|title)|audio only|podcast|hot scenes?|cover\b|piano|theme song", re.I)

def found(p, most=12):
    """Uploads that fit a pillar, sharp and clean ones first (4K, scene packs), then the most watched. Metadata only."""
    got = {}; lo, hi = p.get("min_seconds", 25), p.get("max_minutes", 15) * 60
    look = [(f"ytsearch10:{q}", 10) for q in p.get("queries", [])] + [(c, 25) for c in p.get("channels", [])]
    with cf.ThreadPoolExecutor(4) as pool: answers = list(pool.map(lambda t: ytdlp("--flat-playlist", "--dump-json", "--ignore-errors", "--no-warnings", "--playlist-end", str(t[1]), t[0], timeout=150)[1], look))
    for (asked, _), out in zip(look, answers):
        for line in out.splitlines():
            try: v = json.loads(line)
            except ValueError: continue
            name = v.get("title") or ""; maker = (v.get("channel") or v.get("uploader") or "").lower()
            if not v.get("id") or not lo <= (v.get("duration") or 0) <= hi or NOT_A_SCENE.search(name): continue
            if p.get("match") and not re.search(p["match"], name, re.I) or p.get("never") and re.search(p["never"], name, re.I) or any(n in maker for n in p.get("never_channels", [])): continue
            got[v["id"]] = {**v, "query": asked.split(":", 1)[1] if asked.startswith("ytsearch") else ""}
    return sorted(got.values(), key=lambda v: (not re.search(p.get("prefer", r"\b4k\b|scene ?pack|logo ?less"), v.get("title") or "", re.I), -(v.get("view_count") or 0)))[:most]

def bounds(start, climax, end, words, cuts, length, span=(LEAST, LONGEST)):
    """(start, end) of the clip in seconds of this file: what the vision model chose, held inside `span` and moved to a camera cut or a breath.
    The climax, 2.5 s before it and at least 2 s after it always stay in (user, 2027-01-01). words: [{"s", "e", "w"}], cuts: times of camera cuts."""
    lo, hi = max(LEAST, span[0]), min(LONGEST, span[1]); length = max(0.0, length - .05); climax = min(max(0.0, climax), length)
    s = min(max(0.0, start), climax); s = min(s, max(0.0, climax - cut_points.BEFORE)); e = min(length, max(end, climax + cut_points.KEEP))
    if e - s > hi:                                                         # too long: the end of the story is worth more than its first seconds
        e = min(e, max(climax + cut_points.KEEP, s + hi)) if climax + cut_points.KEEP <= s + hi else min(length, climax + 2.5); s = max(s, e - hi)
    if e - s < lo:                                                         # too short: a little more lead-in, then the reaction
        s = max(0.0, s - .6 * (lo - (e - s))); e = min(length, max(e, s + lo)); s = max(0.0, min(s, e - lo))
    talk = speech.phrases(words); inside = lambda t: any(a + .03 < t < b - .03 for a, b in talk)
    quiet = lambda t, a, b: t is not None and a <= t <= b and not inside(t)
    # the start: the camera cut nearest to it, else just before the line that is being said
    near = [c for c in cuts if quiet(c, s - 2.5, min(s + 1.5, climax - 1)) and lo <= e - c <= hi]
    if near: s = min(near, key=lambda c: abs(c - s))
    elif inside(s):
        a = next(a for a, b in talk if a + .03 < s < b - .03); early = max(0.0, a - .1); s = early if s - early <= 3 and e - early <= hi else speech.clear(words, s)
    # the end: a camera cut after the last line, else the breath after it
    top = min(length, s + hi); late = [c for c in cuts if quiet(c, max(min(climax + cut_points.KEEP, length - .1), s + lo, e - 1.5), min(top, e + 3))]
    if late: e = min(late, key=lambda c: abs(c - e))
    elif inside(e):
        b = next(b for a, b in talk if a + .03 < e < b - .03); after = next((a for a, _ in talk if a > b + .01), length)
        if b + .1 <= top: e = min(top, b + .8, max(b + .1, after - .05))
        else: before = [b for _, b in talk if max(climax + cut_points.AFTER, s + lo) <= b <= top]; e = before[-1] + .1 if before else speech.clear(words, top)
    s = max(0.0, s); e = min(e, s + hi, length)
    if speech.clear(words, s) >= max(0.0, e - hi): s = max(0.0, speech.clear(words, s))
    if speech.clear(words, e) != e:                                        # back to the breath before the word, or on to its end when that would cut the two seconds after the peak
        x = speech.clear(words, e); e = x if x >= min(climax + cut_points.AFTER, length) else min(length, next(w["e"] for w in words if w["s"] + .03 < e < w["e"] - .03) + .05)
    # whatever was chosen: never through the middle of a word
    return round(s, 2), round(e, 2)

def linger(s, e, words, length, most, hold=2.5):
    """The end of a quiet scene (NEARR): `hold` seconds of reaction after the last line stay in, but never the start of the next line (user, 2027-01-01)."""
    last = max((w["e"] for w in words if w["s"] < e - .03), default=None)
    if last is None: return e
    after = min((w["s"] for w in words if w["s"] >= last - .01), default=length); return round(max(e, min(last + hold + cut_points.LOOP, after - .05, length - .05, s + most)), 2)

def impact(f, c, hits, reach=1.2):
    """The exact moment of the climax. The vision model reads it off pictures 2 to 3 s apart; the loudest hit near it, or the biggest movement, is where the drop belongs."""
    import kdrama, numpy as np
    near = [(v, t) for t, v in hits if abs(t - c) <= reach]
    if near: return max(near)[1]
    a = max(0.0, c - reach); F = [q.astype(np.int16) for q in kdrama.decode(kdrama.proxy(f), a, 2 * reach, 12, 160, 90)]
    if len(F) < 6: return c
    D = np.array([np.abs(x - y).mean() for x, y in zip(F, F[1:])]); cut = np.array([kdrama.is_cut(x[..., 1], y[..., 1]) for x, y in zip(F, F[1:])]); D[cut] = 0
    return round(a + (int(D.argmax()) + 1) / 12, 2) if D.max() > 2.5 * np.median(D) + 1 else c

def long_scene(g, s, e, c, W, shots, length):
    """(the cutting list of visual_director.four_acts, None) or (None, why not)."""
    import kdrama, speaker, visual_director as v
    said = [(a, b, " ".join(w["w"] for w in W if a - .01 <= w["s"] < b)) for a, b in speech.phrases(W)]; got = v.scene_story(g, s, e, c, said, shots)
    if not got: return None, "no vision model answered, so nobody could build the four acts"
    clean = lambda a, b: a >= 0 and b <= length and speech.clear(W, a) == a and speech.clear(W, b) == b and kdrama.tight_share(g, a, b)[1] <= .5      # no word cut in half, no face that fills the screen
    def trim(h):                                                           # into the pauses round the line
        a, b = h; m = (a + b) / 2; before = [w["e"] for w in W if w["e"] <= m and w["e"] > a - .3 and w["s"] < a]; later = [w["s"] for w in W if w["s"] >= m and w["s"] < b + .3 and w["e"] > b]
        return round(max([a, *(x + .02 for x in before)]), 2), round(min([b, *(x - .02 for x in later)]), 2)
    spoken = got.get("lines", 0); got["hooks"] = [h for n, h in enumerate(trim(h) for h in got["hooks"]) if n >= spoken or kdrama.seen_share(g, *h) >= .4]      # a line over an empty picture stops nobody
    listens = [q for r in got["listens"][:12] for q in speaker.silent(g, *r)]      # the model saw one picture of each shot; the lips decide
    hook = None if got["confronts"] else next((h for h in got["hooks"] if h[1] - h[0] <= v.HOOK_MOST and clean(*h)), None)
    if not hook and not got["confronts"]: return None, "no hook: nothing in the scene stops a thumb in the first three seconds"
    last = max((w["e"] for w in W if w["s"] < e), default=e); after = min((w["s"] for w in W if w["s"] >= last), default=length)
    if e - last < v.REACTION: e = max(e, min(last + v.REACTION, after - .05, length - .05))      # the reaction stays on the screen
    A = v.four_acts(s, e, c, W, shots, hook, listens); print(f"  four acts: {'flash-forward ' + format(hook[1] - hook[0], '.1f') + ' s' if hook else 'opens on the confrontation'}, {sum('see' in q for q in A)} listeners cut in, one picture stands {v.longest_look(A, shots)} s at most while they talk", flush=True); return A, None

def funny(p, channel): return channel == "channel_doomroast" and p.get("kind") == "skit"      # a skit counts as a clip of a streamer (quality_gate.relaxed)

def light(f, a, b):
    """How bright the chosen part is, 0 to 1: the middle of nine pictures."""
    import numpy as np, style
    return float(np.median([q.mean() / 255 for q in style.grab(Path(f).resolve(), np.linspace(a + .3, b - .3, 9), 160, 90)] or [0]))

def words_of(f, lang=None):
    """(words, language) of a file."""
    subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), *(["--lang", lang] if lang else [])], cwd=ROOT, check=True, capture_output=True)
    d = json.loads((ROOT / f"work/{Path(f).stem}.json").read_text(encoding="utf-8")); return [{**w, "e": min(w["e"], w["s"] + 1.2)} for q in d["segments"] for w in q["words"] if w["w"]], d.get("language")

def size(f): return tuple(int(x) for x in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout.strip().strip(",").split(",")[:2])

def sharper(url, a, b, f, off, words, easy=False):
    """The chosen part (seconds of the video) as sharp as it may be fetched (quality_gate.cap), with its words moved to the new clock. The file we have, when that does not work."""
    import auto_director as director, quality_gate, slices, vod_miner
    try: g, at = slices.fetch(url, a, b, vod_miner.yt, quality_gate.cap(), easy=easy)
    except quality_gate.TooPoor: raise
    except (RuntimeError, OSError, subprocess.CalledProcessError, SystemExit):
        if quality_gate.local(f, **quality_gate.ease(easy)): raise                                    # the small copy is no way out when its own stream is too thin
        return f, off
    g = director.crop_bars(g); W = [{**w, "s": round(w["s"] + off - at, 3), "e": round(w["e"] + off - at, 3)} for w in words]; W = [w for w in W if w["s"] >= 0 and w["s"] + at < b + 2]
    (ROOT / f"work/{g.stem}.json").write_text(json.dumps({"segments": [{"start": W[0]["s"], "end": W[-1]["e"], "text": " ".join(w["w"] for w in W), "words": W}] if W else []}, ensure_ascii=False), encoding="utf-8"); return g, at

def plan(url, p, channel, folder="scenes"):
    """Downloads one window and writes the plan. p: the pillar. channel: "channel_doomroast" ... or None. Returns (plan file, None) or (None, why it was passed over)."""
    import auto_director as director, beat_map, hud, kdrama, mood_matcher, outcome, quality_gate, slices, vibe_matcher, visual_director, vod_miner
    code, out, err = ytdlp("-J", "--no-playlist", "--no-warnings", url, timeout=150)
    if code or not out.strip().startswith("{"): return None, outcome.reason(err) or "YouTube did not describe it"
    info = json.loads(out); dur = float(info.get("duration") or 0); vid = info["id"]; title = info.get("title") or ""
    w, h = info.get("width") or 0, info.get("height") or 0; neat = channel in routing.CLEAN
    if off := routing.off_niche(title, channel): return None, off
    if w < h: return None, "no wide 1080p version"
    weak = quality_gate.source(info, wide=routing.letterbox({"preset": p.get("look"), "scene": p["kind"]}), easy=funny(p, channel)) or quality_gate.proof(info, channel=channel)            # before a single byte of footage (user, 2026-12-31)
    if weak: return None, weak
    if dur > p.get("max_minutes", 15) * 60: return None, "too long: whole films and episodes are never fetched"
    window = min(90.0, max(65.0, float(p.get("window", WINDOW)))); a = 0.0 if dur <= window + 5 else director.hot_window(info.get("heatmap"), dur, window)
    f, off = slices.fetch(url, a, min(dur, a + window), vod_miner.yt, 1080, strict=False, easy=funny(p, channel))      # 1080p is enough to judge it; only the chosen part is fetched in full size
    return build(f, off, info, p, channel, url, folder)

def hot(f, most=2, window=WINDOW):
    """[(start, end)] of the loudest stretches of a longer file: where the shouts, shots and hits are. They do not overlap."""
    import mixer, numpy as np
    x = mixer.read(f); n = mixer.SR; x = x.mean(1) if x.ndim > 1 else x; T = len(x) / n
    if T <= window + 10: return [(0.0, T)]
    e = np.array([np.sqrt((x[i * n:(i + 1) * n] ** 2).mean()) for i in range(int(T))]); s = np.convolve(e, np.ones(int(window)), "valid"); got = []
    for i in np.argsort(-s):
        if len(got) < most and all(abs(i - a) >= window for a, _ in got): got.append((float(i), float(i) + window))
    return got

def plan_file(f, info, p, channel, folder="scenes"):
    """The same from a scene pack that is on this machine already (Telegram, shot library). info: {"id", "title", "uploader", "url"}. The loudest stretches are tried. Returns (plan file, None) or (None, why it was passed over)."""
    import quality_gate; from common import encoder
    if off := routing.off_niche(info.get("title"), channel): return None, off
    facts = quality_gate.source_of(f) or quality_gate.stream(f); why = quality_gate.poor(facts, **quality_gate.ease(funny(p, channel)))
    if why: return None, why
    if not subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip(): return None, "a pack without sound"
    for a, b in hot(f):
        g = ROOT / f"temp/slices/lib_{info['id']}_{int(a):04d}.mp4"; g.parent.mkdir(parents=True, exist_ok=True)
        if not g.exists(): subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.2f}", "-i", str(f), "-t", f"{b - a:.2f}", "-map", "0:v:0", "-map", "0:a:0", *encoder(1920, 1080, 16), "-c:a", "aac", "-b:a", "192k", str(g)], check=True, capture_output=True)
        quality_gate.note_source(g, facts); q, no = build(g, 0.0, {"height": 0, "width": 0, **info, "id": f"{info['id']}_{int(a):04d}"}, p, channel, info.get("url") or "", folder)
        if q: return q, None
        why = why or no
    return None, why or "nothing in it"

def build(f, off, info, p, channel, url, folder):
    """The scene inside one window of footage. f: the file, off: the second of the video at which it starts."""
    import auto_director as director, beat_map, hud, kdrama, mood_matcher, quality_gate, scene_indexer, speech, vibe_matcher, visual_director
    vid, title = info["id"], info.get("title") or ""; w, h = info.get("width") or 0, info.get("height") or 0; neat = channel in routing.CLEAN
    marked = None if p.get("own_channel") else hud.logo(f)                  # a creator's own upload has the creator's own graphics
    if marked: f.unlink(missing_ok=True); return None, marked + " (a mark is never cropped away)"
    g = director.crop_bars(f); weak = quality_gate.clean([f], marks=False, **quality_gate.ease(funny(p, channel)))
    if weak: return None, weak
    L = visual_director.length(g); W, lang = words_of(g, p.get("lang")); said = " ".join(q["w"] for q in W)
    if director.blocked(said): return None, "a blocked word in what is said"
    H = beat_map.hits(g); quiet = channel in scene_indexer.QUIET; span = tuple(p.get("seconds", (LEAST, LONGEST)))
    seen = visual_director.judge(g, said if lang == "en" or p.get("lang") else "", p["kind"], title=title, hits=[] if quiet else [t for t, _ in H][:12], span=span, channel=channel, edit=p["kind"] == "skit" and visual_director.LOOKS == 1)
    if not seen: return None, "no vision model answered, so nobody could judge the scene"
    if seen["burned_text"] and not p.get("own_channel"): return None, "marks or subtitles on screen"
    if not seen["passed"]: return None, visual_director.verdict(seen)
    shots = kdrama.camera_shots(g); cuts = sorted({round(x, 2) for a0, b0 in shots for x in (a0 - .06, b0 + .08) if x > .1}); c = impact(g, seen["climax_sec"], H) if p["kind"] in ("movie_action", "anime", "sport") else seen["climax_sec"]
    s, e = bounds(seen["setup_start"], c, seen["end_sec"], W, cuts, L, span)
    if p["kind"] == "skit":                                                # people talk and react: the same close look at the peak as for streams
        got, no = cut_points.lock(g, W, s, e, c, hi=L, least=LEAST, cap=span[1], seen=seen)
        if no: return None, no
        s, e = got
    if quiet: e = linger(s, e, W, L, min(LONGEST, span[1]))
    if e - s < LEAST - 1: return None, f"only {e - s:.0f} s of it can be used"
    acts = None
    if p["kind"] in FILM and e - s >= visual_director.LONG_SCENE[0] - 1 and len(speech.phrases(W)) >= 6:      # a long dialogue scene: four acts (user, 2026-12-31)
        s, e = bounds(s, c, min(seen["end_sec"], c + visual_director.PAYOFF_MOST), W, cuts, L, (LEAST, LONGEST - visual_director.HOOK_MOST - .1)); acts, no = long_scene(g, s, e, c, W, shots, L)
        if no: return None, no
        if acts: s, e = acts[1 if acts[0]["act"] == "hook" else 0]["start"], acts[-1]["end"]
    if light(g, s, e) < DARK: return None, "too dark to see on a phone"
    if p["kind"] in FILM:
        if seen.get("zoomed"): return None, "the footage is already zoomed in on faces"
        share, opening = kdrama.tight_share(g, s, e)
        if opening > .5 or share > TIGHT: return None, f"tight face close-ups {'at the start' if opening > .5 else f'in {share:.0%} of it'}"
    look = p.get("look"); hook = seen["line"]; box = look == "action_cinema"; wide = routing.letterbox({"preset": look, "scene": p["kind"], "wide_scene": seen.get("wide_scene")}); hits = sorted(((t, v) for t, v in H if s + .5 <= t < e - .5), key=lambda q: -q[1])[:max(3, int((e - s) / 5))]
    track = [[round(off + t, 2), x] for t, x in director.movement_track(g, s, e - s)] if p["kind"] == "anime" and not wide else "fit" if wide else "auto"; at = off
    if (h > 1080 or w > 1920) and quality_gate.cap() > 1080: g, at = sharper(url, min([s, *(q["see"] for q in acts or [] if "see" in q)]) + off, e + off, g, off, W, funny(p, channel))
    if not wide and size(g)[1] < quality_gate.rules()["min_height"]: return None, "the film is too low for a full screen (black bars)"
    if box and not hook: hook = director.brain_hook(title, said)
    pace = min(1.0, .15 + .8 * sum(s < t < e for t in cuts) / max(1.0, e - s))      # many camera cuts want a driving song
    music = "auto" if p.get("music") in (None, "off") else p["music"]; own = None if music in (None, "off") else mood_matcher.choose(look or "action_cinema", anchor=c - s, total=e - s, kind=p["kind"], vibe=seen.get("vibe"), energy=pace) if music == "auto" else music
    if not own: return None, vibe_matcher.NO_SONG
    captions = lang == "en" and (bool(p.get("captions")) and not neat or channel in ("channel_doomroast", "channel_nearr") and speaks([w for w in W if s <= w["s"] < e], e - s))      # only words the speech model heard in English; Lumacue never has them (user, 2026-12-31)
    d = {"preset": look, "style": "hype", "scene": p["kind"], **({"wide_scene": True} if p["kind"] == "anime" and wide else {}), "vibe": seen.get("vibe"), "pillar": p["name"], "channel": channel, "niche": "action_cinema" if channel is None else None, "title": hook or p.get("title", ""), "music": own and (Path(own).relative_to(ROOT).as_posix() if Path(own).is_absolute() else own),
         "gate": "off", "captions": captions, "cta_text": None, "page": None, "reaction_pip": False, "fps": 60 if channel else 30, "source_title": title, **({"own_channel": True} if p.get("own_channel") else {}), "credit": "" if p.get("own_channel") else info.get("uploader") or "", "source_url": url, "out": f"output/{folder}/{vid}.mp4",
         ("header" if box else "hook_banner"): hook, "climax_time": round(c + off, 2), "climax_seg": 0,
         "segments": [{"source": str(g), "offset": at, "start": round(s + off, 2), "end": round(e + off, 2),
                       "focus": track,
                       **({"punch": sorted(round(off + t, 2) for t, _ in hits), "shake": sorted(round(off + t, 2) for t, _ in hits[:3])} if p.get("hits") else {})}]}
    if seen.get("extras"): import extras; d["extras"] = extras.moved(seen["extras"], off)
    if acts:
        one = d["segments"][0]; d["four_acts"] = True; d["segments"] = []; d["climax_seg"] = next(i for i, q in enumerate(acts) if q["act"] != "hook" and q["start"] <= c < q["end"])
        for i, q in enumerate(acts):                                       # only the end of the flash-forward and a jump over silence are cuts of ours; a listener's picture changes without a sound
            z = {**one, "start": round(q["start"] + off, 3), "end": round(q["end"] + off, 3), "act": q["act"], "transition": "cut" if i and acts[i - 1]["act"] == "hook" else None}
            for k in ("punch", "shake"):
                if k in z: z[k] = [t for t in z[k] if z["start"] <= t < z["end"]] if q["act"] != "hook" else []
            if "see" in q: z.update(see=round(q["see"] + off, 3), focus="auto")
            d["segments"].append(z)
    if neat: d = routing.route({**d, "layout": None, "spoken": captions}); d["title"] = routing.title(hook, seen.get("vibe"), channel)      # Lumacue and NEARR: the NO MERCY layout
    q = ROOT / f"plans/scene_{vid}.json"; q.parent.mkdir(exist_ok=True); q.write_text(json.dumps({k: v for k, v in d.items() if v is not None or k == "music"}, ensure_ascii=False, indent=1), encoding="utf-8"); return q, None
