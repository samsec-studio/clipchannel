"""wasted_meme layout, as the big meme pages do it: a white bar only as tall as its caption, a hairline, then the clip (1080p source or better).
One caption, no subtitles (unless "force_subtitles"), no grade, shakes, flashes or music. 110% crop on the speaker, a slight handheld drift and one 1.08x punch on the peak.
Everything is drawn by ffmpeg in one pass. make_clip.py calls this when a plan has "style": "wasted_meme".
Plan: {"style": "wasted_meme", "caption": "...", "source": "...mp4", "offset": 0, "segments": [{"start": 1.0, "end": 9.5}],
       "punch": 8.2, "sfx": [{"t": 8.4, "sound": "vine_boom"}]}      times are on the stream's clock; sounds play only when listed
Also: "auto_trim": false keeps your start and end; "keep_whole": true shows another person's post uncropped, so their mark stays."""
import json, re, subprocess, sys, time
from pathlib import Path
import numpy as np
import cv2
import caps, look, mixer, speaker, story_gate
import hud as overlays
import branding, cover_maker
from common import FONT, FONTS, ROOT, WINDOWS, encoder

W, H = 1080, 1920
PAD_Y, PAD_X, RULE, SAFE, PUNCH = 36, 48, 2, 1.10, 1.08          # header padding, hairline, safe crop, punch on the peak
def font_file():
    for f in (Path("C:/Windows/Fonts/arialbd.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")):
        if f.exists(): return f
    return FONT

def header(text, out):
    """Near-black bold caption on white. The bar is exactly as tall as the text plus the padding and the hairline. Returns (bar height, lines)."""
    from PIL import Image, ImageDraw, ImageFont
    tokens = re.findall(rf"{look.EMO.pattern}|[^\s\U0001F300-\U0001FAFF\u2600-\u27BF]+|\n", text)
    for size in (58, 56, 54, 52):
        f = ImageFont.truetype(str(font_file()), size); space = f.getlength(" "); em = size; advance = lambda t: sum(f.getlength(c) - 1 for c in t)      # -1 px between letters
        wide = lambda t: sum(em + 4 for c in t if c not in "\ufe0f\u200d") if look.EMO.fullmatch(t) else advance(t)
        lines, cur, x = [], [], 0
        for t in tokens:
            if t == "\n" or cur and x + space + wide(t) > W - 2 * PAD_X: lines.append((cur, x)); cur, x = [], 0
            if t != "\n": x += (space if cur else 0) + wide(t); cur.append(t)
        if cur: lines.append((cur, x))
        if len(lines) <= 2: break
    if len(lines) > 3: raise SystemExit("The caption is too long for the header.")
    lh = int(size * 1.22); ink = Image.new("RGBA", (W, lh * len(lines) + 2 * size)); d = ImageDraw.Draw(ink); y = size
    for words, width in lines:
        x = (W - width) / 2
        for i, t in enumerate(words):
            if i: x += space
            if look.EMO.fullmatch(t):
                for c in t:
                    if c in "\ufe0f\u200d": continue
                    e = look.emoji_image(c, em); ink.alpha_composite(e, (int(x), int(y - e.height / 2))); x += em + 4
            else:
                for c in t: d.text((x, y), c, font=f, fill=(17, 17, 17, 255), anchor="lm"); x += f.getlength(c) - 1
        y += lh
    _, top, _, bottom = ink.getbbox(); ink = ink.crop((0, top, W, bottom)); bar = ink.height + 2 * PAD_Y + RULE; bar += bar % 2
    im = Image.new("RGBA", (W, bar), (255, 255, 255, 255)); im.alpha_composite(ink, (0, PAD_Y)); ImageDraw.Draw(im).rectangle((0, bar - RULE, W, bar), fill=(229, 229, 229, 255))
    im.convert("RGB").save(out); return bar, len(lines)

def crop_positions(src, start, dur, sw, sh, focus, words, vh):
    """Size of the speaker crop and its left edge, 10 times a second."""
    w, h = 960, int(960 * sh / sw / 2) * 2; fps = 10; n = max(1, int(round(dur * fps)))
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-an", "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=w * h * 6)
    def frames():
        while len(b := p.stdout.read(w * h * 3)) == w * h * 3: yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    talk = np.zeros(n, bool)
    for a, b in words: talk[max(0, int((a - start) * fps)):max(0, int((b - start) * fps) + 1)] = True
    cx = speaker.crop_path(frames(), n, fps, w, h, focus, talk); p.wait()
    cw = min(sw, int(sh * W / vh) // 2 * 2); ch = min(sh, int(cw * vh / W) // 2 * 2); found = overlays.boxes(src)          # a tall source is cut top and bottom, never stretched
    return cw, ch, [int(np.clip(overlays.keep_clear(c if c is not None else .5, found, cw / sw) * sw - cw / 2, 0, sw - cw)) for c in cx]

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
        o = off[-1]; end = max([punch] + [w["e"] + o for w in words[-1] if w["s"] + o - .05 <= punch <= w["e"] + o]) + .3; last["end"] = round(end, 3)
    return segs

def render(p, plan_name, transcript, t0=None, preview=False):
    t0 = t0 or time.time()
    import caption_linter
    bad = caption_linter.problems(p.get("caption", "")) if p.get("caption_lint", True) else []
    if bad or not p.get("caption", "").strip():
        if not p.get("source_title"): raise SystemExit(f'The header caption is not usable ({"; ".join(bad) or "it is empty"}). Rewrite "caption" in the plan.')
        new = caption_linter.best(p["source_title"], p.get("top_comments", []))[0]; print(f'caption rejected ({"; ".join(bad) or "empty"}), using: {new}'); p = {**p, "caption": new}
    out = Path(p.get("out", f"output/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: q if Path(q).is_absolute() else ROOT / q; segs = p["segments"]; files = [(path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)) for s in segs]
    for f, _ in files:
        if not (ROOT / f"work/{f.stem}.json").exists(): subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    W_ = {f: transcript(f) for f, _ in files}
    p, story = story_gate.enforce({**p, "gate": p.get("gate", "edges")}, lambda s: (path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)), lambda f: W_[f])
    segs = p["segments"]; punch = p.get("punch"); keep = p.get("keep_whole", False)
    if p.get("auto_trim", True): segs = trim(segs, [o for _, o in files], [W_[f] for f, _ in files], [f for f, _ in files], punch)
    total = sum(s["end"] - s["start"] for s in segs)
    if not 6 <= total <= 20: print(f"note: {total:.1f}s; this layout works best between 8 and 18 seconds")
    at = 0; chains = []; inputs = []; audio = []; heights = []; fps = p.get("fps", 30); words = []; punched = False
    png = work / f"{out.stem}_header.png"; TOP, lines = header(p["caption"], png); VH = H - TOP
    for i, (s, (f, off)) in enumerate(zip(segs, files)):
        q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(f)], capture_output=True, check=True).stdout)["streams"][0]; sw, sh = q["width"], q["height"]; heights.append(sh)
        if sh < 1080: raise SystemExit(f"{f.name} is {sw}x{sh}. This style needs a 1080p source or better (bestvideo[height>=1080]).")
        a = s["start"] - off; n = int(round((s["end"] - s["start"]) * fps)); d = n / fps
        if not keep: cw, ch, xs = crop_positions(f, a, d, sw, sh, s.get("focus", p.get("focus", "auto")), [(w["s"], w["e"]) for w in W_[f]], VH)
        words += [{"w": p.get("fix", {}).get(w["w"], w["w"]), "piece": i, "lim": at + d, "s": at + max(0, w["s"] - a), "e": min(at + d, at + w["e"] - a)} for w in W_[f] if a <= (w["s"] + w["e"]) / 2 < a + d]
        hit = int(round((punch - s["start"]) * fps)) if punch is not None and s["start"] <= punch < s["end"] else None
        cuts = [(0, n, punched)] if hit is None or keep or not 0 < hit < n else [(0, hit, False), (hit, n, True)]; punched = punched or hit is not None
        for first, stop, big in cuts:                                     # the punch is a clean jump closer on the peak frame, held to the end
            j = len(chains); m = stop - first; inputs += ["-ss", f"{a + first / fps:.3f}", "-t", f"{m / fps + .2:.3f}", "-i", str(f)]; head = f"[{j}:v]fps={fps},trim=end_frame={m},setpts=PTS-STARTPTS"
            if keep:                                                       # another person's post: the whole picture, their mark included
                chains.append(f"{head},hqdn3d=1.2:1.2:5:5,scale={W}:{VH}:force_original_aspect_ratio=decrease:flags=lanczos,cas=0.5,pad={W}:{VH}:(ow-iw)/2:(oh-ih)/2:white,setsar=1[v{j}]"); continue
            part = xs[first * 10 // fps:] or xs[-1:]; part = part[:max(1, m * 10 // fps + 1)]; z = SAFE * (PUNCH if big else 1); t0_ = at + first / fps
            cmd = work / f"{out.stem}_{j}.cmd"; cmd.write_text("".join(f"{k / 10:.1f} crop@c{j} x {x};\n" for k, x in enumerate(part) if not k or x != part[k - 1]) , encoding="utf-8")
            chains.append(f"{head},sendcmd=f={cmd.name},crop@c{j}={cw}:{ch}:{part[0]}:(ih-{ch})/2,hqdn3d=1.2:1.2:5:5,scale={2 * round(W * z / 2)}:{2 * round(VH * z / 2)}:flags=lanczos,cas=0.5,format=yuv444p,"
                          f"crop={W}:{VH}:x='(iw-{W})/2+2*sin(1.9*(t+{t0_:.3f}))':y='(ih-{VH})*0.42+2*sin(2.6*(t+{t0_:.3f})+1)',setsar=1[v{j}]")
        x = mixer.read(f, a, d); k = int(.006 * mixer.SR); r = np.linspace(0, 1, k)[:, None]
        if len(x) > 2 * k: x[:k] *= r; x[-k:] *= r[::-1]
        audio.append(x[:int(d * mixer.SR)]); audio[-1] = np.pad(audio[-1], ((0, int(d * mixer.SR) - len(audio[-1])), (0, 0))); at += d
    sound = np.concatenate(audio); total = at
    ass = None
    if p.get("force_subtitles"):                                           # only for talk-heavy clips
        ass = work / f"{out.stem}.ass"; caps.write(ass, words, total, {}, {caps.key(k): v for k, v in p.get("hype_words", {}).items()}, y=1440)
    lib = json.loads((mixer.AUDIO / "library.json").read_text(encoding="utf-8")); log = []
    for c in p.get("sfx", []):                                             # only what the plan asks for
        s = next((q for q in segs if q["start"] <= c["t"] < q["end"]), None)
        if s is None: continue
        if c["sound"] not in lib: raise SystemExit(f"Unknown sound '{c['sound']}'. Available: {', '.join(sorted(lib))}")
        o = lib[c["sound"]][0]; t = sum(q["end"] - q["start"] for q in segs[:segs.index(s)]) + c["t"] - s["start"]; x = mixer.read(mixer.AUDIO / o["file"]); x *= mixer.db(c.get("db", -9)) / max(1e-4, np.abs(x).max()); i = max(0, int((t - o["hit"]) * mixer.SR)); x = x[:max(0, len(sound) - i)]; sound[i:i + len(x)] += x; log.append(f"{t:.1f}s {c['sound']}")
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav)
    mark = branding.mark(); mark_png = work / f"{out.stem}_mark.png"
    if mark is not None: cv2.imwrite(str(mark_png), mark)
    stamp = f"[h];[h][{len(chains) + 2}:v]overlay=(W-w)/2:{int(branding.load()['y'] * H)}-h/2" if mark is not None else ""
    n = len(chains); graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,pad={W}:{H}:0:{TOP}:white[b];[b][{n + 1}:v]overlay=0:0" + stamp + (f",ass={ass.name}:fontsdir=../{FONTS.relative_to(ROOT).as_posix()}" if ass else "") + "[o]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", str(wav), "-i", str(png), *(["-i", str(mark_png)] if mark is not None else []), "-filter_complex", graph, "-map", "[o]", "-map", f"{n}:a", *encoder(), "-c:a", "aac", "-b:a", "192k", "-r", str(fps), "-movflags", "+faststart", "-shortest", str(out)], check=True, cwd=work)
    for q in work.glob(f"{out.stem}_*.cmd"): q.unlink()
    wav.unlink(); png.unlink(); mark_png.unlink(missing_ok=True)
    before = 0; peak = .6 * total                                        # the punch, on the clip's own clock
    for s in segs:
        if punch is not None and s["start"] <= punch < s["end"]: peak = before + punch - s["start"]
        before += s["end"] - s["start"]
    clip_title = p.get("title") or cover_maker.title("clip", " ".join(w["w"] for w in words), sum(map(ord, plan_name)))
    (work / f"{out.stem}.qa.json").write_text(json.dumps({**({"ass": ass.name} if ass else {}), "subtitles": bool(ass), "ui": [{"name": "header", "from": 0, "to": total, "box": [0, 0, 1, TOP / H]}], "story": story, "gate": "edges", "edge_problems": [], "source_height": min(heights), "preset": "wasted_meme", "peak": round(peak, 2), "title": clip_title}), encoding="utf-8")
    print(f"title: {clip_title}\ncover: {cover_maker.make(out, clip_title, at=peak, top=TOP)}")
    print(f"{total:.1f}s, header {lines} lines {TOP}px ({100 * TOP / H:.0f}% of the screen), sound {loud:.1f} LUFS, {', '.join(log) or 'no sound effects'}, subtitles {'on' if ass else 'off'}, punch {'on' if punched and not keep else 'off'}\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
    if preview:
        small = out.with_name(out.stem + "_preview.mp4"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-vf", "scale=480:-2", "-c:v", "libx264", "-preset", "fast", "-crf", "26", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(small)], check=True); print(f"small copy: {small}")
    return out
