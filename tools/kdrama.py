"""kdrama_velocity: a two-act drama edit.
Act 1 (7-10 s, up to the song's drop): the setup scene with its own sound, a glowing wide-spaced title at y 54% and the last word in cursive.
Act 2 (from the drop): 6-8 close-ups, one per strong kick. Each starts fast (whip pan, directional blur, 3-frame flash) and eases into slow motion.
Teal shadows and cream skin with a soft highlight bloom, a typewriter watermark at y 78%, fade to black. Nothing is uploaded from here.

    python auto_director.py --style kdrama_velocity                              lists what it would try, for both accounts
    python auto_director.py --style kdrama_velocity --channel lumacue --yes      downloads short sections, edits and checks
    python tools/make_clip.py plans/kdrama_XXX.json                              renders a plan again

Plan: {"style": "kdrama_velocity", "title": "DEFINE REVENGE:", "watermark": "LUMACUE", "music": "path or auto", "moods": [...],
       "setup": {"source": "...mp4", "start": 3.0, "dialogue": true}, "shots": [{"source": "...mp4", "t": 12.4, "x": 0.5}], "out": "..."}"""
import hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
import numpy as np
import cv2
import beat_map, branding, look, mixer, outcome, speech
from common import FONTS, FONT, ROOT, encoder, ytdlp

W, H, FPS = 1080, 1920, 30
CI = bool(os.environ.get("GITHUB_ACTIONS"))                    # the logs of a public repository are public: no titles or links there
GRADE = "eq=contrast=1.06:saturation=0.92:gamma=1.04,colorbalance=rs=-0.04:gs=0.01:bs=0.06:rh=0.05:gh=0.02:bh=-0.03"
TITLE_Y, MARK_Y = .54, .78
MOST_ZOOM = 1.12                                       # over the full-screen crop: heads and hands stay in (user, 2026-12-30)
ENTRY, TAIL, FADE = .45, .9, .6                       # seconds: the fast start of a shot, the held end, the fade to black
FLASH, BLUR, SLIDE = (.55, .32, .14), (91, 45, 17), (300, 130, 40)      # first three frames of a shot
MANIFEST = ROOT / "assets/audio/audio_manifest.json"

# ---------------------------------------------------------------- music and timing
def tracks(moods, need=7.5):
    """Saved songs of these moods with enough left after the drop, best first: mood order, then no silent wait before the drop."""
    if not MANIFEST.exists(): return []
    T = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"]
    ok = [(k, t) for k, t in T.items() if t["mood"] in moods and (ROOT / k).exists() and t["duration"] - t["drop_timestamp"] >= need]
    return sorted(ok, key=lambda q: (moods.index(q[1]["mood"]), q[1]["drop_timestamp"] < 7, -q[1]["duration"]))

def cut_times(path, drop, bpm, most=8):
    """The drop, then one cut every second beat or so, moved onto the strongest kick nearby."""
    K = beat_map.kicks(path); near = [(t, s) for t, s in K if abs(t - drop) <= .12]
    if near: drop = max(near, key=lambda q: q[1])[0]
    beat = 60 / max(60.0, bpm); gap = beat * 2
    while gap < .9: gap += beat
    if gap > 1.35 and beat >= .8: gap = beat
    end = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout)
    cuts = [drop]
    while len(cuts) <= most:
        want = cuts[-1] + gap; window = [(t, s) for t, s in K if abs(t - want) <= .16]
        new = max(window, key=lambda q: q[1])[0] if window else want
        if new > end - .2: break
        cuts.append(round(new, 3))
    return cuts

# ---------------------------------------------------------------- pictures
def probe(src):
    q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(src)], capture_output=True, check=True).stdout)["streams"][0]
    a, b = q["r_frame_rate"].split("/"); return q["width"], q["height"], float(a) / float(b)

def decode(src, start, dur, fps, w, h, vf=""):
    n = w * h * 3; p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-an", "-vf", ",".join(x for x in (f"fps={fps}", vf, f"scale={w}:{h}:flags=lanczos") if x), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=n * 4)
    try:
        while len(b := p.stdout.read(n)) == n: yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    finally: p.kill(); p.wait()                                              # a caller may stop early

def halation(img):
    """Soft warm bloom around the bright parts."""
    small = cv2.resize(img, (270, 480), interpolation=cv2.INTER_AREA).astype(np.float32); l = small @ np.float32([.114, .587, .299])
    glow = cv2.GaussianBlur(small * np.clip((l - 165) / 80, 0, 1)[..., None], (0, 0), 7) * np.float32([.8, .92, 1.12])
    glow = cv2.resize(np.clip(glow * .55, 0, 255).astype(np.uint8), (W, H), interpolation=cv2.INTER_LINEAR)
    return 255 - cv2.multiply(255 - img, 255 - glow, scale=1 / 255)                  # screen blend

def over(img, layer, alpha=1.0):
    """A see-through picture (BGRA, with its top-left corner) laid on the frame."""
    pic, x, y = layer; h, w = pic.shape[:2]; a = pic[:, :, 3:].astype(np.float32) * (alpha / 255)
    img[y:y + h, x:x + w] = (img[y:y + h, x:x + w] * (1 - a) + pic[:, :, :3] * a).astype(np.uint8)

def font(names, size):
    from PIL import ImageFont
    for f in names:
        for p in (Path(f), FONTS / f, Path("C:/Windows/Fonts") / f, Path("/usr/share/fonts/truetype/liberation") / f):
            if p.exists(): return ImageFont.truetype(str(p), size)
    return ImageFont.truetype(str(FONT), size)

# the last word of the title: Windows' script font, else Damion (free, in the repository; drawn larger so it fills the same width)
CURSIVE = [("segoescb.ttf", 1.0), ("Damion-Regular.ttf", 1.4), ("georgiaz.ttf", 1.0), ("LiberationSerif-BoldItalic.ttf", 1.0)]

def cursive_font(size):
    for name, scale in CURSIVE:
        if any((folder / name).exists() for folder in (FONTS, Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/liberation"))): return font([name], int(size * scale))
    return font([], size)

def glowing(ink, glow=12, strength=.75, dark=.55):
    """The white lettering with a soft white glow and a faint dark edge behind it, cut down to what is drawn."""
    from PIL import Image, ImageFilter
    a = ink.getchannel("A"); im = Image.new("RGBA", ink.size, (0, 0, 0, 0))
    shade = Image.new("RGBA", ink.size, (0, 0, 0, 255)); shade.putalpha(a.filter(ImageFilter.GaussianBlur(glow)).point(lambda v: int(min(255, v * 2.4) * dark))); im.alpha_composite(shade)
    light = Image.new("RGBA", ink.size, (255, 248, 238, 255)); light.putalpha(a.filter(ImageFilter.GaussianBlur(glow)).point(lambda v: int(min(255, v * 2.2) * strength))); im.alpha_composite(light)
    im.alpha_composite(ink); box = im.getbbox() or (0, 0, 1, 1)
    return cv2.cvtColor(np.array(im.crop(box)), cv2.COLOR_RGBA2BGRA), box[0], box[1]

def spaced(d, f, text, cx, y, track):
    widths = [f.getlength(c) for c in text]; x = cx - (sum(widths) + track * (len(text) - 1)) / 2
    for c, w in zip(text, widths): d.text((x, y), c, font=f, fill=(255, 255, 255, 255), anchor="lm"); x += w + track

def title_layer(title):
    """Wide-spaced capitals; the last word drops to its own line in cursive."""
    from PIL import Image, ImageDraw
    ink = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ink); words = title.split(); head, accent = " ".join(words[:-1]).upper(), words[-1]
    size = 92
    while size > 48 and sum(font(["Montserrat-Black.ttf"], size).getlength(c) for c in head) + .3 * size * len(head) > 940: size -= 2
    y = TITLE_Y * H; big = int(size * 2)
    while big > 80 and cursive_font(big).getlength(accent.lower()) > 940: big -= 4
    cursive = cursive_font(big)
    if head: spaced(d, font(["Montserrat-Black.ttf"], size), head, W / 2, y - size * .75, size * .3)
    d.text((W / 2, y + (size * .7 if head else 0)), accent.lower(), font=cursive, fill=(255, 255, 255, 255), anchor="mm")
    return glowing(ink, 16, .7, .8)

def marks(word):
    """Every state of the typewriter watermark: (letters typed, cursor on) -> layer. The word does not move while it is typed."""
    from PIL import Image, ImageDraw
    f = font(["Montserrat-Black.ttf"], 38); track = 22; widths = [f.getlength(c) for c in word]; full = sum(widths) + track * (len(word) - 1); x0 = (W - full - track - 6) / 2; y = int(MARK_Y * H); out = {}
    for n in range(len(word) + 1):
        for on in (False, True):
            ink = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ink); x = x0
            for c, w in zip(word[:n], widths): d.text((x, y), c, font=f, fill=(255, 255, 255, 235), anchor="lm"); x += w + track
            if on: d.rectangle((x, y - 21, x + 5, y + 21), fill=(255, 255, 255, 235))
            out[n, on] = glowing(ink, 8, .6) if n or on else None
    return out

def follow(src, start, dur):
    """Crop centre for the setup scene, ten times a second: on the biggest face from the first frame, still unless the face really moves."""
    sw, sh, _ = probe(src); w, h = 640, int(640 * sh / sw / 2) * 2; det = cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (w, h), .6)
    xs, cuts, prev = [], [0], None
    for i, f in enumerate(decode(src, start, dur, 10, w, h)):
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.int16)
        if prev is not None and np.abs(g - prev).mean() > 26: cuts.append(i)
        prev = g; found = det.detect(f)[1]; big = max(found, key=lambda q: q[2], default=None) if found is not None else None
        if big is None: xs.append(np.nan); continue
        near = [q for q in found if q[2] >= .6 * big[2]]; a, b = min(q[0] for q in near), max(q[0] + q[2] for q in near)      # two people who both fit: keep both
        xs.append((a + b) / 2 / w if b - a <= .9 * min(w, h * W / H) else (big[0] + big[2] / 2) / w)
    out = np.full(max(1, len(xs)), .5); xs = np.array(xs, np.float64)
    for a, b in zip(cuts, cuts[1:] + [len(xs)]):                             # each camera shot on its own: no gliding across a cut
        part = xs[a:b]; ok = np.flatnonzero(~np.isnan(part))
        if not len(ok): continue
        part = np.interp(np.arange(len(part)), ok, part[ok])
        if np.ptp(part) < .12: out[a:b] = np.median(part); continue
        pad = np.pad(part, 6, mode="edge"); out[a:b] = np.convolve(pad, np.ones(13) / 13, "valid")
    return out

# ---------------------------------------------------------------- render
def render(p, plan_name, t0=None, preview=False):
    t0 = t0 or time.time(); out = Path(p.get("out", f"output/kdrama/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(parents=True, exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q
    moods = p.get("moods", ["high_tension", "phonk_hype", "emotional_slowed"]); T = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"]
    if p.get("music", "auto") != "auto": key = p["music"]
    else:
        got = tracks(moods)
        if not got: raise SystemExit("No saved song has 7.5 s left after its drop. Run: python sound_harvester.py --yes")
        key = got[0][0]
    t = T[key]; cuts = cut_times(path(key), t["drop_timestamp"], t["bpm"], p.get("most", 8)); drop = cuts[0]
    if len(cuts) - 1 < 6: raise SystemExit(f"{Path(key).name} leaves room for only {len(cuts) - 1} shots after its drop; pick another song.")
    act1 = float(np.clip(p.get("act1", 8.0), 7, 10)); offset = drop - act1; shots = p["shots"][-(len(cuts) - 1):]
    if len(shots) < 6: raise SystemExit(f"Only {len(shots)} close-ups; this style needs 6 to 8.")
    cuts = cuts[:len(shots) + 1]; lengths = [b - a for a, b in zip(cuts, cuts[1:])]; lengths[-1] += TAIL
    edges = np.round((act1 + np.concatenate([[0], np.cumsum(lengths)])) * FPS).astype(int); total = edges[-1] / FPS; n1 = edges[0]
    title = title_layer(p.get("title", "THE GOAT:")); word = (p.get("watermark") or branding.channels()["channel_lumacue"]["wordmark"]).upper(); mark = marks(word)
    silent = work / f"{out.stem}_v.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *encoder(), "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    def write(img, i):
        now = i / FPS; typed = min(len(word), int(max(0, now - .3) / .11)); m = mark[typed, typed < len(word) or int(now * 2) % 2 == 0]
        if m: over(img, m)
        left = total - now
        if left < FADE: img = (img * max(0.0, (left - 1 / FPS) / FADE)).astype(np.uint8)
        enc.stdin.write(np.ascontiguousarray(img).tobytes())
    # Act 1
    s = p["setup"]; src = path(s["source"])
    cx = follow(src, s["start"], n1 / FPS); sw, sh, _ = probe(src); i = 0; peak = None
    for fr in decode(src, s["start"], n1 / FPS + .2, FPS, sw, sh, f"{GRADE},cas=0.6"):
        if i >= n1: break
        c = float(np.interp(i * 10 / FPS, np.arange(len(cx)), cx)); img = halation(look.reframe(fr, c, min(MOST_ZOOM, 1.0 + .04 * i / n1)))
        over(img, title, min(1.0, i / (.45 * FPS))); write(img, i); i += 1; last = img
    if i == 0: raise SystemExit("The setup scene could not be read.")
    while i < n1: write(last.copy(), i); i += 1
    # Act 2
    for k, shot in enumerate(shots):
        src = path(shot["source"]); sw, sh, sfps = probe(src); n = edges[k + 1] - edges[k]; dur = n / FPS
        F = list(decode(src, shot["t"], min(.5 + .45 * dur + .25, shot.get("hold", 9)), sfps, sw, sh, f"{GRADE},cas=0.6"))      # never past the next camera cut
        if not F: raise SystemExit(f"Shot {k + 1} could not be read.")
        x0 = shot.get("x", .5); x1 = shot.get("x2", x0)
        for f in range(n):
            tau = f / FPS; u = min(1.0, tau / ENTRY); ease = 1 - (1 - u) ** 3
            pos = (.45 * tau + .5 * ease) * sfps; a = min(int(pos), len(F) - 1); b = min(a + 1, len(F) - 1); frac = pos - int(pos)
            smooth = np.abs(F[a][::16, ::16].astype(np.int16) - F[b][::16, ::16]).mean() < 6            # blend only when the two frames are nearly alike, so nothing ghosts
            src_img = cv2.addWeighted(F[a], 1 - frac, F[b], frac, 0) if smooth else F[a if frac < .5 else b]
            img = halation(look.reframe(src_img, x0 + (x1 - x0) * min(1, tau / dur), min(MOST_ZOOM, 1.0 + .08 * (1 - ease) + .02 * tau / dur)))
            if f < 3:                                                        # whip in from one side, then the flash
                side = 1 if k % 2 == 0 else -1
                img = cv2.warpAffine(img, np.float32([[1, 0, side * SLIDE[f]], [0, 1, 0]]), (W, H), borderMode=cv2.BORDER_REPLICATE)
                img = cv2.filter2D(img, -1, np.full((1, BLUR[f]), 1 / BLUR[f], np.float32))
                img = cv2.addWeighted(img, 1 - FLASH[f], np.full_like(img, (238, 248, 255)), FLASH[f], 0)
            if peak is None and k == len(shots) - 1 and tau >= .6: peak = img.copy()
            write(img, edges[k] + f)
    enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg failed")
    # sound: the scene's own words until the drop, then the song at full
    N = int(round(total * mixer.SR)); sound = np.zeros((N, 2), np.float32)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path(key)), "-vn", "-af", "bass=g=3:f=90", "-ac", "2", "-ar", str(mixer.SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    song = np.frombuffer(raw, np.float32).reshape(-1, 2).copy(); song /= max(1e-4, np.percentile(np.abs(song), 99.5)); song *= .6
    a = int(round(offset * mixer.SR)); lead = max(0, -a); part = song[max(0, a):max(0, a) + N - lead]; sound[lead:lead + len(part)] = part
    d = int(round(act1 * mixer.SR)); dialogue = bool(s.get("dialogue", True)); gain = np.ones(N, np.float32); gain[:d] = mixer.db(-18 if dialogue else -7); r = int(.02 * mixer.SR); gain[d - r:d] = np.linspace(gain[0], 1, r)
    sound *= gain[:, None]
    if dialogue:
        said = ROOT / f"work/{path(s['source']).stem}.json"; until = s["start"] + act1
        if said.exists(): until = speech.clear([w for g in json.loads(said.read_text(encoding="utf-8"))["segments"] for w in g["words"]], until)      # the song never cuts a word in half
        v = mixer.read(path(s["source"]), s["start"], act1)[:int(max(0.0, until - s["start"]) * mixer.SR)]
        if len(v):
            v *= .5 / max(1e-4, np.percentile(np.abs(v), 99.5)); k = int(.03 * mixer.SR); v[:k] *= np.linspace(0, 1, k)[:len(v[:k]), None]; v[-k:] *= np.linspace(1, 0, k)[-len(v[-k:]):, None]; sound[:len(v)] += v
    f = int(FADE * mixer.SR); sound[-f:] *= np.linspace(1, 0, f, dtype=np.float32)[:, None]
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav, tail=False)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(out)], check=True)
    silent.unlink(); wav.unlink()
    if peak is not None: cv2.imwrite(str(out.with_name(out.stem + "_cover.jpg")), peak, [cv2.IMWRITE_JPEG_QUALITY, 92])
    pic, x, y = title; heights = [probe(path(q["source"]))[1] for q in [s, *shots]]
    (work / f"{out.stem}.qa.json").write_text(json.dumps({"subtitles": False, "ui": [{"name": "title", "from": 0, "to": act1, "box": [x / W, y / H, (x + pic.shape[1]) / W, (y + pic.shape[0]) / H]}], "story": [], "gate": "edges", "edge_problems": [], "cuts": [round(e / FPS, 3) for e in edges[:-1]], "source_height": min(heights), "preset": "kdrama_velocity", "peak": round(act1 + .6, 2), "title": p.get("title", "")}), encoding="utf-8")
    print(f"{total:.1f}s, drop at {act1:.1f}s, {len(shots)} shots, song {Path(key).name}, sound {loud:.1f} LUFS\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
    return out

# ---------------------------------------------------------------- finding scenes and close-ups
def windows(info, length, most=2):
    """The most replayed stretches that do not overlap; without replay data, two stretches around the middle."""
    dur = float(info.get("duration") or 0); heat = info.get("heatmap") or []
    if dur <= length * 1.3: return [0.0]
    got = []
    for h in sorted(heat, key=lambda h: -h["value"]):
        a = min(max(0.0, h["start_time"] - .4 * length), dur - length)
        if h["start_time"] < .06 * dur or any(abs(a - b) < length for b in got): continue
        got.append(round(a, 1))
        if len(got) == most: break
    return got or [round(max(0.0, dur * q - length / 2), 1) for q in (.4, .65)][:most]

def close_ups(src):
    """Moments with one large, sharp, tense face that hold for a second without a cut. Best first: (score, time, x, x later)."""
    import mp_vision
    sw, sh, _ = probe(src); w, h = 960, int(960 * sh / sw / 2) * 2; fps = 8; det = mp_vision.face_landmarker(faces=2); seen = []; prev = None
    for i, f in enumerate(decode(src, 0, 600, fps, w, h)):
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.int16); cut = prev is not None and np.abs(g - prev).mean() > 26; prev = g
        r = det.detect(mp_vision.image(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))); best = None
        for pts, shapes in zip(r.face_landmarks, r.face_blendshapes):
            xs = [q.x for q in pts]; ys = [q.y for q in pts]; tall = max(ys) - min(ys)
            if best and tall <= best[0]: continue
            b = {c.category_name: c.score for c in shapes}
            tense = sum(max(b.get(n + "Left", 0), b.get(n + "Right", 0)) for n in ("browDown", "eyeWide", "eyeSquint", "mouthFrown", "mouthPress")) + b.get("browInnerUp", 0) + b.get("jawOpen", 0)
            crop = cv2.cvtColor(f[max(0, int(min(ys) * h)):int(max(ys) * h) + 1, max(0, int(min(xs) * w)):int(max(xs) * w) + 1], cv2.COLOR_BGR2GRAY)
            sharp = cv2.Laplacian(cv2.resize(crop, (96, 128)), cv2.CV_64F).var() if crop.size else 0; light = crop.mean() if crop.size else 0
            best = (tall, (min(xs) + max(xs)) / 2, tense, sharp, light)
        seen.append((i / fps, cut, best))
    det.close(); out = []
    for i, (t, _, face) in enumerate(seen):
        hold = seen[i:i + 9]                                                  # about a second
        if not face or len(hold) < 9 or face[0] < .22 or face[3] < 25 or not 35 < face[4] < 215 or any(c for _, c, _ in hold[1:]): continue
        later = [q[2] for q in hold if q[2]]
        if len(later) < 7: continue
        out.append((face[0] * min(face[3], 400) ** .5 * (1 + .5 * face[2]), round(t, 3), round(face[1], 3), round(later[-1][1], 3)))
    return sorted(out, reverse=True)

def best_shots(files, most=8, apart=1.3):
    """The strongest close-ups from all sections, not two from the same moment, weakest first so the edit builds."""
    pool = sorted(((s, str(f), t, x, x2) for f in files for s, t, x, x2 in close_ups(f)), reverse=True); picked = []; seen = []
    look_of = lambda q: next(iter(decode(q[1], q[2], .3, 8, 64, 36)), None)
    for unlike in (18, 9):                                                  # first only clearly different pictures, then fill up
        for q in pool:
            if len(picked) == most: break
            if q in picked or any(q[1] == p[1] and abs(q[2] - p[2]) < apart for p in picked): continue
            small = look_of(q)
            if small is None or any(np.abs(small.astype(np.int16) - other).mean() < unlike for other in seen): continue
            picked.append(q); seen.append(small.astype(np.int16))
    return [{"source": f, "t": t, "x": x, "x2": x2} for _, f, t, x, x2 in sorted(picked)]

def camera_shots(src):
    """[(start, end)] of every camera shot, a touch inside the cuts."""
    fps = 8; prev = None; cuts = [0]; n = 0
    for i, f in enumerate(decode(src, 0, 600, fps, 160, 90)):
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.int16); n = i + 1
        if prev is not None and np.abs(g - prev).mean() > 26: cuts.append(i)
        prev = g
    return [(a / fps + .13, b / fps - .13) for a, b in zip(cuts, cuts[1:] + [n]) if b / fps - a / fps >= .85]

def centre(src, t):
    """Where to crop a moment with no close face: the largest face, else the middle."""
    img = next(iter(decode(src, t, .2, 10, 640, 360)), None)
    if img is None: return .5
    found = cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (640, 360), .6).detect(img)[1]
    return .5 if found is None else round(float(max((q[0] + q[2] / 2 for q in found), key=lambda x: -abs(x - 320))) / 640, 3)

def hero_shots(scenes, most=8):
    """One moment per camera shot: first the ones the vision director picked, then the best other faces, then other angles. In story order."""
    picked = []; seen = []; spare = []
    def add(f, a, b, t, x, x2, unlike):
        t = round(min(max(a, t), max(a, b - 1.0)), 3)
        if len(picked) >= most or any(q["source"] == str(f) and q["shot"] == a for q in picked): return
        small = next(iter(decode(f, t, .3, 8, 64, 36)), None)
        if small is None or any(np.abs(small.astype(np.int16) - other).mean() < unlike for other in seen): return
        seen.append(small.astype(np.int16)); picked.append({"source": str(f), "shot": a, "t": t, "x": x, "x2": x2, "hold": round(b - t, 3)})
    looked = []
    for f, heroes in scenes:
        shots = camera_shots(f); faces = close_ups(f)                       # faces: best first
        inside = lambda a, b, faces=faces: next((q for q in faces if a <= q[1] <= b), None)
        looked.append((f, heroes, shots, inside)); spare += [(f, a, b, inside(a, b)) for a, b in shots]
    for i in range(max((len(h) for _, h, _, _ in looked), default=0)):      # the sections take turns, so one fighter or angle does not fill Act 2
        for f, heroes, shots, inside in looked:
            if i >= len(heroes): continue
            t = heroes[i]; got = next(((a, b) for a, b in shots if a - .2 <= t <= b + .2), None)
            if not got: continue
            q = inside(*got); x = centre(f, t) if not q else q[2]
            add(f, *got, q[1] if q else t, x, q[3] if q else x, 6)
    for f, a, b, q in sorted(spare, key=lambda s: -(s[3][0] if s[3] else 0)):
        if len(picked) >= most: break
        t = q[1] if q else (a + b) / 2 - .4; x = q[2] if q else centre(f, t); add(f, a, b, t, x, q[3] if q else x, 12)
    when = lambda q: (int(m[1]) if (m := re.search(r"_(\d+)_\d+(?:_nobars)?_hd$", Path(q["source"]).stem)) else 0, q["t"])      # the story's own order
    return [{k: v for k, v in q.items() if k != "shot"} for q in sorted(picked, key=when)]

def words_of(f):
    subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    return [w for q in json.loads((ROOT / f"work/{Path(f).stem}.json").read_text(encoding="utf-8"))["segments"] for w in q["words"]]

def setup_scene(f, shots, length=10.0):
    """Where Act 1 starts: a sentence beginning with talk after it and a face on screen; with no talk, the stretch with the fewest shot moments."""
    subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    words = [w for q in json.loads((ROOT / f"work/{Path(f).stem}.json").read_text(encoding="utf-8"))["segments"] for w in q["words"]]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout)
    starts = [w["s"] for i, w in enumerate(words) if w["s"] + length <= dur and (not i or w["s"] - words[i - 1]["e"] > .5)]
    said = lambda a: sum(a <= w["s"] < a + 8 for w in words)
    good = [a for a in starts if said(a) >= 6]
    if good: return round(max(0, max(good, key=said) - .15), 2), True
    used = [q["t"] for q in shots if q["source"] == str(f)]
    return min((round(a, 1) for a in np.arange(0, max(.1, dur - length), 1.0)), key=lambda a: sum(a - 1 <= t <= a + length for t in used)), False

NOT_A_SCENE = re.compile(r"trailer|teaser|preview|예고|interview|behind|making of|reaction|review|recap|explained|eng ?sub|\bamv\b|\bfmv\b|#shorts", re.I)

def found(cfg, channel, most=10):
    """Uploads for the channel's queries and their scenepacks, then the official channels. Metadata only.
    Official uploads carry the studio's logo and often subtitles, which rules them out, so other uploads are tried first."""
    got = {}; c = cfg["channels"][channel]; official_names = cfg.get("official_channels", {})
    queries = c["queries"] + [q.replace(" scene 4k", " scenepack 4k") for q in c["queries"] if " scene 4k" in q]
    targets = [(f"ytsearch12:{q}", None, 12) for q in queries] + [(f"{u}/search?query={q.replace(' ', '+')}", n, 3) for n, u in official_names.items() for q in c.get("shows", [])]
    for target, official, end in targets:
        _, out, err = ytdlp("--flat-playlist", "--dump-json", "--ignore-errors", "--no-warnings", "--playlist-end", str(end), target, timeout=150, cookies=CI)
        if not out.strip() and outcome.reason(err): print(f"search refused: {err.strip()[-200:]}")
        for line in out.splitlines():
            try: v = json.loads(line)
            except ValueError: continue
            name = v.get("title") or ""; low = name.lower()
            if not v.get("id") or not 40 <= (v.get("duration") or 0) <= cfg.get("max_minutes", 20) * 60: continue            # never a full episode
            if NOT_A_SCENE.search(name) or "edit" in low and "pack" not in low or not any(w in low for w in c.get("match", [])): continue
            got[v["id"]] = {**v, "official": bool(official) or (v.get("channel") or "") in official_names}
    return sorted(got.values(), key=lambda v: (v["official"], -(v.get("view_count") or 0)))[:most]

def plan(url, cfg, channel, title=None):
    """Downloads up to two short sections and writes the plan. Returns (plan file, None) or (None, why it was passed over)."""
    import hud, slices, vod_miner, visual_director
    from auto_director import crop_bars
    for wait in (150, 300):                                                # it sometimes does not answer the first time
        code, out, err = ytdlp("-J", "--no-playlist", "--no-warnings", url, timeout=wait, cookies=CI)
        if not code and out.strip().startswith("{"): break
    else: return None, outcome.reason(err) or "YouTube did not describe it"
    info = json.loads(out); dur = float(info.get("duration") or 0); vid = info["id"]; c = cfg["channels"][channel]; length = float(cfg.get("section_seconds", 30))
    if dur > cfg.get("max_minutes", 20) * 60: return None, "too long: full episodes are never fetched"
    if (info.get("height") or 0) < 1080: return None, "no 1080p version"
    files = []
    for a in windows(info, length):
        f, _ = slices.fetch(url, a, min(dur, a + length), vod_miner.yt); marked = hud.logo(f)
        if marked: f.unlink(missing_ok=True); print(f"  section at {a:.0f}s skipped: {marked}", flush=True); continue
        files.append(crop_bars(f))
    if not files: return None, "every section carries a mark (a mark is never cropped away)"
    judged = []; why = []
    for f in files:                                                        # look at each section before anything is cut
        v = visual_director.judge(f, " ".join(w["w"] for w in words_of(f)), "kdrama_action" if channel == "lumacue" else "kdrama", title=info.get("title", ""), hits=[t for t, _ in beat_map.hits(f)])
        if v and not CI: print(f"  seen: {v['score']}/100{', text or logo on screen' if v['burned_text'] else ''}: {v['what'][:110]}", flush=True)
        if v and (v["burned_text"] or not v["passed"]): why.append("subtitles or a mark on screen" if v["burned_text"] else visual_director.verdict(v)); continue
        judged.append((f, v))
    if not judged: return None, "; ".join(why)
    judged.sort(key=lambda q: -(q[1]["score"] if q[1] else 0)); best_file, v = judged[0]
    if v:
        shots = hero_shots([(f, q["hero_closeups"] if q else []) for f, q in judged])
    else:
        shots = best_shots([f for f, _ in judged])                         # no vision model: faces, sound and movement decide, as before
    if len(shots) < 6: return None, f"only {len(shots)} different camera angles"
    extra = {}
    if v:                                                                  # Act 1 leads up to the peak the director saw
        act1 = float(np.clip(v["climax_sec"] - v["setup_start"], 7, 10)); W = words_of(best_file)
        start = max(0.0, min(v["climax_sec"] - act1, v["setup_start"]) if v["climax_sec"] - v["setup_start"] < 7 else v["climax_sec"] - act1)
        start = next((max(0.0, w["s"] - .15) for i, w in enumerate(W) if abs(w["s"] - start) <= 1 and (not i or w["s"] - W[i - 1]["e"] > .4)), start)
        start = round(max(0.0, min(start, visual_director.length(best_file) - act1 - .1)), 2); extra = {"act1": round(act1, 2)}
        dialogue = sum(start <= w["s"] < start + act1 for w in W) >= 4
    else: start, dialogue = setup_scene(best_file, shots)
    pick = int(hashlib.md5(vid.encode()).hexdigest(), 16); title = title or (v and v["line"]) or c["titles"][pick % len(c["titles"])]
    songs = [k for k, t in tracks(c["moods"]) if t["mood"] == c["moods"][0] and t["drop_timestamp"] >= 7]           # take turns between the account's own sounds
    p = {"style": "kdrama_velocity", "channel": f"channel_{channel}", "source_title": info.get("title", ""), "title": title, "watermark": branding.channels()[f"channel_{channel}"]["wordmark"], "moods": c["moods"], "music": songs[pick % len(songs)] if songs else "auto", "source_url": url, **extra, "setup": {"source": str(best_file), "start": float(start), "dialogue": dialogue}, "shots": shots, "out": f"output/kdrama/{channel}_{vid}.mp4"}
    f = ROOT / f"plans/kdrama_{channel}_{vid}.json"; f.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8"); return f, None

def route(title, cfg):
    """Which account a show belongs to: revenge and badass to Lumacue, romance to NEARR. None when the title says neither."""
    return next((name for name, c in cfg["channels"].items() if any(w in title.lower() for w in c.get("match", []))), None)

def run(url=None, channel="both", title=None, yes=False, send=False):
    import notify
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]
    if channel == "both" and url:
        _, out, _ = ytdlp("--flat-playlist", "--dump-json", "--no-warnings", url, timeout=300, cookies=CI)
        try: channel = route(json.loads(out.splitlines()[0]).get("title", ""), cfg) or "both"
        except (ValueError, IndexError): pass
        if channel == "both": print("The title does not say which account this is for: add --channel lumacue or --channel nearr."); return 1
    if channel == "both": return max(run(None, name, title, yes, send) for name in cfg["channels"])
    if channel not in cfg["channels"]: print("Channels: " + ", ".join(cfg["channels"])); return 1
    used_file = ROOT / f"state/kdrama_used_{channel}.json"; used = json.loads(used_file.read_text(encoding="utf-8")) if used_file.exists() else []
    with outcome.listen() as heard: scenes = [] if url else found(cfg, channel)
    L = [{"url": url, "title": ""}] if url else [{"url": f"https://www.youtube.com/watch?v={v['id']}", "title": v.get("title", ""), "views": v.get("view_count")} for v in scenes if v["id"] not in used]                 # never the same scene twice
    who = f"{branding.channels()[f'channel_{channel}']['handle']} (K-drama)"; tried = []
    if not L and send: notify.message(outcome.report(who, [outcome.reason(heard.text()) or "the search found no scene that was not used before"]))
    if not L: print("SKIPPED: no scenes found." if CI else "No scenes found."); return 0 if CI else 1      # in the cloud a skip is not a failure
    for v in [] if CI else L: print(f"  {v.get('views') or 0:>12,} views  {v['url']}  {v['title'][:70]}")
    if not yes: print("Studios own this footage and can mute, block or strike it. Run again with --yes to download short sections and edit them."); return 0
    for v in L:
        try: p, why = plan(v["url"], cfg, channel, title)
        except (RuntimeError, OSError, subprocess.CalledProcessError, ValueError, SystemExit) as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}" + ("" if CI else f": {str(x)[:90]}") + ")"
        if not p: tried.append(why); print("skipped: " + why, flush=True); continue
        if not CI: print(f"plan: {p}", flush=True)
        subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(p)], cwd=ROOT, check=True, capture_output=CI)
        video = ROOT / json.loads(p.read_text(encoding="utf-8"))["out"]
        used_file.parent.mkdir(exist_ok=True); used_file.write_text(json.dumps([*used, v["url"].split("v=")[-1][:11]][-200:]), encoding="utf-8")
        print(f"{channel}: an edit was made", flush=True)
        if send:
            sent = notify.ready() and notify.video(video, f"kdrama_velocity for {channel} (not posted)")
            print("sent to Telegram:", bool(sent)); return 0 if sent else 1
        return 0
    if send: notify.message(outcome.report(who, tried))
    print("SKIPPED: no scene passed the checks." if CI else "No scene passed the checks."); return 0 if CI else 1
