"""wasted_meme layout: ONE clip on a pure black 1440x2560 screen (1080p source or better).
Full width, always (user, 2027-01-01): black bars that are baked into the clip are taken off first (clean: cropdetect over the whole clip; a bar with writing in it stays).
An upright or square clip (height >= width) fills the screen or its whole width, the white bold line at y 12% and the handle at y 86%; where they lie over the picture the line gets an outline.
A wide clip stands across the whole width in the middle, the line 40 px above its upper edge, the handle 40 px under its lower edge. The line stays from the first to the last picture.
Raw and simple (user, 2027-01-01, like @wasted): the colours of the source, no grade and no sharpening; the clip's own sound alone, no song, no bed, no hits, no pitch or speed change,
only its loudness is levelled; no flash of the climax at the start, no flash at the end, no subtitles (unless "force_subtitles"). A clip without a sound of its own is not drawn. Only Doomroast has this look (tools/routing.py).
"own_headline": true (reddit_scout.py: the post brings a caption of its own): no line of ours on the picture, only the handle; our line still is the title and stands under the post.
Everything is drawn by ffmpeg in one pass. make_clip.py calls this when a plan has "style": "wasted_meme".
Plan: {"style": "wasted_meme", "caption": "...", "source": "...mp4", "offset": 0, "segments": [{"start": 1.0, "end": 14.5}],
       "punch": 8.2, "sfx": [{"t": 8.4, "sound": "vine_boom"}]}      times are on the stream's clock; sounds play only when listed
Also: "auto_trim": false keeps your start and end."""
import json, re, subprocess, sys, time
from pathlib import Path
import numpy as np
import cv2
import caps, look, mixer, onscreen, speech, story_gate
from global_twin import phrases, split
import branding, cover_maker, series, sponsor
from common import FLASH, FONT, FONTS, LOOP, ROOT, SWS, WINDOWS, hear, master, payoff_first, tags
from look import U, W, H

PAD_X = onscreen.SIDE * W
SILENT = -45                                           # LUFS: below this nobody hears anything, and a meme has nothing but its own sound
LINE_Y, NAME_Y, LOW_LINE, HIGHEST = .12, .86, .77, int(.06 * H)                 # of upright clips; no line of ours stands above HIGHEST
GAP, NEAR = int(40 * U), int(24 * U)                             # from a wide clip's edge to our words; the least distance from a 4:5 clip's edge
DARK, TRIFLE = 40, .04                                           # a bar holds nothing brighter; a shape this close to 9:16 fills the screen

def clean(f, a=0.0, d=60.0):
    """The picture of a clip without black bars that are baked into it: (x, y, w, h) inside (width, height). cropdetect looks at the whole stretch, so one dark moment is no bar;
    what it would cut away must also never show anything brighter than DARK: a dark night picture, a caption or a name in the bar stays."""
    import tempfile
    one = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, a):.3f}", "-i", str(f), "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True).stdout; im = cv2.imdecode(np.frombuffer(one, np.uint8), cv2.IMREAD_COLOR) if one else None
    if im is None: raise SystemExit(f"{Path(f).name} cannot be read.")
    h, w = im.shape[:2]; most = np.zeros((h, w), np.uint8); full = (0, 0, w, h), (w, h)
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(["ffmpeg", "-nostats", "-ss", f"{max(0, a):.3f}", "-t", f"{d:.3f}", "-i", str(f), "-an", "-vf", "fps=3,cropdetect=limit=24:round=2:reset=0:skip=0,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=log)
        while len(b := p.stdout.read(w * h)) == w * h: np.maximum(most, np.frombuffer(b, np.uint8).reshape(h, w), out=most)
        p.stdout.close(); p.wait(); log.seek(0); said = re.findall(r"crop=(-?\d+):(-?\d+):(\d+):(\d+)", log.read().decode("utf-8", "replace"))
    if not said: return full
    cw, ch, x, y = map(int, said[-1]); lit = most > DARK; rows, cols = np.flatnonzero(lit.sum(1) > 2), np.flatnonzero(lit.sum(0) > 2)
    if cw <= 0 or ch <= 0 or not len(rows) or not len(cols): return full
    x0, y0, x1, y1 = min(x, cols[0]), min(y, rows[0]), max(x + cw, cols[-1] + 1), max(y + ch, rows[-1] + 1)
    x0, y0, x1, y1 = (int(x0) + 1) // 2 * 2, (int(y0) + 1) // 2 * 2, int(x1) // 2 * 2, int(y1) // 2 * 2
    if x1 - x0 > .985 * w: x0, x1 = 0, w
    if y1 - y0 > .985 * h: y0, y1 = 0, h
    return full if x1 - x0 < .2 * w or y1 - y0 < .2 * h else ((x0, y0, x1 - x0, y1 - y0), (w, h))

def fit(w, h):
    """How big a clean picture of w x h is drawn: always the full width, only a phone screen taller than 9:16 the full height. (width, height) before what stands over the screen is cut off, at most TRIFLE."""
    even = lambda x: int(round(x / 2)) * 2; tall = W * h / w
    if abs(tall / H - 1) <= TRIFLE: k = max(W / w, H / h); return max(W, even(w * k)), max(H, even(h * k))
    return (even(w * H / h), H) if tall > H else (W, even(tall))

def font_file():
    for f in (FONTS / "Inter-Bold.ttf", Path("C:/Windows/Fonts/arialbd.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")):
        if f.exists(): return f
    return FONT

def header(text, out, video_top, tall=False, low=False):
    """White bold caption: GAP above a wide clip, or with its middle at LINE_Y of an upright one (tall), a little higher when that keeps it off the picture. Over the picture it gets an outline and a shadow. Saved as a see-through full screen. Returns (lines, box of the caption)."""
    from PIL import Image, ImageDraw, ImageFont
    if not str(text or "").strip(): Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(out); return 0, None
    tokens = re.findall(rf"{look.EMO.pattern}|[^\s\U0001F300-\U0001FAFF\u2600-\u27BF]+|\n", onscreen.quiet(text))
    for size in (int(q * U) for q in (52, 48, 44, 40, 36)):                # 52 since 2027-01-01 (user: smaller; it was 64)
        f = ImageFont.truetype(str(font_file()), size); space = f.getlength(" "); em = size
        wide = lambda t: sum(em + 4 * U for c in t if c not in "\ufe0f\u200d") if look.EMO.fullmatch(t) else f.getlength(t)
        lines, cur, x = [], [], 0
        for t in tokens:
            if t == "\n" or cur and x + space + wide(t) > W - 2 * PAD_X: lines.append((cur, x)); cur, x = [], 0
            if t != "\n": x += (space if cur else 0) + wide(t); cur.append(t)
        if cur: lines.append((cur, x))
        if len(lines) == 2 and "\n" not in tokens:                          # two lines of about the same length, never one word left over
            broad = lambda L: sum(map(wide, L)) + space * (len(L) - 1); k = min(range(1, len(tokens)), key=lambda i: max(broad(tokens[:i]), broad(tokens[i:]))); lines = [(tokens[:k], broad(tokens[:k])), (tokens[k:], broad(tokens[k:]))]
        lh = int(size * 1.24)
        if len(lines) <= 2: break
    if len(lines) > 2: raise SystemExit("The caption is too long for the top area.")
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); y = lh
    for words, width in lines:
        x = (W - width) / 2
        for i, t in enumerate(words):
            if i: x += space
            if look.EMO.fullmatch(t):
                for c in t:
                    if c in "\ufe0f\u200d": continue
                    e = look.emoji_image(c, em); im.alpha_composite(e, (int(x), int(y - e.height / 2))); x += em + 4 * U
            else: d.text((x, y), t, font=f, fill=(255, 255, 255, 255), anchor="lm"); x += f.getlength(t)
        y += lh
    words = im.crop(im.getbbox()); x = (W - words.width) // 2; top = video_top - words.height - (NEAR if tall else GAP); y = int(LINE_Y * H) - words.height // 2      # placed by the ink
    if low: y = int(LOW_LINE * H) - words.height // 2                      # eyes are where the line would be: it goes down, above the handle
    elif not tall: y = max(HIGHEST, top)
    elif top >= HIGHEST: y = min(y, top)
    box = [x / W, y / H, (x + words.width) / W, (y + words.height) / H]; im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); im.paste(words, (x, y))
    if y + words.height > video_top:                                       # it lies over the picture: a dark rim and a soft shadow, readable on sky and snow
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * int(3 * U) + 1,) * 2); ink = np.array(im)[:, :, 3]; rim = cv2.dilate(ink, k); soft = cv2.GaussianBlur(rim, (0, 0), 7 * U); under = np.zeros((H, W, 4), np.uint8); under[:, :, 3] = np.maximum(rim, (soft * .75).astype(np.uint8)); im = Image.alpha_composite(Image.fromarray(under), im)
    im.save(out); return len(lines), box

def nearer(times, start, n, fps, tw, th):
    """The ffmpeg filters of a slow push-in from 1.00x to 1.08x and back at these seconds of a piece, "" without any (user, 2027-01-01). The size is worked out for every picture, the middle stays the middle."""
    import extras
    T = [t - start for t in times if start <= t < start + n / fps]
    if not T: return ""
    bump = lambda t: f"clip(min((t-{t - .45:.3f})/0.9,({t + 1.55:.3f}-t)/0.6),0,1)"; k = "+".join(f"({b}*{b}*(3-2*{b}))" for b in map(bump, T))
    return f"scale=w='2*round({tw}*(1+{extras.ZOOM}*({k}))/2)':h='2*round({th}*(1+{extras.ZOOM}*({k}))/2)':eval=frame:flags=bicubic,crop={min(tw, W)}:{min(th, H)}:(iw-ow)/2:(ih-oh)/2,"

def name_at(ink, end, tall):
    """The upper edge of the handle's ink (ink: its height): GAP under a wide clip; with its middle at NAME_Y on an upright one, lower when the edge of the picture would run through it."""
    y = int(NAME_Y * H) - ink // 2; return y if tall and not y - NEAR < end < y + ink + NEAR else end + (NEAR if tall else GAP)

def trim(segs, off, words, src, punch):
    """No dead air: drop up to 0.4 s of quiet before the action, and end 0.3 s after the peak reaction (never inside a word)."""
    segs = [dict(q) for q in segs]; first, last = segs[0], segs[-1]; o = off[0]
    x = np.abs(mixer.read(src[0], first["start"] - o, min(1.0, first["end"] - first["start"]))).max(1); k = int(.02 * mixer.SR); level = np.array([x[i:i + k].mean() for i in range(0, len(x) - k, k)])
    if len(level):
        loud = np.flatnonzero(level > .2 * max(np.percentile(level, 95), 1e-4)); onset = first["start"] + (loud[0] * .02 if len(loud) else 0)
        spoken = [w["s"] + o for w in words[0] if first["start"] <= w["s"] + o < first["end"]]; onset = min([onset, *spoken[:1]])
        first["start"] = round(min(max(first["start"], onset - .05), first["start"] + .4), 3)
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{first['start'] - o:.3f}", "-t", "0.5", "-i", str(src[0]), "-an", "-vf", "fps=30,scale=64:36,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    F = np.frombuffer(b[:len(b) // 2304 * 2304], np.uint8).reshape(-1, 36, 64).astype(np.int16); cut = [i for i in range(1, len(F)) if np.abs(F[i] - F[i - 1]).mean() > 30]
    if cut: first["start"] = round(first["start"] + cut[-1] / 30 - .005, 3)      # do not open on the tail of the shot before
    if punch is not None and last["start"] <= punch < last["end"]:
        o = off[-1]; said = [{**w, "s": w["s"] + o, "e": w["e"] + o} for w in words[-1]]
        limit = o + float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src[-1])], capture_output=True, text=True, check=True).stdout) - .05
        t = speech.end_after(said, punch + .05, 1.8, limit); last["end"] = round(speech.clear(said, min(limit, max(t, punch + 1.5))), 3)      # the reaction and the last word are heard out
    return segs

def punch_at(segs, punch, total):
    """The punch on the clip's own clock."""
    before = 0
    for s in segs:
        if punch is not None and not s.get("ahead") and s["start"] <= punch < s["end"]: return before + punch - s["start"]
        before += s["end"] - s["start"]
    return .6 * total

def dodge(p, segs, files, seen):
    """Does the line have to go down because faces are at the top of an upright clip and not at the bottom? Measured here (extras.faces); what the vision model saw counts where no face is found, also writing of the clip's own."""
    import extras
    F = extras.faces([(f, s["start"] - o, s["end"] - o, q) for s, (f, o), (q, _) in zip(segs, files, seen)]); c = (p.get("extras") or {}).get("covered") or {}
    top, low = extras.over_face(F, .08, .16), extras.over_face(F, .73, .81); known = any(F)
    return bool((top or not known and c.get("top")) and not low and not c.get("bottom"))

def render(p, plan_name, transcript, t0=None, preview=False):
    t0 = t0 or time.time()
    import caption_linter
    bad = caption_linter.problems(p.get("caption", "")) if p.get("caption_lint", True) else []
    if bad or not p.get("caption", "").strip():
        import hook_lab; old = onscreen.quiet(p.get("caption")); new = old if old and not caption_linter.problems(old) else caption_linter.best(p.get("source_title"), p.get("top_comments", [])) or hook_lab.roast(title=p.get("source_title", "")) or ""; print(f'caption rejected ({"; ".join(bad) or "empty"}), ' + ("another one is used" if new else "so the video has none")); p = {**p, "caption": new}
    p = {**p, "caption": onscreen.sentence(p.get("caption"))}
    out = Path(p.get("out", f"output/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(parents=True, exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q; segs = p["segments"]; files = [(path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)) for s in segs]
    for f, _ in files:
        if not (ROOT / f"work/{f.stem}.json").exists(): hear(f)
    W_ = {f: transcript(f) for f, _ in files}
    p, story = story_gate.enforce({**p, "gate": p.get("gate", "edges")}, lambda s: (path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)), lambda f: W_[f])
    segs = p["segments"]; punch = p.get("punch")
    if p.get("auto_trim", True): segs = trim(segs, [o for _, o in files], [W_[f] for f, _ in files], [f for f, _ in files], punch)
    total = sum(s["end"] - s["start"] for s in segs); loop = bool(p.get("loop")) and p.get("ends", (True, True)) == (True, True)      # off since 2027-01-01: a meme ends where it ends
    if loop:                                                               # it stops in the middle of the movement and starts again (user, 2026-12-31), but never in a word or right on the punch
        s, (f, o) = segs[-1], files[-1]; said = max([w["e"] + o for w in W_[f] if s["start"] <= w["s"] + o < s["end"]], default=s["start"]); off_ = min(LOOP, s["end"] - max(said + .8, (punch or 0) + 2.0 if punch is not None and s["start"] <= punch < s["end"] else 0, s["start"] + 1))
        if off_ > .05: segs = [*segs[:-1], {**s, "end": s["end"] - off_}]; total -= off_
    k = next((i for i, s in enumerate(segs) if punch is not None and s["start"] <= punch < s["end"]), None); ahead = None
    if loop and k is not None and branding.channel_of(p) == "channel_doomroast" and p.get("flash_first"):      # the action of the punch for 0.75 s before everything else, silent (user, 2026-12-31)
        f, o = files[k]; ahead = payoff_first(punch, segs[0]["start"] if files[0] == files[k] else punch - 99, total, [(w["s"] + o, w["e"] + o) for w in W_[f]])
        if ahead is not None and ahead + FLASH <= segs[k]["end"]: segs = [{**segs[k], "start": ahead, "end": ahead + FLASH, "ahead": True}, *segs]; files = [files[k], *files]; total += FLASH
        else: ahead = None
    if not 6 <= total <= 20: print(f"note: {total:.1f}s; this layout works best between 8 and 18 seconds")
    import quality_gate; low = quality_gate.least_lines(p)      # 240 for a Reddit meme, 720 for another one on Doomroast (user, 2027-01-01)
    at = 0; chains = []; inputs = []; audio = []; heights = []; fps = 60; words = []
    part = series.of(branding.channel_of(p), p.get("caption", ""), p.get("source_title"), vibe=p.get("vibe") or ""); png = work / f"{out.stem}_header.png"; 
    seen = [clean(f, s["start"] - o, s["end"] - s["start"]) for s, (f, o) in zip(segs, files)]; drawn = [fit(*q[2:]) for q, _ in seen]; tall = any(q[3] >= q[2] for q, _ in seen)
    low_edge = min(H, max((H + h) // 2 for _, h in drawn)); top_edge = H - low_edge                                                                # of the tallest one
    low_line = tall and not p.get("own_headline") and top_edge < .15 * H and dodge(p, segs, files, seen); lines, box = header("" if p.get("own_headline") else p.get("caption", ""), png, top_edge, tall, low_line); hook_end = total      # the line stays from the first picture to the last (user, 2027-01-01)
    name = np.zeros((H, W, 4), np.uint8); mark = branding.mark({**p, "series": part}); under = work / f"{out.stem}_handle.png"      # the handle, always in the same place
    if mark is not None: ink = np.flatnonzero(mark[:, :, 3].max(1) > 60); hy = min(H - mark.shape[0], name_at(int(ink[-1] - ink[0]) + 1, low_edge, tall) - int(ink[0])); hx = (W - mark.shape[1]) // 2; name[hy:hy + mark.shape[0], hx:hx + mark.shape[1]] = mark
    cv2.imwrite(str(under), name)
    for i, (s, (f, off)) in enumerate(zip(segs, files)):
        (cx, cy, cw, ch), (sw, sh) = seen[i]; heights.append(sh); tw, th = drawn[i]
        if (sh if low == 1080 else min(sw, sh)) < low: raise SystemExit(f"{f.name} is {sw}x{sh}. This style needs a {low}p source or better.")
        if min(cw, ch) < min(low, 240): raise SystemExit(f"Without its black bars the picture is only {cw}x{ch}: too small for the whole screen.")
        a = s["start"] - off; n = int(round((s["end"] - s["start"]) * fps)); d = n / fps
        words += [] if s.get("ahead") else [{"w": p.get("fix", {}).get(w["w"], w["w"]), "piece": i, "p": w.get("p"), "lim": at + d, "s": at + max(0, w["s"] - a), "e": min(at + d, at + w["e"] - a)} for w in W_[f] if a <= (w["s"] + w["e"]) / 2 < a + d]
        j = len(chains); inputs += ["-ss", f"{a:.3f}", "-t", f"{d + .2:.3f}", "-i", str(f)]
        chains.append(f"[{j}:v]fps={fps},trim=end_frame={n},setpts=PTS-STARTPTS,crop={cw}:{ch}:{cx}:{cy},scale={tw}:{th}:flags={SWS},crop={min(tw, W)}:{min(th, H)},{"" if s.get("ahead") or p.get("own_headline") else nearer((p.get("extras") or {}).get("zooms") or [], s["start"], n, fps, min(tw, W), min(th, H))}{"fade=t=in:s=0:n=2:color=white," if i and segs[i - 1].get("ahead") else ""}pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1[v{j}]")
        x = mixer.read(f, a, d) * (0 if s.get("ahead") else 1); k = int(.006 * mixer.SR); r = np.linspace(0, 1, k)[:, None]
        if len(x) > 2 * k: x[:k] *= r; x[-k:] *= r[::-1]
        audio.append(x[:int(d * mixer.SR)]); audio[-1] = np.pad(audio[-1], ((0, int(d * mixer.SR) - len(audio[-1])), (0, 0))); at += d
    sound = np.concatenate(audio); total = at
    (work / f"{out.stem}.words.json").write_text(json.dumps(phrases(words), ensure_ascii=False), encoding="utf-8")
    if p.get("subtitle_twin"): words = split(p["subtitle_twin"])
    ass = None
    if p.get("force_subtitles"):                                           # only by hand (user, 2027-01-01): the line and the handle are all that stands on a meme
        ass = work / f"{out.stem}.ass"; caps.write(ass, words, total, {caps.key(k): v for k, v in p.get("hype_words", {}).items()}, active=onscreen.accent(branding.channel_of(p)))
    lib = json.loads((mixer.AUDIO / "library.json").read_text(encoding="utf-8")); log = []
    for c in p.get("sfx", []):                                             # only what the plan asks for
        s = next((q for q in segs if not q.get("ahead") and q["start"] <= c["t"] < q["end"]), None)
        if s is None: continue
        if c["sound"] not in lib: raise SystemExit(f"Unknown sound '{c['sound']}'. Available: {', '.join(sorted(lib))}")
        o = lib[c["sound"]][0]; t = sum(q["end"] - q["start"] for q in segs[:segs.index(s)]) + c["t"] - s["start"]; x = mixer.read(mixer.AUDIO / o["file"]); x *= mixer.db(c.get("db", -9)) / max(1e-4, np.abs(x).max()); i = max(0, int((t - o["hit"]) * mixer.SR)); x = x[:max(0, len(sound) - i)]; sound[i:i + len(x)] += x; log.append(f"{t:.1f}s {c['sound']}")
    own = mixer.lufs(sound)
    if not own > SILENT: raise SystemExit("Not rendered: the clip has no sound of its own.")
    sound = sound * mixer.db(np.clip(-14 - own, -20, 16))                  # the clip's own sound, louder or quieter and otherwise as it was filmed
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav, *p.get("ends", (True, True)), loop=loop)
    n = len(chains); extra = []; more = []                              # pictures laid over everything: (file, overlay position)
    logo = sponsor.logo()
    if logo: q = work / f"{out.stem}_logo.png"; cv2.imwrite(str(q), logo[0]); extra.append((q, f"{int(logo[1])}-w/2:{int(logo[2])}-h/2"))
    if loop:                                                               # the last three pictures flow into the first one (onscreen.bridge)
        one = work / f"{out.stem}_first.png"; subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs[:6], "-filter_complex", chains[0], "-map", "[v0]", "-frames:v", "1", str(one)], check=True, cwd=work); shown = cv2.imread(str(one)); one.unlink(); ends = int(round(total * fps))
        for i, pic in enumerate(onscreen.patches(shown)): q = work / f"{out.stem}_loop{i}.png"; cv2.imwrite(str(q), pic); at_ = (ends - len(onscreen.BRIDGE) + i) / fps; extra.append((q, f"0:0:enable='between(t,{at_ - .4 / fps:.5f},{at_ + .4 / fps:.5f})'"))
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[b];[b][{n + 1}:v]overlay=0:0[bh];[bh][{n + 2}:v]overlay=0:0"
    for k, (file, at_) in enumerate(extra):
        more += ["-i", str(file)]; graph += f"[h{k}];[h{k}][{n + 3 + k}:v]overlay={at_}"
    graph += (f",ass={ass.name}:fontsdir=../{FONTS.relative_to(ROOT).as_posix()}" if ass else "") + "[o]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", str(wav), "-i", str(under), "-i", str(png), *more, "-filter_complex", graph, "-map", "[o]", "-map", f"{n}:a", "-sws_flags", SWS, *master(), "-c:a", "aac", "-b:a", "192k", "-r", str(fps), *tags(p.get("title") or p.get("caption"), branding.handle(p), p.get("credit")), "-movflags", "+faststart", "-shortest", str(out)], check=True, cwd=work)
    for file, _ in extra: file.unlink(missing_ok=True)
    peak = punch_at(segs, punch, total)
    clip_title = p.get("title") or p.get("caption") or ""
    (work / f"{out.stem}.qa.json").write_text(json.dumps({**({"ass": ass.name} if ass else {}), "subtitles": bool(ass), **({"flash": FLASH, "cuts": [FLASH]} if ahead is not None else {}), "ui": [{"name": "header", "from": 0, "to": hook_end, "box": box}] if box else [], "length": round(total, 3), "story": story, "gate": "edges", "edge_problems": [], "source_height": min(heights), "source_least": low, "preset": "wasted_meme", "music": None, "peak": round(peak, 2), "title": clip_title, "series": part}), encoding="utf-8")
    if p.get("cover", True):                                              # the cover is the peak frame with the caption
        cover = out.with_name(out.stem + "_cover.jpg"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, min(peak, total - .1)):.3f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(cover)], check=True); print(f"title: {clip_title}\ncover: {cover}")
        img, top = cv2.imread(str(cover)), cv2.imread(str(png), cv2.IMREAD_UNCHANGED); a = top[:, :, 3:] / 255; cv2.imwrite(str(cover), (img * (1 - a) + top[:, :, :3] * a).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    wav.unlink(); png.unlink(); under.unlink()
    print(f"{total:.1f}s, caption {lines} lines, picture {"x".join(map(str, drawn[0]))}, sound {loud:.1f} LUFS, {', '.join(log) or 'no sound effects'}, subtitles {'on' if ass else 'off'}\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
    return out

def join(parts, out, fps):
    """Hard cuts with no held frame: each part lasts exactly as long as its pictures, and the sound is trimmed to match. (Copying the parts end to end left a two-frame stall.)"""
    long = [int(json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames", "-of", "json", str(q)], capture_output=True, check=True).stdout)["streams"][0]["nb_frames"]) / fps for q in parts]
    graph = "".join(f"[{i}:v]setpts=PTS-STARTPTS[v{i}];[{i}:a]apad,atrim=0:{d:.5f},asetpts=PTS-STARTPTS[a{i}];" for i, d in enumerate(long)) + "".join(f"[v{i}][a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *[x for q in parts for x in ("-i", str(q))], "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *master(), "-c:a", "aac", "-b:a", "192k", "-r", str(fps), "-movflags", "+faststart", str(out)], check=True)

def trilogy(p, plan_name, transcript, t0=None, preview=False):
    """Three of these clips back to back, each under its own caption. Plan: {"style": "wasted_trilogy", "clips": [three wasted_meme plans], "title": "..."}."""
    t0 = t0 or time.time(); clips = p.get("clips", [])
    if len(clips) != 3: raise SystemExit("A wasted_trilogy needs exactly three clips.")
    out = Path(p.get("out", f"output/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(parents=True, exist_ok=True); work = ROOT / "work"
    parts = [render({**c, "style": "wasted_meme", "out": str(work / f"{out.stem}_part{i}.mp4"), "cover": False, "ends": (i == 0, i == 2)}, f"{plan_name}_{i}", transcript) for i, c in enumerate(clips)]     # fades only at the very start and end
    Q = [json.loads((work / f"{q.stem}.qa.json").read_text(encoding="utf-8")) for q in parts]
    join(parts, out, 60)
    ui = []; at = 0.0
    for q in Q: u = q["ui"][0]; ui.append({**u, "from": at, "to": at + u["to"]}); at += q["length"]
    title = p.get("title") or Q[0]["title"]
    (work / f"{out.stem}.qa.json").write_text(json.dumps({"subtitles": False, "ui": ui, "story": [], "gate": "edges", "edge_problems": [], "source_height": min(q["source_height"] for q in Q), "preset": "wasted_meme", "peak": Q[0]["peak"], "title": title}), encoding="utf-8")
    print(f"title: {title}\ncover: {cover_maker.make(out, title, at=Q[0]['peak'], top=0)}")
    print(f"trilogy {at:.1f}s" + ("" if 32 <= at <= 42 else " (the target is 32-42s)") + f"\nDONE {out} in {time.time() - t0:.0f}s")
    for q in [*parts, *[work / f"{q.stem}.qa.json" for q in parts]]: q.unlink(missing_ok=True)
    return out
