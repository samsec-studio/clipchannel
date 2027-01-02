"""kdrama_velocity: a two-act drama edit (look: user, 2026-12-30).
Act 1 (7-10 s, up to the song's drop): the build-up, 2-4 shots at 0.65x, the line of the edit at y 64% for its first four seconds (onscreen.py), the last 1.2 s slower still.
The drop: nothing is written on it, a three-frame shake, a two-frame bloom, a 1.03x punch for the same three frames. Everything else stays at the natural 1.00x (at most 1.02x).
Shots: medium, waist-up, knee-up and full-body; a tight face close-up is never used (CLOSE), nor footage that somebody already zoomed in.
Act 2: another place or outfit, 7-9 sharp power shots cut hard on kicks and snares every 0.65-1.10 s; strong snares get a small bloom.
Deep blacks and warm skin, fine film grain, a soft vignette, a typewriter watermark at y 84%, fade to black. Nothing is uploaded from here.

    python auto_director.py --style kdrama_velocity                              lists what it would try, for both accounts
    python auto_director.py --style kdrama_velocity --channel lumacue --yes      downloads short sections, edits and checks
    python tools/make_clip.py plans/kdrama_XXX.json                              renders a plan again

Plan: {"style": "kdrama_velocity", "title": "He warned them twice.", "music": "path or auto", "moods": [...],
       "setup": [{"source": "...mp4", "t": 3.0, "hold": 4.0}], "shots": [{"source": "...mp4", "t": 12.4, "hold": 2.0}], "out": "..."}   (hold: seconds until the next camera cut)"""
import hashlib, json, os, re, subprocess, sys, threading, time
from functools import lru_cache
from pathlib import Path
import numpy as np
import cv2
import beat_map, branding, characters, look, mixer, onscreen, outcome, routing, signatures, speech
from common import CAS, FONTS, FONT, POP, ROOT, SWS, master, tags, ytdlp
from look import U, W, H

FPS, FOOT = 60, 30                                    # the finished video; different pictures a second of the footage itself. Zooms, shakes and fades move at the first
CI = bool(os.environ.get("GITHUB_ACTIONS"))                    # the logs of a public repository are public: no titles or links there
GRADE = "eq=gamma={gamma:.2f}"                         # each shot: only its brightness is evened out
FILM = f"{POP},{CAS},vignette=PI/7"                    # the finished picture: the look of every preset, sharpened, a soft vignette
MOST_HEIGHT = 2160                                     # held to 1080 lines by quality_gate.cap since 2026-12-31 (user: a quarter of the data)
TITLE_Y = onscreen.LOW_Y
MOST_ZOOM, PUSH = 1.03, .02                            # the picture fills the height at 1.00x: 1.03 only on the drop's three frames, a push of at most 1.02 in Act 1 (user, 2026-12-30)
CLOSE, WAIST, CROWDED = .42, .32, .6                   # face height as a share of the picture: over CLOSE it is a tight close-up and never used, up to WAIST clothes, hands and room are seen; more tight shots than CROWDED: the footage itself is zoomed in
TAIL = -.05                                            # seconds: it stops just before the last bass hit, in the middle of the movement, and the first picture follows (user, 2026-12-31: an endless loop, no fade to black)
PACE, RAMP, RAMP_PACE, POWER_PACE = .65, 1.2, .45, .7  # speed of Act 1, its last seconds, their speed, speed of Act 2
OPEN_MOST, STILL_MOST, STILL = 2.2, 1.8, 1.0; OPEN_SHOTS = 3         # seconds one shot of Act 1 may stay, a nearly still one, and what counts as still (user, 2026-12-30: people swipe on a slow opening)
CUT_MIN, CUT_MAX = .65, 1.10                           # seconds between the cuts of Act 2
SHAKE, BLOOM = ((24, -15), (-13, 9), (6, -4)), (.85, .4)      # pixels of a 1080 picture, damped over three frames of 1/30 s; strength over two
MANIFEST = ROOT / "assets/audio/audio_manifest.json"

# ---------------------------------------------------------------- music and timing
def tracks(moods, need=7.5):
    """Saved songs of these moods with enough left after the drop, best first: mood order, then no silent wait before the drop."""
    if not MANIFEST.exists(): return []
    T = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"]
    ok = [(k, t) for k, t in T.items() if t["mood"] in moods and (ROOT / k).exists() and t["duration"] - t["drop_timestamp"] >= need]
    return sorted(ok, key=lambda q: (moods.index(q[1]["mood"]), q[1]["drop_timestamp"] < 7, -q[1]["duration"]))

@lru_cache(maxsize=None)
def on_hits(k, most=9):
    """Does every cut of Act 2 land on a real kick or snare of this song (within 0.05 s)?"""
    t = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"][k]; cuts, _ = cut_times(ROOT / k, t["drop_timestamp"], t["bpm"], most); return len(cuts) > most and beat_map.off_beat(ROOT / k, cuts) <= .05

def song(moods, number, kind=None, vibe=None):
    """The song of an edit: one that may be used with a credit where there is one with a hit for every cut (they take turns), else one of the account's own sounds.
    With the kind of edit (nearr: romance, lumacue: power) only a song of the right feeling, None when there is none (vibe_matcher)."""
    if kind:
        import vibe_matcher
        room = lambda k, t: t["drop_timestamp"] >= 7 and t["duration"] - t["drop_timestamp"] >= 7.5; return vibe_matcher.match(kind, vibe, only=lambda k, t: room(k, t) and on_hits(k)) or vibe_matcher.match(kind, vibe, only=room)
    import mood_matcher
    T = [(k, t) for k, t in tracks(moods) if t["drop_timestamp"] >= 7]
    if mood_matcher.safe_first():
        free = [(k, t) for k, t in T if t.get("licence") and on_hits(k)]; best = [k for k, t in free if t["mood"] == free[0][1]["mood"]]
        if best: return mood_matcher.turn(best)
    own = [k for k, t in T if t["mood"] == moods[0] and not t.get("licence")]; return own[number % len(own)] if own else T[0][0] if T else "auto"

def settle(shots, lengths):
    """Moves each shot of Act 2 by up to 0.7 s inside its own camera shot, so that its action starts on the cut and has come to rest before the next one: no cut through the middle of a movement."""
    out = []
    for q, seconds in zip(shots, lengths):
        need = seconds * POWER_PACE; spare = min(.7, q.get("hold", 0) - need - .1)
        if spare < .15: out.append(q); continue
        F = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32) for f in decode(proxy(q["source"]), q["t"], need + spare + .1, 24, 240, 136)]
        if len(F) < int((need + spare) * 24) - 2: out.append(q); continue
        D = np.array([0.0] + [float(np.abs(a - b).mean()) for a, b in zip(F, F[1:])]); L = np.array([cv2.Laplacian(f, cv2.CV_32F).var() for f in F]); top = D.max() + 1e-6; n = int(need * 24); best = (1e9, 0)
        for i in range(0, int(spare * 24) + 1):
            if L[i] < .75 * L[0] or i + n >= len(D) + 1: continue          # a smeared first frame is worse than any end
            end = D[max(i, i + n - 4):i + n].mean() / top; hit = D[i:i + 8].max() / top if n > 8 else 0; best = min(best, (end - .5 * hit + .25 * i / 24, i))
        i = best[1] if best[0] < 1e9 else 0; out.append({**q, "t": round(q["t"] + i / 24, 3), "hold": round(q["hold"] - i / 24, 3)})
    return out

def cut_times(path, drop, bpm, most=9):
    """([the drop, then a cut on the strongest kick or snare 0.65 to 1.10 s later, again and again], the cuts that sit on a strong snare)."""
    K, S = beat_map.kicks(path), beat_map.snares(path); near = [q for q in K if abs(q[0] - drop) <= .12]
    if near: drop = max(near, key=lambda q: q[1])[0]
    end = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True).stdout)
    beat = 60 / max(60.0, bpm); cuts, strong = [drop], []; after = sorted((s for t, s in S if t > drop + .1), reverse=True); line = max(4.0, after[len(after) // 4]) if after else 99
    while len(cuts) <= most:
        lo, hi = cuts[-1] + CUT_MIN, cuts[-1] + CUT_MAX; window = [(s, t) for t, s in K + S if lo <= t <= hi]
        new = max(window)[1] if window else cuts[-1] + min(max(beat * 2 if beat * 2 <= CUT_MAX else beat, CUT_MIN), CUT_MAX)
        if new > end - .2: break
        if any(abs(t - new) < .04 and s >= line for t, s in S): strong.append(round(new, 3))
        cuts.append(round(new, 3))
    return cuts, strong

def last_hit(path, cuts):
    """The cuts, the last one moved to the strongest kick that can end the last shot. Without a kick there it stays on its beat."""
    a = cuts[-2]; near = [(s, t) for t, s in beat_map.kicks(path) if a + CUT_MIN <= t <= a + CUT_MAX]
    return [*cuts[:-1], round(max(near)[1], 3)] if near else cuts

# ---------------------------------------------------------------- pictures
def probe(src):
    q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(src)], capture_output=True, check=True).stdout)["streams"][0]
    a, b = q["r_frame_rate"].split("/"); return q["width"], q["height"], float(a) / float(b)

def decode(src, start, dur, fps, w, h, vf=""):
    n = w * h * 3; p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-an", "-vf", ",".join(x for x in (f"fps={fps}", vf, f"scale={w}:{h}:flags={SWS}") if x), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=n * 4)
    try:
        while len(b := p.stdout.read(n)) == n: yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    finally: p.kill(); p.wait()                                              # a caller may stop early

LOCK = threading.Lock()
def proxy(src):
    with LOCK: return _proxy(src)                                          # two shots of one file can be prepared at once

@lru_cache(maxsize=None)
def _proxy(src):
    """A small copy to measure on, so that the big file is decoded once and not for every question. The edit itself always uses the original."""
    src = Path(src); f = ROOT / f"work/{src.stem}.small.mp4"; f.parent.mkdir(exist_ok=True)
    if not f.exists() or f.stat().st_mtime < src.stat().st_mtime:
        t = f.with_suffix(".part.mp4"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-an", "-vf", "fps=30,scale=960:-2:flags=area", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-g", "15", str(t)], check=True); t.replace(f)
    return f

@lru_cache(maxsize=None)
def finder(w, h, thread): return cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (w, h), .6)

def halation(img):
    """Soft warm bloom around the bright parts, lightly."""
    h, w = img.shape[:2]; small = cv2.resize(img, (270, max(2, round(270 * h / w))), interpolation=cv2.INTER_AREA).astype(np.float32); l = small @ np.float32([.114, .587, .299])
    glow = cv2.GaussianBlur(small * np.clip((l - 165) / 80, 0, 1)[..., None], (0, 0), 7) * np.float32([.8, .92, 1.12])
    glow = cv2.resize(np.clip(glow * .35, 0, 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_LINEAR)
    return 255 - cv2.multiply(255 - img, 255 - glow, scale=1 / 255)                  # screen blend

def font(names, size):
    from PIL import ImageFont
    for f in names:
        for p in (Path(f), FONTS / f, Path("C:/Windows/Fonts") / f, Path("/usr/share/fonts/truetype/liberation") / f):
            if p.exists(): return ImageFont.truetype(str(p), size)
    return ImageFont.truetype(str(FONT), size)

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

def title_layer(title, at=TITLE_Y):
    """The line of an edit, read at one glance: a sentence in one or two rows of about the same width. Never above y 16% or below 70%."""
    from PIL import Image, ImageDraw
    T = onscreen.quiet(title).split(); size = int(56 * U); most = (1 - 2 * onscreen.SIDE) * W; f = lambda: font(["Montserrat-Black.ttf"], size); wide = lambda q: f().getlength(" ".join(q))
    rows = lambda: [T] if len(T) < 2 or wide(T) <= most * .8 else min(([T[:i], T[i:]] for i in range(1, len(T))), key=lambda q: max(map(wide, q)))
    while size > 38 * U and max(map(wide, rows())) > most: size -= 2
    L = [" ".join(q) for q in rows() if q]; n = len(L); step = 1.28 * size; half = n * step / 2; y = min(max(at * H, onscreen.TOP * H + half), onscreen.BOTTOM * H - half - 12 * U) - half + step / 2
    ink = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ink)
    for i, row in enumerate(L): d.text((W / 2, y + i * step), row, font=f(), fill=(255, 255, 255, 255), anchor="mm")
    return glowing(ink, 11 * U, .4, .55)

def is_cut(a, b):
    """Two small grey pictures from different camera shots? Dark scenes too, where the brightness hardly changes."""
    a, b = a.astype(np.float32), b.astype(np.float32); d = np.abs(a - b).mean()
    return d > 26 or (d > 5 and np.corrcoef(a.ravel(), b.ravel())[0, 1] < .45)

def fit(q):
    """How well a shot is framed, 0 to 1: medium to full-body shots first, a tight face last (user, 2026-12-30)."""
    t = q["tall"]
    return .5 if not t else 0.0 if t > CLOSE else .7 if t < .05 else 1.0 if t <= WAIST else 1.0 - .6 * (t - WAIST) / (CLOSE - WAIST)

def zoomed(pool):
    """Is this footage already blown up? True when most shots with a face are tight or have the head cut off."""
    F = [q for q in pool if q["tall"]]; return len(F) >= 5 and sum(q["tall"] > CLOSE or q["top"] < -.05 for q in F) > CROWDED * len(F)

def tight_share(src, a, b, first=2.0):
    """(share of the time between a and b in which a face fills the picture, the same for the first two seconds)."""
    src = proxy(src); sw, sh, _ = probe(src); w, h = 640, int(640 * sh / sw / 2) * 2; det = finder(w, h, threading.get_ident()); near = []
    for f in decode(src, a, max(.5, b - a), 3, w, h):
        found = det.detect(f)[1]; near.append(found is not None and max(q[3] for q in found) / h > CLOSE)
    n = max(1, int(first * 3)); return (float(np.mean(near)), float(np.mean(near[:n]))) if near else (0.0, 0.0)

def seen_share(src, a, b):
    """The share of the time between a and b in which any face can be seen."""
    src = proxy(src); sw, sh, _ = probe(src); w, h = 640, int(640 * sh / sw / 2) * 2; det = finder(w, h, threading.get_ident()); n = [det.detect(f)[1] is not None for f in decode(src, a, max(.5, b - a), 4, w, h)]
    return float(np.mean(n)) if n else 0.0

def track(src, start, dur):
    """The biggest face, ten times a second: (crop centre x, smoothed; top of the hair; chin; face height), the last three as shares of the picture or None."""
    src = proxy(src); sw, sh, _ = probe(src); w, h = 640, int(640 * sh / sw / 2) * 2; det = finder(w, h, threading.get_ident()); xs, tops, chins, tall = [], [], [], []; last = None
    for f in decode(src, start, max(.2, dur), 10, w, h):
        found = det.detect(f)[1]
        if found is None: xs.append(np.nan); continue
        big = max(found, key=lambda q: q[2] * (1.5 if last is not None and abs(q[0] + q[2] / 2 - last) < .1 * w else 1))      # stay with the same person
        last = big[0] + big[2] / 2; xs.append(last / w); tops.append((big[1] - .28 * big[3]) / h); chins.append((big[1] + big[3]) / h); tall.append(big[3] / h)
    xs = np.array(xs or [np.nan], np.float64); ok = np.flatnonzero(~np.isnan(xs))
    if not len(ok): return np.full(len(xs), .5), None, None, None
    x = np.interp(np.arange(len(xs)), ok, xs[ok]); x = np.full(len(x), np.median(x)) if np.ptp(x) < .03 else np.convolve(np.pad(x, 4, mode="edge"), np.ones(9) / 9, "valid")
    return x, float(np.median(tops)), float(np.median(chins)), float(np.median(tall))

def real_fps(src, start, dur):
    """How many different pictures a second there are: a 24 fps film is often uploaded at 60."""
    _, _, fps = probe(src)
    if fps < 45: return fps
    F = list(decode(src, start, min(dur, .8), fps, 160, 90)); D = [np.abs(a.astype(np.int16) - b).mean() for a, b in zip(F, F[1:])]
    return fps * float(np.mean(np.array(D) > .15 * np.percentile(D, 90))) if len(D) > 8 else fps      # a repeated picture hardly differs at all

def lift(src, t):
    """Gamma for this shot: a dark scene is opened up a little before the contrast goes on."""
    f = next(iter(decode(proxy(src), t, .2, 10, 160, 90)), None); m = 90 if f is None else float(f.mean())
    return float(np.clip(1.0 + (70 - m) / 140, .97, 1.3))

def bars(src, start, dur):
    """(top, bottom) black bars of this one shot as shares of the picture: every shot of a scene pack can have its own, and the picture may drift, so the biggest one counts. A dark scene has no hard edge and is left alone."""
    tops, ends = [], []
    for f in decode(proxy(src), start, max(.4, min(dur, 3.0)), 8, 480, 540):
        rows = np.percentile(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), 95, axis=1)
        for side, r in ((tops, rows), (ends, rows[::-1])):
            n = int(np.argmax(r > 18)) if (r > 18).any() else 0; side.append(n if 0 < n < 100 and r[max(0, n - 3)] < 8 and r[n + 2] - r[max(0, n - 3)] > 15 else 0)      # black, then a picture within a few rows
    def share(v):
        m = max(v, default=0); return (m + 2) / 540 if m >= 1 else 0.0
    return share(tops), share(ends)

def play(src, start, seconds, speed, hold, invent=False, whole=False):
    """`seconds` of slow motion as finished 60 fps frames (30 different ones a second, each shown twice), only the strip of picture the crop needs. New in-between frames are made where the footage has too few, or always (invent).
    Yields (frame, crop centre in that strip, extra move down that keeps the hair in the picture as the zoom grows)."""
    sw, sh, _ = probe(src); need = min(seconds * speed, hold); x, top, _, _ = track(src, start, need); up, down = bars(src, start, need); y0 = int(up * sh / 2) * 2; full = sh; sh = int((sh - y0 - down * sh) / 2) * 2; top = top if top is None else (top * full - y0) / sh; cw = sw if whole else min(sw, sh * W / H)      # whole: the wide picture as it is, for a letterboxed edit
    lo = int(max(0, x.min() * sw - cw / 2 - 8)) // 2 * 2; hi = min(sw, int(x.max() * sw + cw / 2 + 8) // 2 * 2); lo, hi = max(0, min(lo, int(sw - cw) // 2 * 2)), max(hi, int(cw) // 2 * 2 + 2); hi = min(hi, sw)
    smooth = invent or real_fps(src, start, need) * speed < 27
    chain = [f"crop={hi - lo}:{sh}:{lo}:{y0}"] + (["mpdecimate=max=4"] if smooth else []) + [f"setpts=(PTS-STARTPTS)/{speed}"] + ([f"minterpolate=fps={FOOT}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none"] if smooth else [f"fps={FOOT}"]) + [GRADE.format(gamma=lift(src, start))]
    wide, high = hi - lo, sh
    if smooth and sh > H: wide, high = int(wide * H / sh / 2) * 2, H; chain.insert(1, f"scale={wide}:{high}:flags={SWS}")      # new frames are drawn at the finished size: from 4K that is all there is to see
    n = int(round(seconds * FPS)); size = wide * high * 3; extra = min(.35, max(0.0, hold - need))
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{need + extra:.3f}", "-i", str(src), "-an", "-vf", ",".join(chain), "-sws_flags", SWS, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size)
    last = None
    try:
        for i in range(n):
            b = p.stdout.read(size) if i % (FPS // FOOT) == 0 else b""
            if len(b) == size: last = np.frombuffer(b, np.uint8).reshape(high, wide, 3)
            if last is None: raise SystemExit("A shot could not be read.")
            yield last, (float(np.interp(i * speed * 10 / FPS, np.arange(len(x)), x)) * sw - lo) / (hi - lo), top
    finally: p.kill(); p.wait()

def boxed_frame(fr, zoom, dx=0, dy=0):
    """The whole wide picture in the middle of black (user, 2027-01-01). The zoom and the shake move the picture behind its frame, which stands still; a cinema picture is lower, never cropped at the sides."""
    y0, y1 = (int(round(v * H)) // 2 * 2 for v in onscreen.BOX); tall = min(y1 - y0, int(W * fr.shape[0] / fr.shape[1] / 2) * 2); y0 = (H - tall) // 4 * 2; img = np.zeros((H, W, 3), np.uint8)
    img[y0:y0 + tall] = halation(look.reframe(fr, .5, min(MOST_ZOOM, zoom), dx=dx * .3, dy=dy * .3, size=(W, tall))); return img

def shot_frame(fr, cx, top, zoom, dx=0, dy=0):
    """The finished 9:16 picture of one frame: zoomed around the face without ever cutting the hair, then sharpened."""
    zoom = min(MOST_ZOOM, zoom); keep = 0.0
    if top is not None: keep = float(np.clip((.03 - (.42 + (top - .42) * zoom)) * H, 0, .42 * (zoom - 1) * H))
    img = look.reframe(fr, cx, zoom, dx=dx, dy=dy + keep)      # colour and sharpness come at the end, on the finished picture (FILM)
    return halation(img)

def bloom(img, k):
    """A soft white halation burst: the picture's own light spreads for a frame or two."""
    small = cv2.GaussianBlur(cv2.resize(img, (270, 480), interpolation=cv2.INTER_AREA), (0, 0), 14); glow = cv2.resize(small, (W, H)).astype(np.float32) * 1.35 + 22
    return np.clip(255 - (255 - img.astype(np.float32)) * (1 - np.clip(glow, 0, 255) / 255 * k), 0, 255).astype(np.uint8)

# ---------------------------------------------------------------- render
def stay(q): return min(max(.8, q.get("hold", 4) / PACE), STILL_MOST if q.get("moves", 2) < STILL else OPEN_MOST)      # the longest this shot may be on screen in Act 1

ORDER = {"approach": 0, "hands": 0, "wide": 0, "side": 1, "hurt": 2, "face": 2, "eyes": 3}      # the build-up closes in: approach, side profile, bruised face, eyes (user, 2026-12-30)

def angles(one, label):
    """Act 1 as 3 or 4 shots that differ in angle, in the order that closes in on the eyes. A fifth, or an angle seen before, only when the others do not last 7 s."""
    lasts = lambda qs: sum(min(OPEN_MOST if q["moves"] >= STILL else STILL_MOST, (q["hold"] + q["t"] - q["from"]) / PACE) for q in qs)
    same = lambda a, b: label(a) == label(b) if label(a) and label(b) else a["part"] == b["part"] and abs((a["tall"] or 0) - (b["tall"] or 0)) < .04      # without a name for the angle: the same scene at the same distance
    got = []
    for q in one:
        if len(got) < 4 and not any(same(q, o) for o in got): got.append(q)
    for q in one:
        if len(got) < OPEN_SHOTS or len(got) < 5 and lasts(got) < 7:
            if not any(q is o for o in got): got.append(q)
    got.sort(key=lambda q: (ORDER.get(label(q), 2), q["tall"] or 0))
    if got and got[0]["moves"] < STILL:                                     # a still face does not open the video
        i = max(range(len(got)), key=lambda i: got[i]["moves"]); got.insert(0, got.pop(i))
    return got

def spread(parts, act1):
    """The shots of Act 1, none on screen too long. Too few of them: what is left of a long shot comes back later, closer, after another shot."""
    parts = [dict(q) for q in parts]
    while sum(map(stay, parts)) < act1:
        spare = [(q["hold"] / PACE - stay(q), i) for i, q in enumerate(parts) if q.get("hold", 4) / PACE - stay(q) >= .8] if len(parts) < 7 else []
        if not spare: break
        i = max(spare)[1]; q = parts[i]; used = stay(q) * PACE; later = {**q, "t": round(q["t"] + used, 3), "hold": round(q["hold"] - used, 3), "close": True}; q["hold"] = round(used, 3)
        if i == len(parts) - 1 and i: parts[i] = later; parts.insert(i - 1, q)
        else: parts.insert(i + 2, later)
    return parts

def opening(parts, act1, beats):
    """[(shot, seconds)] that fill Act 1. Cuts fall on a beat; no shot runs past its own camera cut or stays too long."""
    room = [stay(q) for q in parts]; out, at = [], 0.0
    for i, q in enumerate(parts):
        rest = len(parts) - i - 1
        if not rest: out.append((q, act1 - at)); break
        ideal = at + min(room[i], (act1 - at) * room[i] / sum(room[i:])); ideal = max(ideal, act1 - sum(room[i + 1:])); near = [b for b in beats if at + 1.0 <= b <= min(at + room[i], act1 - 1.0 * rest) and b >= act1 - sum(room[i + 1:])]
        cut = min(near, key=lambda b: abs(b - ideal)) if near else ideal; out.append((q, cut - at)); at = cut
    return out

def tail_of(shots):
    """How many shots at the end come from other films (tools/endings.py)."""
    return next((i for i, q in enumerate(reversed(shots)) if not q.get("end")), len(shots))

def render(p, plan_name, t0=None, preview=False):
    t0 = t0 or time.time(); out = Path(p.get("out", f"output/kdrama/{plan_name}.mp4")); out = out if out.is_absolute() else ROOT / out; out.parent.mkdir(parents=True, exist_ok=True); work = ROOT / "work"; work.mkdir(exist_ok=True)
    path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q
    moods = p.get("moods", ["high_tension", "phonk_hype", "emotional_slowed"]); T = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"]
    if p.get("music", "auto") != "auto": key = p["music"]
    else:
        import vibe_matcher
        key = song(moods, 0, p.get("world") or "nearr", p.get("vibe"))         # only a verified song of the right feeling
        if not key: raise SystemExit(vibe_matcher.NO_SONG)
    t = T[key]; cuts, strong = cut_times(path(key), t["drop_timestamp"], t["bpm"], p.get("most", 9)); drop = cuts[0]
    if len(cuts) - 1 < 6: raise SystemExit(f"{Path(key).name} leaves room for only {len(cuts) - 1} shots after its drop; pick another song.")
    setup = p["setup"] if isinstance(p["setup"], list) else [{"source": p["setup"]["source"], "t": p["setup"]["start"], "hold": 9}]      # an older plan had one long scene
    act1 = float(np.clip(p.get("act1", 8.0), 7, 10)); 
    several = len({(str(q["source"]), q["t"]) for q in setup})
    if several < OPEN_SHOTS: raise SystemExit(f"Act 1 has {several} different shots; it needs {OPEN_SHOTS}, or one of them stays on screen too long.")
    act1 = min(act1, max(7.0, sum(map(stay, setup)))); setup = spread(setup, act1);      # a shorter build-up is better than a shot that comes back
    act1 = int(min(act1, drop, sum(map(stay, setup))) * FPS) / FPS; offset = drop - act1; shots = p["shots"][:len(cuts) - 1]
    if len(shots) < 6: raise SystemExit(f"Only {len(shots)} close-ups; this style needs 6 to 9.")
    cuts = last_hit(path(key), cuts[:len(shots) + 1]); lengths = [b - a for a, b in zip(cuts, cuts[1:])]; lengths[-1] += TAIL
    late = beat_map.off_beat(path(key), cuts); edges = np.round((act1 + np.concatenate([[0], np.cumsum(lengths)])) * FPS).astype(int); total = edges[-1] / FPS; n1 = int(edges[0])
    box = tuple(int(round(v * H)) // 2 * 2 for v in onscreen.BOX) if routing.letterbox(p) else None; shape_ = (lambda fr, cx, top, zoom, dx=0, dy=0: boxed_frame(fr, zoom, dx, dy)) if box else shot_frame
    home = branding.channel_of(p); line = routing.title(p.get("title"), p.get("vibe"), home); pic, tx, ty = title_layer(line, onscreen.BOXED["title"] if box else float(p.get("title_y", TITLE_Y))) if line else (None, 0, 0); until = onscreen.gone(act1); mark = branding.mark(p)
    silent = work / f"{out.stem}_v.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", FILM, "-sws_flags", SWS, *master(), str(silent)], stdin=subprocess.PIPE)
    film = onscreen.Loop(lambda img: enc.stdin.write(np.ascontiguousarray(img).tobytes()), box=box)
    def write(img):
        if mark is not None: look.paste(img, mark, W / 2, (onscreen.UNDER_Y if box else onscreen.HANDLE_Y) * H)
        film.add(img)
    from concurrent.futures import ThreadPoolExecutor
    ahead = ThreadPoolExecutor(2)                                          # the next pictures are prepared while the last ones are drawn
    # Act 1: slow, then slower for the last 1.2 s
    i = 0; peak = None; starts = []; acts = opening(setup, act1, [b - offset for b in beat_map.beats(path(key))["beat_times"]]); ends = [min(n1, int(round(e * FPS))) for e in np.cumsum([x for _, x in acts])]; ends[-1] = n1; longest = max(b - a for a, b in zip([0, *ends], ends)) / FPS
    if longest > OPEN_MOST + 1.5 / FPS: raise SystemExit(f"A shot of Act 1 would stay {longest:.1f} s; the most is {OPEN_MOST} s.")
    todo = []
    for k, (q, _) in enumerate(acts):
        n = ends[k] - i; starts.append(round(i / FPS, 3)); hold = q.get("hold", 9); near, push = 1.0, PUSH
        ramp = min(int(RAMP * FPS), n) if k == len(acts) - 1 else 0; pieces = [(q["t"], n - ramp, PACE, hold), (q["t"] + (n - ramp) / FPS * PACE, ramp, RAMP_PACE, hold - (n - ramp) / FPS * PACE)]
        todo += [(q, start, frames, pace, room, i, n, near, push) for start, frames, pace, room in pieces if frames > 0]; i = ends[k]
    i = 0; slow = lambda k: ahead.submit(lambda q, start, frames, pace, room, *_: list(play(path(q["source"]), start, frames / FPS, pace, max(.2, room), pace == RAMP_PACE, bool(box))), *todo[k]) if k < len(todo) else None
    waiting = [slow(0), slow(1)]
    for k, (*_, first, n, near, push) in enumerate(todo):
        frames = waiting.pop(0).result(); waiting.append(slow(k + 2))
        for fr, cx, top in frames: img = shape_(fr, cx, top, near + push * (i - first) / max(1, n)); pic is None or onscreen.draw(img, pic, tx + pic.shape[1] / 2, ty + pic.shape[0] / 2, i / FPS, until); write(img); i += 1
    del frames
    # Act 2: hard cuts, each on a sharp frame
    ready = lambda k: ahead.submit(lambda: list(play(path(shots[k]["source"]), shots[k]["t"], int(edges[k + 1] - edges[k]) / FPS, POWER_PACE, shots[k].get("hold", 9), whole=bool(box)))) if k < len(shots) else None
    coming = ready(0)
    for k in range(len(shots)):
        frames = coming.result(); coming = ready(k + 1); n = int(edges[k + 1] - edges[k]); hit = 2 if k == 0 else 1 if any(abs(cuts[k] - s) < .02 for s in strong) else 0
        for f, (fr, cx, top) in enumerate(frames):
            beat = f * FOOT // FPS; zoom = 1 + (MOST_ZOOM - 1) * (1 - beat / 3) if hit == 2 and beat < 3 else 1.0
            img = shape_(fr, cx, top, zoom, *((q * U for q in SHAKE[f * FOOT // FPS]) if hit == 2 and f * FOOT // FPS < len(SHAKE) else (0, 0)))
            if hit and f * FOOT // FPS < len(BLOOM): img = bloom(img, BLOOM[f * FOOT // FPS] * (1 if hit == 2 else .55))
            if box: img[:box[0]] = 0; img[box[1]:] = 0                  # the light of the bloom stays inside the picture
            if peak is None and k == 0 and f >= .4 * FPS: peak = img.copy()
            write(img)
    film.close(); enc.stdin.close()
    if enc.wait(): sys.exit("ffmpeg failed")
    # sound: the song alone, its build-up under Act 1 (words cannot be slowed to 0.65x without sounding wrong)
    N = int(round(total * mixer.SR)); sound = np.zeros((N, 2), np.float32)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path(key)), "-vn", "-af", "bass=g=3:f=90", "-ac", "2", "-ar", str(mixer.SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    track_ = np.frombuffer(raw, np.float32).reshape(-1, 2).copy(); track_ /= max(1e-4, np.percentile(np.abs(track_), 99.5)); track_ *= .6
    a = int(round(offset * mixer.SR)); lead = max(0, -a); part = track_[max(0, a):max(0, a) + N - lead]; sound[lead:lead + len(part)] = part
    d = int(round(act1 * mixer.SR)); gain = np.ones(N, np.float32); gain[:d] = mixer.db(-4); r = int(.02 * mixer.SR); gain[d - r:d] = np.linspace(gain[0], 1, r); s = int(.02 * mixer.SR); gain[:s] *= np.linspace(0, 1, s)
    sound *= gain[:, None]
    import dsp, zlib
    hard = [act1 + c - cuts[0] for c in cuts[1:-1] if any(abs(c - s) < .02 for s in strong)]; fx = mixer.effects(dsp.snap(act1, hard, starts[1:], zlib.crc32(out.stem.encode())) + signatures.cue(branding.channel_of(p), act1), total)      # quiet air under the slow cuts, a rise into the drop, one hit on it, a low push on the hardest cuts
    sound = mixer.sidechain(sound, fx, 5.0) + fx                              # the song steps back for the hit and comes straight back
    wav = work / f"{out.stem}.wav"; loud = mixer.finish(sound, wav, loop=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", *tags(p.get("title"), branding.handle(p), p.get("credit")), "-movflags", "+faststart", "-shortest", str(out)], check=True)
    silent.unlink(); wav.unlink()
    if peak is not None: cv2.imwrite(str(out.with_name(out.stem + "_cover.jpg")), peak, [cv2.IMWRITE_JPEG_QUALITY, 92])
    sizes = [probe(path(q["source"])) for q in [*setup, *shots]]
    (work / f"{out.stem}.qa.json").write_text(json.dumps({"subtitles": False, "ui": [{"name": "title", "from": 0, "to": until, "box": [tx / W, ty / H, (tx + pic.shape[1]) / W, (ty + pic.shape[0]) / H]}] if pic is not None else [], "story": [], "gate": "edges", "edge_problems": [], "cuts": starts[1:] + [round(int(e) / FPS, 3) for e in edges[:-1]], "source_height": min(1080 if w >= 1900 else h for w, h, _ in sizes), "preset": "kdrama_velocity", "boxed": bool(box), **({"lead": p["lead"]} if p.get("lead") else {}), **({"ends": n_} if (n_ := tail_of(shots)) else {}), "film": True, "music": key, "off_beat": round(late, 3), "peak": round(act1 + .4, 2), "title": p.get("title", "")}), encoding="utf-8")
    print(f"{total:.1f}s, drop at {act1:.2f}s, {len(setup)} + {len(shots)} shots, none before the drop over {longest:.2f}s, cuts every {min(lengths[:-1]):.2f}-{max(lengths[:-1]):.2f}s, each within {late:.3f}s of a kick or snare, song {Path(key).name}, sound {loud:.1f} LUFS\nDONE {out} in {time.time() - t0:.0f}s", flush=True)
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

def camera_shots(src):
    """[(start, end)] of every camera shot, a touch inside the cuts: PySceneDetect, or our own detector where that is not installed."""
    import shot_slicer
    L = shot_slicer.cuts(src); return [(a + .1, b - .1) for a, b in L if b - a >= .85] if L else own_cuts(src)

def own_cuts(src):
    src = proxy(src); fps = 12; prev = None; cuts = [0]; n = 0
    for i, f in enumerate(decode(src, 0, 600, fps, 160, 90)):
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY); n = i + 1
        if prev is not None and is_cut(prev, g): cuts.append(i)
        prev = g
    return [(a / fps + .1, b / fps - .1) for a, b in zip(cuts, cuts[1:] + [n]) if b / fps - a / fps >= .85]

def sharp_start(src, a, b, need):
    """The best frames to land a cut on, best first, up to three: (time, sharpness there, the share of it that stays while the shot plays, how much the picture moves). Sharpness is measured where the crop will be."""
    fps = 12; x, _, _, _ = track(src, a, b - a); w, h = 960, 540; cw = int(h * W / H); S, D = [], []; prev = None
    for i, f in enumerate(decode(proxy(src), a, b - a, fps, w, h)):
        c = float(np.interp(i * 10 / fps, np.arange(len(x)), x)) * w; lo = int(np.clip(c - cw / 2, 0, w - cw)); g = cv2.cvtColor(f[int(.05 * h):int(.7 * h), lo:lo + cw], cv2.COLOR_BGR2GRAY)
        S.append(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), .8), cv2.CV_64F).var() / max(8.0, g.std()) ** 2 * 1000); small = cv2.resize(f, (64, 36)).astype(np.int16); D.append(0 if prev is None else np.abs(small - prev).mean()); prev = small
    if not S: return [(a, 0.0, 0.0, 99.0)]
    S, D = np.array(S), np.array(D); n = max(1, int(need * fps)); last = max(1, len(S) - n)
    value = [S[i] * (.5 + .5 * S[i:i + n].min() / max(1e-6, S[i])) for i in range(last)]; picks = []
    for i in np.argsort(value)[::-1]:
        if len(picks) < 3 and value[i] >= .6 * max(value) and all(abs(i - j) > .25 * fps for j in picks): picks.append(int(i))
    return [(round(a + i / fps, 3), float(S[i]), float(np.percentile(S[i:i + n], 20) / max(1e-6, S[i])), float(D[i + 1:i + n + 1].mean() if len(D) > i + 1 else 0)) for i in picks]

def eyes_open(det, src, t):
    """Are the eyes open from this moment on for half a second? None when no face is read (a profile, a far shot)."""
    import mp_vision
    shut = []
    for f in decode(proxy(src), t, .5, 10, 960, 540):
        r = det.detect(mp_vision.image(cv2.cvtColor(f, cv2.COLOR_BGR2RGB)))
        if not r.face_landmarks: continue
        big = max(range(len(r.face_landmarks)), key=lambda k: np.ptp([q.y for q in r.face_landmarks[k]])); b = {c.category_name: c.score for c in r.face_blendshapes[big]}; shut.append((b.get("eyeBlinkLeft", 0) + b.get("eyeBlinkRight", 0)) / 2)
    return None if len(shut) < 2 else bool(max(shut) < .55)

def shot_pool(files, most=36):
    """Every usable camera shot: where to cut in, how sharp, how the face sits in a 9:16 crop. Near-copies of the same angle are left out."""
    import mp_vision
    pool, seen, det = [], [], mp_vision.face_landmarker(faces=2)
    for k, f in enumerate(files):
        for a, b in camera_shots(f):
            picks = sharp_start(f, a, b, CUT_MAX * POWER_PACE); looks = []
            for q in picks:
                looks.append(eyes_open(det, f, q[0]))
                if looks[-1]: break
            best = looks.index(True) if True in looks else 0; (t, sharp, stays, moves), eyes = picks[best], looks[best]; _, top, chin, tall = track(f, t, min(1.0, b - t)); small = next(iter(decode(proxy(f), t, .2, 10, 64, 36)), None)
            if small is None or small.mean() < 12: continue                # black, or a title card on black
            small = small.astype(np.int16); same = next((q for q, o in seen if np.abs(small - o).mean() < 9), None)
            q = {"source": str(f), "part": k, "t": t, "from": round(a, 3), "hold": round(b - t, 3), "sharp": sharp, "stays": stays, "moves": moves, "eyes": eyes, "top": top, "chin": chin, "tall": tall}
            if same is not None:
                if sharp > same["sharp"]: same.update(q)
                continue
            pool.append(q); seen.append((q, small))
    det.close()
    if len(pool) > most: keep = sorted(pool, key=lambda q: -(q["sharp"] * (.3 + 1.7 * fit(q)) * (.3 + q["stays"])))[:most]; pool = [q for q in pool if q in keep]
    limit = .4 * float(np.median([q["sharp"] for q in pool])) if pool else 0
    for q in pool: q["power"] = bool(q["sharp"] >= limit and q["stays"] > .45 and q["eyes"] is not False and (not q["tall"] or q["tall"] <= CLOSE and q["top"] > -.05))      # sharp, steady, and where there is a face: the whole head, not tight, eyes open
    return pool

def sheet(pool, out):
    """One numbered frame for each shot, as it will look when the cut lands on it."""
    tiles = []
    for i, q in enumerate(pool, 1):
        sw, sh, _ = probe(q["source"]); img = next(iter(decode(proxy(q["source"]), q["t"], .3, 8, 300, int(300 * sh / sw / 2) * 2)), None)
        img = np.zeros((168, 300, 3), np.uint8) if img is None else cv2.resize(img, (300, 168)); cv2.rectangle(img, (0, 0), (44, 32), (0, 0, 0), -1); cv2.putText(img, str(i), (5, 25), cv2.FONT_HERSHEY_SIMPLEX, .8, (0, 255, 255), 2, cv2.LINE_AA); tiles.append(img)
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 6); cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]), [cv2.IMWRITE_JPEG_QUALITY, 88]); return out

def tiles(pool):
    """One wide picture of each shot for the character gate, the whole frame with its bars."""
    out = []
    for q in pool:
        sw, sh, _ = probe(q["source"]); img = next(iter(decode(proxy(q["source"]), q["t"], .3, 8, 640, int(640 * sh / sw / 2) * 2)), None); T = np.zeros((360, 640, 3), np.uint8)
        if img is not None: h = min(360, img.shape[0]); y = (360 - h) // 2; T[y:y + h] = img[(img.shape[0] - h) // 2:][:h]
        out.append(T)
    return out

def good(q): return q["sharp"] * fit(q) * (.4 + q.get("rate", 60) / 100) * (1 if q.get("clean", True) else .3)      # sharp, well framed and strong (tools/scene_indexer.py)

def two_acts(pool, seen, most=9, couple=False, gone=(), sequencer=None):
    """(Act 1 shots, Act 2 shots, height of the title). The vision director's picks where they are sharp and well framed, filled up by measurement. Act 1 never shares a shot with Act 2.
    sequencer(before the drop, after it): puts the chosen shots into the order of a story (plan()); it returns both lists, and may leave shots out."""
    pick = lambda key: [pool[n - 1] for n in (seen or {}).get(key, []) if n <= len(pool)]
    crowd = (seen or {}).get("people", []); star = characters.lead(crowd, (seen or {}).get("act2", [])); mine = {id(pool[n - 1]) for n in star["shots"] if n <= len(pool)} if star else set(); else_ = {id(pool[n - 1]) for q in crowd if q is not star for n in q["shots"] if n <= len(pool)} if star else set()
    text = {id(q) for q in pick("text_shots")} | {id(q) for q in pool if (q["tall"] or 0) > CLOSE} | {id(q) for q in pick("too_close") if not q["tall"]}; clean = [q for q in pool if id(q) not in text]
    two = [q for q in {id(q): q for q in pick("act2") + pick("spare") + pick("world")}.values() if q["power"] and id(q) not in text]; one = [q for q in pick("act1") if id(q) not in text and q["hold"] + q["t"] - q["from"] >= 1.0]
    if star and couple:                                                    # a love story has two of them: the partner is the other one who is seen most
        near = max((q for q in crowd if q is not star), key=lambda q: len(q["shots"]), default=None); else_ -= {id(pool[n - 1]) for n in near["shots"] if n <= len(pool)} if near else set()
    else_ |= {id(pool[i]) for i in gone}; clean = [q for q in clean if id(q) not in else_]; one = [q for q in one if id(q) not in else_]; two = [q for q in two if id(q) not in else_]      # one character (or one couple) from the first to the last shot (user, 2026-12-31)
    best = sorted((q for q in clean if q["power"]), key=lambda q: -good(q))
    if not seen: quiet = sorted((q for q in clean if q["tall"]), key=lambda q: q["moves"] - 3 * q["hold"])[:3]; one = sorted(quiet, key=lambda q: (q["part"], q["t"]))
    for q in best:
        if len(two) >= most: break
        if q not in two and q not in one: two.append(q)
    two = two[:most]; one = [q for q in one if q not in two]      # a shot without a face may build up too (user, 2027-01-01)
    if star: one = [q for q in one if id(q) not in else_]                  # the build-up belongs to the person the drop lands on
    if two: hero = max([q for q in two[:6] if id(q) in mine] or two[:6], key=good); two.remove(hero); two.insert(0, hero)      # the drop lands on the sharpest shot that still shows the body
    one = sorted((q for q in one if (q["chin"] or 0) < .73), key=lambda q: (q["chin"] or 0) > .62) or one      # the line stands under the chin, so shots with a high enough face come first
    world = pick("world"); rest = [q for q in clean if q not in two and q not in one and q not in world and (q["chin"] or 0) < .73 and min((abs(q["t"] - o["t"]) for o in two if o["part"] == q["part"]), default=99) > 4]      # not from a place of Act 2
    for q in sorted(rest, key=lambda q: (id(q) in else_, not q.get("clean", True), fit(q) < 1, -(q.get("rate", 60) // 15), q["moves"])):      # the stronger one first (scene_indexer)
        if len(one) >= 8: break
        one.append(q)
    if sequencer and len(one) < OPEN_SHOTS + 2:                             # one lead leaves fewer shots: those close in time to a shot of Act 2 may build up as well, when they are not the same shot
        near = [q for q in clean if not any(q is o for o in [*two, *one, *world]) and (q["chin"] or 0) < .77 and q["hold"] + q["t"] - q["from"] >= 1.0 and min((abs(q["t"] - o["t"]) for o in two if o["part"] == q["part"]), default=99) > 1]
        one += sorted(near, key=lambda q: (not q.get("clean", True), fit(q) < 1, -(q.get("rate", 60) // 15), q["moves"]))[:8 - len(one)]
    named = {id(pool[n - 1]): a for n, a in (seen or {}).get("angles", {}).items() if n <= len(pool)}; 
    def label(q):                                                          # "eyes" is measured: the model says it about any near face
        a, near = named.get(id(q)), (q["tall"] or 0) >= .55
        return "eyes" if near and a in (None, "face", "eyes") else "face" if a == "eyes" else a
    if sequencer: one, two = sequencer(one, two)
    else: one = angles(one, label)
    slim = lambda q, whole=False: {"source": q["source"], "t": q["from"] if whole else q["t"], "hold": round(q["hold"] + (q["t"] - q["from"] if whole else 0), 3), **({"moves": round(q["moves"], 2)} if whole else {})}
    return [slim(q, True) for q in one], [slim(q) for q in two], TITLE_Y

def words_of(f):
    subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), "--lang", "en"], cwd=ROOT, check=True, capture_output=True)
    return [w for q in json.loads((ROOT / f"work/{Path(f).stem}.json").read_text(encoding="utf-8"))["segments"] for w in q["words"]]

PACK = re.compile(r"scene ?packs?|twixtor|clips? (?:for|to) edit|editing clips|logo-?less", re.I)      # made for editors: many scenes, no subtitles
NOT_A_SCENE = re.compile(r"trailer|teaser|preview|예고|interview|behind|making of|reaction|review|recap|explained|eng ?sub|with sub|hot scenes?|\bamv\b|\bfmv\b|#shorts", re.I)

def found(cfg, channel, most=10):
    """Uploads for the channel's queries and their scenepacks, then the official channels. Metadata only.
    Official uploads carry the studio's logo and often subtitles, which rules them out, so other uploads are tried first."""
    got = {}; c = cfg["channels"][channel]; official_names = cfg.get("official_channels", {})
    queries = c["queries"]
    targets = [(f"ytsearch12:{q}", None, 12) for q in queries] + [(f"{u}/search?query={q.replace(' ', '+')}", n, 3) for n, u in official_names.items() for q in c.get("shows", [])]
    for target, official, end in targets:
        _, out, err = ytdlp("--flat-playlist", "--dump-json", "--ignore-errors", "--no-warnings", "--playlist-end", str(end), target, timeout=150, cookies=CI)
        if not out.strip() and outcome.reason(err): print(f"search refused: {err.strip()[-200:]}")
        for line in out.splitlines():
            try: v = json.loads(line)
            except ValueError: continue
            name = v.get("title") or ""; low = name.lower()
            if not v.get("id") or not 40 <= (v.get("duration") or 0) <= cfg.get("max_minutes", 20) * 60: continue            # never a full episode
            if NOT_A_SCENE.search(name) or "edit" in low and not PACK.search(name) or not any(w in low for w in c.get("match", [])): continue
            got[v["id"]] = {**v, "query": target.split(":", 1)[1] if target.startswith("ytsearch") else "", "official": bool(official) or (v.get("channel") or "") in official_names}
    return sorted(characters.order(got.values(), channel, c.get("match", [])), key=lambda v: (v["official"], not PACK.search(v.get("title") or ""), -(v.get("view_count") or 0)))[:most]      # scene packs first

def spares(pool, setup, shots, most=4):
    """Good shots that no act uses, for the critic to swap in (tools/critic_loop.py)."""
    used = {(q["source"], round(q["t"], 1)) for q in shots}; worn = [(q["source"], q["t"], q["t"] + q["hold"]) for q in setup]
    free = [q for q in pool if q["power"] and q.get("clean", True) and (q["source"], round(q["t"], 1)) not in used and not any(f == q["source"] and a - .2 <= q["t"] <= b for f, a, b in worn) and all(q["source"] != o["source"] or abs(q["t"] - o["t"]) > .5 for o in shots)]
    return [{"source": q["source"], "t": q["t"], "hold": round(q["hold"], 3)} for q in sorted(free, key=lambda q: -good(q))[:most]]

def timed(shots, music):
    """The shots of Act 2, each moved so that it comes to rest before its cut in this song."""
    if music == "auto": return shots
    t = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"].get(music)
    if not t: return shots
    cuts, _ = cut_times(ROOT / music, t["drop_timestamp"], t["bpm"], max(9, len(shots))); room = len(cuts) - 1
    if room < len(shots): shots = [*shots[:room - 1], shots[-1]]          # the closing shot stays the last one when the song has room for fewer
    return settle(shots, [min(b - a + .1, CUT_MAX) if i < len(shots) - 1 else CUT_MAX + TAIL for i, (a, b) in enumerate(zip(cuts, cuts[1:]))]) + shots[len(cuts) - 1:]

def plan(url, cfg, channel, title=None, world=None):
    """world: the kind of edit when it is not the account's own ("nearr" is romance, "lumacue" power and revenge). Downloads up to two short sections and writes the plan. Returns (plan file, None) or (None, why it was passed over)."""
    import hud, quality_gate, scene_indexer, slices, vod_miner, visual_director
    world = world or channel
    from auto_director import crop_bars
    for wait in (150, 300):                                                # it sometimes does not answer the first time
        code, out, err = ytdlp("-J", "--no-playlist", "--no-warnings", url, timeout=wait, cookies=CI)
        if not code and out.strip().startswith("{"): break
    else: return None, outcome.reason(err) or "YouTube did not describe it"
    info = json.loads(out); dur = float(info.get("duration") or 0); vid = info["id"]; c = cfg["channels"][channel]; length = float(cfg.get("section_seconds", 30))
    if dur > cfg.get("max_minutes", 20) * 60: return None, "too long: full episodes are never fetched"
    if (info.get("height") or 0) < quality_gate.rules()["min_height"] and (info.get("width") or 0) < 1900: return None, "no 1080p version"      # a wide film is 1920x960
    import routing; weak = routing.off_niche(info.get("title"), f"channel_{channel}") or quality_gate.source(info) or quality_gate.proof(info, channel=f"channel_{channel}")            # before a single byte of footage (user, 2026-12-31)
    if weak: return None, weak
    files = []; pack = bool(PACK.search(info.get("title") or "")); n = min(4, max(1, int(dur // length))) if pack else 2
    best = scene_indexer.sections(url, info, length, n) if pack and dur > (n + .5) * length else []      # the whole pack is looked over in a small copy first
    if best: parts = best
    elif pack and dur <= 5 * length or pack and not info.get("heatmap"): parts = [round(max(0.0, 5 + i * (dur - 5 - length) / max(1, n - 1)), 1) for i in range(n)]      # a pack holds many scenes: look all over it
    else: parts = windows(info, length, n)
    for a in sorted(parts):
        f, _ = slices.fetch(url, a, min(dur, a + length), vod_miner.yt, MOST_HEIGHT); marked = quality_gate.clean([f], marks=False, check_file=True) or hud.logo(f)
        if marked: f.unlink(missing_ok=True); print(f"  section at {a:.0f}s skipped: {marked}", flush=True); continue
        files.append(crop_bars(f))
    if not files: return None, "every section carries a mark (a mark is never cropped away)"
    if pack: FETCHED.append({"files": [str(f) for f in files], "vid": vid, "title": info.get("title") or "", "credit": info.get("uploader") or "", "url": url})      # fetch_vault keeps its single shots for later
    if not pack:                                                           # one scene: each section must hold a strong, complete moment
        judged = []; why = []
        for f in files:
            v = visual_director.judge(f, " ".join(w["w"] for w in words_of(f)), "kdrama_action" if world == "lumacue" else "kdrama", title=info.get("title", ""), channel=f"channel_{channel}", hits=[t for t, _ in beat_map.hits(f)])
            if v and not CI: print(f"  seen: {v['score']}/100{', text or logo on screen' if v['burned_text'] else ''}: {v['what'][:110]}", flush=True)
            if not v and visual_director.ready(): return None, "no vision model answered, so nobody could judge the scene"
            if v and (v["burned_text"] or not v["passed"]): why.append("subtitles or a mark on screen" if v["burned_text"] else visual_director.verdict(v)); continue
            judged.append(f)
        if not judged: return None, "; ".join(why)
        files = judged
    return compose(files, info, url, cfg, channel, title, world)

FETCHED = []                                                               # the packs this run downloaded
LAST = {}                                                                    # the pack from_library offered last
def from_library(cfg, channel, world=None, used=()):
    """An edit from single shots that wait in the vault, for a day (or a machine) on which YouTube does not answer. Returns (plan file, why not, number of the pack)."""
    import shot_slicer
    for pack in shot_slicer.library(f"channel_{channel}", ("kdrama", "movie", "anime")):
        if pack["id"] in used or len(pack.get("shots", [])) < 9: continue
        q, why = from_pack(pack, cfg, channel, world); return q, why, pack["id"]
    return None, "no pack in the vault that was not used", None

def from_pack(pack, cfg, channel, world=None):
    """An edit from one stored arc. Returns (plan file, None) or (None, why not)."""
    import shot_slicer
    LAST.update(id=pack["id"], title=pack.get("title")); info = {"id": pack["id"], "title": pack.get("title") or "", "uploader": pack.get("credit") or ""}; q, why = compose(shot_slicer.bring(pack), info, pack.get("url") or "", cfg, channel, None, world or channel)
    if q: d = json.loads(q.read_text(encoding="utf-8")); q.write_text(json.dumps({**d, "world_kind": {"movie": "cinema", "anime": "anime"}.get(pack.get("kind")), "source_channel": pack.get("from") or pack.get("credit"), "source_query": pack.get("query") or "", "source_video": pack["id"], "source_title": pack.get("title")}, ensure_ascii=False, indent=1), encoding="utf-8")
    return q, why

def compose(files, info, url, cfg, channel, title=None, world=None):
    """The edit itself, from footage that is on this disk. Returns (plan file, None) or (None, why it was passed over)."""
    import scene_indexer, visual_director
    world = world or channel; vid = info["id"]; c = cfg["channels"][channel]
    pool = shot_pool(files); show = characters.show_of(info.get("title", ""), c.get("match", []))
    if len(pool) < 9: return None, f"only {len(pool)} different camera angles"
    if zoomed(pool): return None, "the footage is already zoomed in on faces"
    pic = sheet(pool, ROOT / f"work/kdrama_{vid}_shots.jpg"); scene_indexer.rate(pool, pic, f"channel_{channel}")
    v = visual_director.arc(pic, len(pool), world, info.get("title", ""), characters.before(show, channel), f"channel_{channel}", scene_indexer.notes(pool))      # all shots together, sorted into the two acts
    if v and not CI: print(f"  the edit: {v['score']}/100 {v.get('scores')}{', text on screen' if v['burned_text'] else ''}: {v['what'][:110]}", flush=True)
    if not v and visual_director.ready(): return None, "no vision model answered, so nobody could judge the shots"
    if v and v["burned_text"] and len(v["text_shots"]) > .25 * len(pool): return None, "subtitles or a mark on screen"
    if v and v.get("zoomed"): return None, "the footage is already zoomed in on faces"
    if v and not v["passed"]: return None, visual_director.verdict(v)
    crowd = (v or {}).get("people", []); star = characters.lead(crowd, (v or {}).get("act2", []))
    # nobody stands out: the shots of the one scene pack tell the story without a lead (user, 2027-01-01); sequence() and carries() decide whether they do
    pair = max((q for q in crowd if q is not star), key=lambda q: len(q["shots"]), default=None) if star and world == "nearr" else None
    gone = visual_director.strangers(tiles(pool), star["look"] + (f", or the lead's partner: {pair['look']} (either of the two, or both, counts as the lead)" if pair else ""), sorted(star["shots"] + (pair["shots"] if pair else []))) if star else set()      # the last word on every shot
    if gone is None: return None, "the protagonist check got no answer, and nothing is made without it"
    if len(pool) - len(gone) < 9: gone, star, pair, crowd = set(), None, None, []; v = v and {**v, "people": []}      # too few shots of the lead for an edit: the scene has to carry it, as above
    if gone and not CI: print(f"  the character gate: {len(gone)} of {len(pool)} shots without the lead left out", flush=True)
    told = {}
    def story(one, two):                                                   # the vision model decides what opens, what builds, what the drop lands on and what stays last (user, 2026-12-31)
        if len(one) < OPEN_SHOTS or len(two) < 6: told["why"] = f"only {len(one)} shots of the lead for the build-up and {len(two)} for the payoff"; return [], []
        L = [*one, *two]; opens = [i for i, q in enumerate(one, 1) if q["moves"] >= STILL] or [1]; r = visual_director.sequence(tiles(L), "a fast vertical drama edit of about 20 seconds", (star or {}).get("look", ""), range(1, len(one) + 1), range(len(one) + 1, len(L) + 1), (OPEN_SHOTS - 1, 4), (5, 8))
        if not r: told["why"] = "the story check got no answer, and nothing is made without it"; return [], []
        if r.get("missing"): told["why"] = r["missing"]; return [], []
        first = [r["hook"], *r["build"]]
        if first[0] not in opens: k = next((n for n in first if n in opens), None); first = [k, *(n for n in first if n != k)] if k else first      # a still face never opens the video
        told.update(r); return [L[n - 1] for n in first], [L[n - 1] for n in (*r["payoff"], r["closing"])]
    setup, shots, title_y = two_acts(pool, v, couple=world == "nearr", gone=gone, sequencer=story if v else None)
    if told.get("why") and not setup: return None, told["why"]
    if told and not CI: print(f"  the story: {told['why'][:150]}", flush=True)
    if len(shots) < 6: return None, f"only {len(shots)} sharp medium shots (tight faces are not used)"
    if len(setup) < OPEN_SHOTS: return None, f"only {len(setup)} different shots for the build-up"
    pick = int(hashlib.md5(vid.encode()).hexdigest(), 16); vibe = (v or {}).get("vibe"); title = title or routing.title((v or {}).get("line"), vibe, f"channel_{channel}"); music = song(c["moods"], pick, world, vibe)
    if not music: return None, "no saved song has the right feeling for it (python sound_harvester.py brings more)"
    away = {n for q in crowd if q is not star and q is not pair for n in q["shots"]} | {i + 1 for i in gone}; more = spares([q for n, q in enumerate(pool, 1) if n not in away], setup, shots); shots = timed(shots, music)
    p = {"style": "kdrama_velocity", "channel": f"channel_{channel}", "source_title": info.get("title", ""), "credit": info.get("uploader") or "", "title": title, **({"lead": star["look"] + (f"; or the partner: {pair['look']}" if pair else "")} if star else {}), "title_y": title_y, "moods": c["moods"], "vibe": vibe, "world": world, "music": music, "source_url": url, "setup": setup, "shots": shots, "spares": more, "out": f"output/kdrama/{channel}_{vid}.mp4"}
    f = ROOT / f"plans/kdrama_{channel}_{vid}.json"; f.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    characters.remember(vid, show, channel, star and star["look"], [q["look"] for q in crowd if q is not star]); return f, None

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
        import critic_loop; bad = critic_loop.polish(p, video)["problems"]     # the last look; it may draw the edit once more
        if bad: tried.append(bad[0]); print("skipped: " + bad[0], flush=True); continue
        print(f"{channel}: an edit was made", flush=True)
        if send:
            import fetch_vault
            held = fetch_vault.held(p, video, f"kdrama_{channel}_{v['url'].split('v=')[-1][:11]}")
            sent = notify.ready() and notify.video(video, (lambda q: notify.note(video, channel, q.get("title"), q.get("credit") or q.get("source_channel")))(json.loads(p.read_text(encoding="utf-8"))), approve=held and f"one:{held}", skip=held)
            print("sent to Telegram:", bool(sent)); return 0 if sent else 1
        return 0
    if send: notify.message(outcome.report(who, tried))
    print("SKIPPED: no scene passed the checks." if CI else "No scene passed the checks."); return 0 if CI else 1
