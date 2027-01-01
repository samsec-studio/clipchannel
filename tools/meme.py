"""wasted_meme layout: ONE clip on a pure black 1440x2560 screen (1080p source or better).
White bold caption at y 22% for the first four seconds (onscreen.py), the whole video centred between 24% and 78% in its own shape
(nothing is cropped or zoomed, so faces and the source's own marks stay), and the handle see-through right under it.
No subtitles (unless "force_subtitles"), a light contrast and sharpness grade, no shakes or flashes. A quiet verified song lies under the original sound, its drop on the punch
(user, 2026-12-31: no video goes out with its raw sound alone). Only Doomroast has this look (tools/routing.py).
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
import branding, cover_maker, series, signatures, sponsor
from common import CAS, FLASH, FONT, FONTS, LOOP, POP, ROOT, SWS, WINDOWS, master, payoff_first, speaks, tags
from look import U, W, H

PAD_X = onscreen.SIDE * W
CLEAN = "hqdn3d=1.2:1.2:5:5"                           # a light clean-up; the colours are those of every preset (POP)
CAPTION_TOP, CAPTION_GAP = int(onscreen.TOP * H), int(28 * U)             # never above this; its distance to the video
VIDEO_TOP, VIDEO_END = int(.24 * H), int(.78 * H)              # where the video may be
def font_file():
    for f in (FONTS / "Inter-Bold.ttf", Path("C:/Windows/Fonts/arialbd.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")):
        if f.exists(): return f
    return FONT

def header(text, out, video_top):
    """White bold caption with its middle at y 22%, higher where the video begins earlier, never above y 16%. Saved as a see-through full screen. Returns (lines, box of the caption)."""
    from PIL import Image, ImageDraw, ImageFont
    if not str(text or "").strip(): Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(out); return 0, None
    tokens = re.findall(rf"{look.EMO.pattern}|[^\s\U0001F300-\U0001FAFF\u2600-\u27BF]+|\n", onscreen.quiet(text))
    for size in (int(q * U) for q in (64, 60, 56, 52, 48, 44, 40, 36)):
        f = ImageFont.truetype(str(font_file()), size); space = f.getlength(" "); em = size
        wide = lambda t: sum(em + 4 * U for c in t if c not in "\ufe0f\u200d") if look.EMO.fullmatch(t) else f.getlength(t)
        lines, cur, x = [], [], 0
        for t in tokens:
            if t == "\n" or cur and x + space + wide(t) > W - 2 * PAD_X: lines.append((cur, x)); cur, x = [], 0
            if t != "\n": x += (space if cur else 0) + wide(t); cur.append(t)
        if cur: lines.append((cur, x))
        lh = int(size * 1.24)
        if len(lines) <= 2 and len(lines) * lh <= max(video_top - CAPTION_TOP, 2 * 56 * U): break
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
    words = im.crop(im.getbbox()); x, y = (W - words.width) // 2, max(CAPTION_TOP, min(int(onscreen.HOOK_Y * H) - words.height // 2, video_top - CAPTION_GAP - words.height))      # placed by the ink
    box = [x / W, y / H, (x + words.width) / W, (y + words.height) / H]; im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); im.paste(words, (x, y)); im.save(out); return len(lines), box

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

def render(p, plan_name, transcript, t0=None, preview=False):
    t0 = t0 or time.time()
    import caption_linter
    bad = caption_linter.problems(p.get("caption", "")) if p.get("caption_lint", True) else []
    if bad or not p.get("caption", "").strip():
        import hook_lab; old = onscreen.quiet(p.get("caption")); new = old if old and not caption_linter.problems(old) else caption_linter.best(p.get("source_title"), p.get("top_comments", [])) or hook_lab.fresh("", branding.channel_of(p) or "channel_doomroast", title=p.get("source_title", "")) or ""; print(f'caption rejected ({"; ".join(bad) or "empty"}), ' + ("another one is used" if new else "so the video has none")); p = {**p, "caption": new}
    out = Path(p.get("out", f"output/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(parents=True, exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q; segs = p["segments"]; files = [(path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)) for s in segs]
    for f, _ in files:
        if not (ROOT / f"work/{f.stem}.json").exists(): subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    W_ = {f: transcript(f) for f, _ in files}
    p, story = story_gate.enforce({**p, "gate": p.get("gate", "edges")}, lambda s: (path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)), lambda f: W_[f])
    segs = p["segments"]; punch = p.get("punch")
    if p.get("auto_trim", True): segs = trim(segs, [o for _, o in files], [W_[f] for f, _ in files], [f for f, _ in files], punch)
    total = sum(s["end"] - s["start"] for s in segs); loop = p.get("ends", (True, True)) == (True, True)
    if loop:                                                               # it stops in the middle of the movement and starts again (user, 2026-12-31), but never in a word or right on the punch
        s, (f, o) = segs[-1], files[-1]; said = max([w["e"] + o for w in W_[f] if s["start"] <= w["s"] + o < s["end"]], default=s["start"]); off_ = min(LOOP, s["end"] - max(said + .8, (punch or 0) + 2.0 if punch is not None and s["start"] <= punch < s["end"] else 0, s["start"] + 1))
        if off_ > .05: segs = [*segs[:-1], {**s, "end": s["end"] - off_}]; total -= off_
    k = next((i for i, s in enumerate(segs) if punch is not None and s["start"] <= punch < s["end"]), None); ahead = None
    if loop and k is not None and branding.channel_of(p) == "channel_doomroast" and p.get("flash_first", True):      # the action of the punch for 0.75 s before everything else, silent (user, 2026-12-31)
        f, o = files[k]; ahead = payoff_first(punch, segs[0]["start"] if files[0] == files[k] else punch - 99, total, [(w["s"] + o, w["e"] + o) for w in W_[f]])
        if ahead is not None and ahead + FLASH <= segs[k]["end"]: segs = [{**segs[k], "start": ahead, "end": ahead + FLASH, "ahead": True}, *segs]; files = [files[k], *files]; total += FLASH
        else: ahead = None
    if not 6 <= total <= 20: print(f"note: {total:.1f}s; this layout works best between 8 and 18 seconds")
    import quality_gate; low = quality_gate.least_lines(p.get("source_url") or "")      # 1080, a Reddit post 720 (user, 2026-12-31)
    at = 0; chains = []; inputs = []; audio = []; heights = []; fps = 60; words = []
    part = series.of(branding.channel_of(p), p.get("caption", ""), p.get("source_title"), vibe=p.get("vibe") or ""); png = work / f"{out.stem}_header.png"; VH = (VIDEO_END - VIDEO_TOP) // 2 * 2; middle = (VIDEO_TOP + VIDEO_END) // 2
    sizes = [json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(f)], capture_output=True, check=True).stdout)["streams"][0] for f, _ in files]
    tall = max(int(min(VH, W * q["height"] / q["width"])) for q in sizes); lines, box = header(p.get("caption", ""), png, middle - tall // 2); hook_end = onscreen.gone(max(1.5, punch_at(segs, punch, total)))     # the highest video edge
    name = np.zeros((H, W, 4), np.uint8); mark = branding.mark({**p, "series": part}); under = work / f"{out.stem}_handle.png"      # the handle: right under a wide picture, lower under a tall one
    if mark is not None: hy = int((onscreen.UNDER_Y if (middle + tall // 2) / H < onscreen.UNDER_Y - .02 else onscreen.HANDLE_Y) * H) - mark.shape[0] // 2; hx = (W - mark.shape[1]) // 2; name[hy:hy + mark.shape[0], hx:hx + mark.shape[1]] = mark
    cv2.imwrite(str(under), name)
    for i, (s, (f, off)) in enumerate(zip(segs, files)):
        q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(f)], capture_output=True, check=True).stdout)["streams"][0]; sw, sh = q["width"], q["height"]; heights.append(sh)
        if (sh if low == 1080 else min(sw, sh)) < low: raise SystemExit(f"{f.name} is {sw}x{sh}. This style needs a {low}p source or better.")
        a = s["start"] - off; n = int(round((s["end"] - s["start"]) * fps)); d = n / fps
        words += [] if s.get("ahead") else [{"w": p.get("fix", {}).get(w["w"], w["w"]), "piece": i, "p": w.get("p"), "lim": at + d, "s": at + max(0, w["s"] - a), "e": min(at + d, at + w["e"] - a)} for w in W_[f] if a <= (w["s"] + w["e"]) / 2 < a + d]
        j = len(chains); inputs += ["-ss", f"{a:.3f}", "-t", f"{d + .2:.3f}", "-i", str(f)]
        chains.append(f"[{j}:v]fps={fps},trim=end_frame={n},setpts=PTS-STARTPTS,{CLEAN},scale={W}:{VH}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags={SWS},{POP},{CAS},{"fade=t=in:s=0:n=2:color=white," if i and segs[i - 1].get("ahead") else ""}pad={W}:{H}:(ow-iw)/2:{middle}-ih/2:black,setsar=1[v{j}]")
        x = mixer.read(f, a, d) * (0 if s.get("ahead") else 1); k = int(.006 * mixer.SR); r = np.linspace(0, 1, k)[:, None]
        if len(x) > 2 * k: x[:k] *= r; x[-k:] *= r[::-1]
        audio.append(x[:int(d * mixer.SR)]); audio[-1] = np.pad(audio[-1], ((0, int(d * mixer.SR) - len(audio[-1])), (0, 0))); at += d
    sound = np.concatenate(audio); total = at
    (work / f"{out.stem}.words.json").write_text(json.dumps(phrases(words), ensure_ascii=False), encoding="utf-8")
    if p.get("subtitle_twin"): words = split(p["subtitle_twin"])
    ass = None
    heard = json.loads((ROOT / f"work/{files[-1][0].stem}.json").read_text(encoding="utf-8")).get("heard")
    if p.get("force_subtitles", branding.channel_of(p) == "channel_doomroast" and heard is not None and speaks(words, total, heard)):      # by itself where English is really spoken on Doomroast (user, 2026-12-31); "force_subtitles": false switches it off
        ass = work / f"{out.stem}.ass"; caps.write(ass, words, total, {caps.key(k): v for k, v in p.get("hype_words", {}).items()}, active=onscreen.accent(branding.channel_of(p)))
    lib = json.loads((mixer.AUDIO / "library.json").read_text(encoding="utf-8")); log = []
    for c in p.get("sfx", []):                                             # only what the plan asks for
        s = next((q for q in segs if not q.get("ahead") and q["start"] <= c["t"] < q["end"]), None)
        if s is None: continue
        if c["sound"] not in lib: raise SystemExit(f"Unknown sound '{c['sound']}'. Available: {', '.join(sorted(lib))}")
        o = lib[c["sound"]][0]; t = sum(q["end"] - q["start"] for q in segs[:segs.index(s)]) + c["t"] - s["start"]; x = mixer.read(mixer.AUDIO / o["file"]); x *= mixer.db(c.get("db", -9)) / max(1e-4, np.abs(x).max()); i = max(0, int((t - o["hit"]) * mixer.SR)); x = x[:max(0, len(sound) - i)]; sound[i:i + len(x)] += x; log.append(f"{t:.1f}s {c['sound']}")
    import mood_matcher, vibe_matcher
    at_ = next((sum(q["end"] - q["start"] for q in segs[:i]) + punch - s["start"] for i, s in enumerate(segs) if punch is not None and not s.get("ahead") and s["start"] <= punch < s["end"]), .6 * total); song = p.get("music", "auto"); kind = "jaw_meme" if p.get("judge") == "jaw_meme" else "wasted_meme"
    if song in (None, "off", "auto"): song = vibe_matcher.match(kind, p.get("vibe"), at_, total); song = song and str(ROOT / song)
    if not song: raise SystemExit("Not rendered: " + vibe_matcher.NO_SONG + ".")
    music = mixer.pick(at_, total, song); beat = music[1]; hits = mixer.hit_grid(*music, total + 1); near = float(hits[np.abs(hits - at_).argmin()]) - at_ if len(hits) else 0.0; music = (music[0], beat, music[2] + (near if abs(near) < .25 else 0))      # the hit of the song that is nearest to the punch lands on it
    bed = mixer.song_layer(music, total, mixer.talking(words, len(sound)), (-27, -21), loop=loop); lift_ = -14 - mixer.lufs(sound); sound = sound * mixer.db(np.clip(lift_, -20, 16)); fx = mixer.effects([(at_, "riser_1s", -24), (at_, "sub_drop", -17)] * (punch is not None) + [(FLASH, "impact", -12)] * (ahead is not None) + signatures.cue(branding.channel_of(p), at_ if punch is not None else None, 4), total)[:len(sound)]; sound = sound + mixer.sidechain(bed, sound, 3.0) + np.pad(fx, ((0, len(sound) - len(fx)), (0, 0))); track = Path(music[0]).resolve()
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav, *p.get("ends", (True, True)), loop=loop)
    n = len(chains); extra = []; more = []                              # pictures laid over everything: (file, overlay position)
    logo = sponsor.logo()
    if logo: q = work / f"{out.stem}_logo.png"; cv2.imwrite(str(q), logo[0]); extra.append((q, f"{int(logo[1])}-w/2:{int(logo[2])}-h/2"))
    if loop:                                                               # the last three pictures flow into the first one (onscreen.bridge)
        one = work / f"{out.stem}_first.png"; subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs[:6], "-filter_complex", chains[0], "-map", "[v0]", "-frames:v", "1", str(one)], check=True, cwd=work); shown = cv2.imread(str(one)); one.unlink(); ends = int(round(total * fps))
        for i, pic in enumerate(onscreen.patches(shown)): q = work / f"{out.stem}_loop{i}.png"; cv2.imwrite(str(q), pic); at_ = (ends - len(onscreen.BRIDGE) + i) / fps; extra.append((q, f"0:0:enable='between(t,{at_ - .4 / fps:.5f},{at_ + .4 / fps:.5f})'"))
    graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[b];[{n + 2}:v]format=rgba,fade=t=in:st=0:d={onscreen.POP}:alpha=1,fade=t=out:st={max(0, hook_end - .4):.2f}:d=0.4:alpha=1[w];[b][{n + 1}:v]overlay=0:0[bh];[bh][w]overlay=0:0:eof_action=pass"
    for k, (file, at_) in enumerate(extra):
        more += ["-i", str(file)]; graph += f"[h{k}];[h{k}][{n + 3 + k}:v]overlay={at_}"
    graph += (f",ass={ass.name}:fontsdir=../{FONTS.relative_to(ROOT).as_posix()}" if ass else "") + "[o]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", str(wav), "-i", str(under), "-loop", "1", "-framerate", str(fps), "-t", f"{hook_end + .1:.2f}", "-i", str(png), *more, "-filter_complex", graph, "-map", "[o]", "-map", f"{n}:a", "-sws_flags", SWS, *master(), "-c:a", "aac", "-b:a", "192k", "-r", str(fps), *tags(p.get("title") or p.get("caption"), branding.handle(p), p.get("credit")), "-movflags", "+faststart", "-shortest", str(out)], check=True, cwd=work)
    for file, _ in extra: file.unlink(missing_ok=True)
    peak = punch_at(segs, punch, total)
    clip_title = p.get("title") or p.get("caption") or ""
    (work / f"{out.stem}.qa.json").write_text(json.dumps({**({"ass": ass.name} if ass else {}), "subtitles": bool(ass), **({"flash": FLASH, "cuts": [FLASH]} if ahead is not None else {}), "ui": [{"name": "header", "from": 0, "to": hook_end, "box": box}] if box else [], "length": round(total, 3), "story": story, "gate": "edges", "edge_problems": [], "source_height": min(heights), "source_least": low, "preset": "wasted_meme", "music": track.relative_to(ROOT).as_posix() if track.is_relative_to(ROOT) else None, "peak": round(peak, 2), "title": clip_title, "series": part}), encoding="utf-8")
    if p.get("cover", True):                                              # the cover is the peak frame with the caption, which the video itself has let go of by then
        cover = out.with_name(out.stem + "_cover.jpg"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, min(peak, total - .1)):.3f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(cover)], check=True); print(f"title: {clip_title}\ncover: {cover}")
        img, top = cv2.imread(str(cover)), cv2.imread(str(png), cv2.IMREAD_UNCHANGED); a = top[:, :, 3:] / 255; cv2.imwrite(str(cover), (img * (1 - a) + top[:, :, :3] * a).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    wav.unlink(); png.unlink(); under.unlink()
    print(f"{total:.1f}s, caption {lines} lines on black, sound {loud:.1f} LUFS, {', '.join(log) or 'no sound effects'}, subtitles {'on' if ass else 'off'}\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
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
