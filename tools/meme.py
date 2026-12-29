"""wasted_meme layout: white top with a relatable caption, the clip underneath with the speaker kept in view. No grade, shakes, flashes or music.
Everything is drawn by ffmpeg in one pass, so it is many times faster than the hype renderer. make_clip.py calls this when a plan has "style": "wasted_meme".
Plan: {"style": "wasted_meme", "caption": "when ...", "source": "...mp4", "offset": 0, "segments": [{"start": 1.0, "end": 9.5}],
       "punch": 8.2, "sfx": [{"t": 8.2, "sound": "vine_boom"}]}      times are on the stream's clock; sounds play only when listed"""
import json, re, subprocess, time
from pathlib import Path
import numpy as np
import cv2
import look, mixer, speaker, story_gate
from common import FONT, ROOT, WINDOWS, encoder

W, H, TOP = 1080, 1920, 460                                                # the white header is the top 24%
VH = H - TOP
def font_file():
    for f in (Path("C:/Windows/Fonts/arialbd.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")):
        if f.exists(): return f
    return FONT

def header(text, out):
    """Black bold caption on white, at most 3 lines, emoji in colour."""
    from PIL import Image, ImageDraw, ImageFont
    tokens = re.findall(rf"{look.EMO.pattern}|[^\s\U0001F300-\U0001FAFF\u2600-\u27BF]+|\n", text); size = 70
    while True:
        f = ImageFont.truetype(str(font_file()), size); space = f.getlength(" "); em = int(size * 1.02)
        wide = lambda t: sum(em + 4 for c in t if c not in "\ufe0f\u200d") if look.EMO.fullmatch(t) else f.getlength(t)
        lines, cur, x = [], [], 0
        for t in tokens:
            if t == "\n" or cur and x + space + wide(t) > W - 120: lines.append((cur, x)); cur, x = [], 0
            if t != "\n": x += (space if cur else 0) + wide(t); cur.append(t)
        if cur: lines.append((cur, x))
        if len(lines) <= 2 or size <= 46 and len(lines) <= 3: break
        size -= 4
        if size < 34: raise SystemExit("The caption is too long for the header. Keep it under about 90 characters.")
    lh = int(size * 1.32); im = Image.new("RGBA", (W, TOP), (255, 255, 255, 255)); d = ImageDraw.Draw(im); y = (TOP - lh * len(lines)) / 2 + lh / 2 + 24          # a little low: the phone's clock sits on top
    for words, width in lines:
        x = (W - width) / 2
        for i, t in enumerate(words):
            if i: x += space
            if look.EMO.fullmatch(t):
                for c in t:
                    if c in "\ufe0f\u200d": continue
                    e = look.emoji_image(c, em); im.alpha_composite(e, (int(x), int(y - e.height / 2))); x += em + 4
            else: d.text((x, y), t, font=f, fill=(12, 12, 12, 255), anchor="lm"); x += f.getlength(t)
        y += lh
    im.convert("RGB").save(out); return len(lines)

def crop_positions(src, start, dur, sw, sh, focus, words):
    """Left edge of the crop, 10 times a second."""
    w, h = 960, int(960 * sh / sw / 2) * 2; fps = 10; n = max(1, int(round(dur * fps)))
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-an", "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=w * h * 6)
    def frames():
        while len(b := p.stdout.read(w * h * 3)) == w * h * 3: yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    talk = np.zeros(n, bool)
    for a, b in words: talk[max(0, int((a - start) * fps)):max(0, int((b - start) * fps) + 1)] = True
    cx = speaker.crop_path(frames(), n, fps, w, h, focus, talk); p.wait()
    cw = min(sw, int(sh * W / VH) // 2 * 2); return cw, [int(np.clip((c if c is not None else .5) * sw - cw / 2, 0, sw - cw)) for c in cx]

def render(p, plan_name, transcript, t0=None, preview=False):
    t0 = t0 or time.time()
    import caption_linter
    bad = caption_linter.problems(p.get("caption", "")) if p.get("caption_lint", True) else []
    if bad or not p.get("caption", "").strip():
        if not p.get("source_title"): raise SystemExit(f'The header caption is not usable ({"; ".join(bad) or "it is empty"}). Rewrite "caption" in the plan.')
        new = caption_linter.best(p["source_title"], p.get("top_comments", []))[0]; print(f'caption rejected ({"; ".join(bad) or "empty"}), using: {new}'); p = {**p, "caption": new}
    out = Path(p.get("out", f"output/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: q if Path(q).is_absolute() else ROOT / q; segs = p["segments"]; files = [(path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)) for s in segs]
    W_ = {f: transcript(f) for f, _ in files}
    p, story = story_gate.enforce({**p, "gate": p.get("gate", "edges")}, lambda s: (path(s.get("source") or p["source"]), s.get("offset", p.get("offset", 0) if not s.get("source") else 0)), lambda f: W_[f])
    total = sum(s["end"] - s["start"] for s in segs)
    if not 6 <= total <= 20: print(f"note: {total:.1f}s; this layout works best between 8 and 18 seconds")
    punch = p.get("punch"); at = 0; chains = []; inputs = []; audio = []; punch_at = None; heights = []; fps = p.get("fps", 30)
    png = work / f"{out.stem}_header.png"; lines = header(p["caption"], png)
    for i, (s, (f, off)) in enumerate(zip(segs, files)):
        q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(f)], capture_output=True, check=True).stdout)["streams"][0]; sw, sh = q["width"], q["height"]; heights.append(sh)
        a, d = s["start"] - off, s["end"] - s["start"]; d = round(d * fps) / fps
        cw, xs = crop_positions(f, a, d, sw, sh, s.get("focus", p.get("focus", "auto")), [(w["s"], w["e"]) for w in W_[f]])
        cmd = work / f"{out.stem}_{i}.cmd"; cmd.write_text("".join(f"{k / 10:.1f} crop@c{i} x {x};\n" for k, x in enumerate(xs) if not k or x != xs[k - 1]), encoding="utf-8")
        zoom = ""
        if punch is not None and s["start"] <= punch < s["end"]:
            t = punch - s["start"]; punch_at = at + t; z = f"(1+0.06*clip((t-{t:.3f})/0.12,0,1))"; zoom = f",scale=w='2*trunc({W}*{z}/2)':h='2*trunc({VH}*{z}/2)':eval=frame:flags=bicubic,crop={W}:{VH}:(iw-{W})/2:(ih-{VH})*0.4"
        inputs += ["-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", str(f)]
        chains.append(f"[{i}:v]fps={fps},sendcmd=f={cmd.name},crop@c{i}={cw}:{sh // 2 * 2}:{xs[0]}:0,hqdn3d=1.2:1.2:5:5,scale={W}:{VH}:flags=lanczos,cas=0.45{zoom},setsar=1[v{i}]")
        x = mixer.read(f, a, d); k = int(.006 * mixer.SR); r = np.linspace(0, 1, k)[:, None]
        if len(x) > 2 * k: x[:k] *= r; x[-k:] *= r[::-1]
        audio.append(x[:int(d * mixer.SR)]); audio[-1] = np.pad(audio[-1], ((0, int(d * mixer.SR) - len(audio[-1])), (0, 0))); at += d
    sound = np.concatenate(audio); total = at
    lib = json.loads((mixer.AUDIO / "library.json").read_text(encoding="utf-8")); log = []
    for c in p.get("sfx", []):                                             # only what the plan asks for
        s = next((q for q in segs if q["start"] <= c["t"] < q["end"]), None)
        if s is None: continue
        if c["sound"] not in lib: raise SystemExit(f"Unknown sound '{c['sound']}'. Available: {', '.join(sorted(lib))}")
        o = lib[c["sound"]][0]; t = sum(q["end"] - q["start"] for q in segs[:segs.index(s)]) + c["t"] - s["start"]; x = mixer.read(mixer.AUDIO / o["file"]); x *= mixer.db(c.get("db", -9)) / max(1e-4, np.abs(x).max()); i = max(0, int((t - o["hit"]) * mixer.SR)); x = x[:max(0, len(sound) - i)]; sound[i:i + len(x)] += x; log.append(f"{t:.1f}s {c['sound']}")
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav)
    n = len(segs); graph = ";".join(chains) + ";" + "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,pad={W}:{H}:0:{TOP}:white[b];[b][{n + 1}:v]overlay=0:0[o]"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-i", str(wav), "-i", str(png), "-filter_complex", graph, "-map", "[o]", "-map", f"{n}:a", *encoder(), "-c:a", "aac", "-b:a", "192k", "-r", str(fps), "-movflags", "+faststart", "-shortest", str(out)], check=True, cwd=work)
    for q in work.glob(f"{out.stem}_*.cmd"): q.unlink()
    wav.unlink(); png.unlink()
    (work / f"{out.stem}.qa.json").write_text(json.dumps({"story": story, "gate": "edges", "edge_problems": [], "source_height": min(heights), "preset": "wasted_meme"}), encoding="utf-8")
    print(f"{total:.1f}s, header {lines} lines, sound {loud:.1f} LUFS, {', '.join(log) or 'no sound effects'}\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
    if preview:
        small = out.with_name(out.stem + "_preview.mp4"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-vf", "scale=480:-2", "-c:v", "libx264", "-preset", "fast", "-crf", "26", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(small)], check=True); print(f"small copy: {small}")
    return out
