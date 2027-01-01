"""Picture effects: colour look, flashes, camera shake, vignette pulse, freeze frame, stickers, text behind a person, ranking list."""
from pathlib import Path
import re
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent
W, H = 1440, 2560                      # the finished picture (user, 2026-12-30)
DW, DH = 1080, 1920; U = W / DW         # sizes and positions are written for this smaller picture and multiplied by U
RGB = {"red": (255, 42, 42), "yellow": (245, 200, 0), "gold": (255, 196, 40), "green": (57, 255, 20), "blue": (30, 130, 255), "cyan": (60, 230, 255),
       "purple": (165, 60, 255), "pink": (255, 70, 170), "orange": (255, 125, 0), "white": (255, 255, 255)}
def rgb(c): return RGB[c] if c in RGB else tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
from common import EMOJI, FONT as BLACK
import onscreen
EMO = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]+")

def lut():
    """Dark, rich and warm: deep contrast, real skin colours, strong reds, slightly blue shadows."""
    f = ROOT / "tools/hype2.cube"
    if not f.exists():
        n = 33; v = np.linspace(0, 1, n); b, g, r = np.meshgrid(v, v, v, indexing="ij"); c = np.stack([r, g, b], -1).reshape(-1, 3); luma = lambda q: (q @ [.299, .587, .114])[:, None]
        l = luma(c); red = np.clip((c[:, :1] - c[:, 1:].max(1, keepdims=True) - .1) * 2.4, 0, 1); o = np.clip(l + (c - l) * (1.22 + .5 * red), 0, 1); s = o * o * (3 - 2 * o); o = np.clip(.3 * o + .7 * s, 0, 1) ** 1.1
        k = luma(o); o = o + (1 - k) ** 3 * [-.012, .0, .022] + k * (1 - k) * [.075, .012, -.06]; f.write_text(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % tuple(x) for x in np.clip(o, 0, 1)))
    return "lut3d=hype2.cube"

def warp(img, s=1.0, dx=0.0, dy=0.0):
    if abs(s - 1) < 1e-3 and abs(dx) < .3 and abs(dy) < .3: return img
    return cv2.warpAffine(img, np.float32([[s, 0, W / 2 * (1 - s) + dx], [0, s, H * .42 * (1 - s) + dy]]), (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

def focus(f, k, point, size):
    """(tx, ty): the picture, k times as large, moved so that this point of it (shares of its width and height) lies in the middle and at 42% of the height; never so far that an edge shows."""
    W, H = size; h, w = f.shape[:2]; return float(np.clip(W / 2 - point[0] * w * k, min(0, W - w * k), 0)), float(np.clip(H * .42 - point[1] * h * k, min(0, H - h * k), 0))

def reframe(f, cx, z=1.0, dx=0.0, dy=0.0, ss=1, size=None, at=None):
    """Crop to 9:16 (or to `size`, width and height) around cx, zoom and move, all in one Lanczos resampling step. at: (x, y, how far from 0 to 1) a point of the picture the camera goes to (focus)."""
    W, H = size or (globals()["W"], globals()["H"]); h, w = f.shape[:2]; cw = min(w, h * W / H); x = np.clip((.5 if cx is None else cx) * w - cw / 2, 0, w - cw); k = max(W / cw, H / h) * z     # always edge to edge, never bars
    tx, ty = W / 2 - (x + cw / 2) * k, H * .42 - .42 * h * k
    if at: u, v = focus(f, k, at, (W, H)); tx, ty = tx + (u - tx) * at[2], ty + (v - ty) * at[2]; dx, dy = float(np.clip(dx, min(0, W - w * k) - tx, -tx)), float(np.clip(dy, min(0, H - h * k) - ty, -ty))
    out = cv2.warpAffine(f, np.float32([[k, 0, tx + dx], [0, k, ty + dy]]) * ss, (W * ss, H * ss), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
    return cv2.resize(out, (W, H), interpolation=cv2.INTER_AREA) if ss > 1 else out      # drawn ss times larger, then averaged down

def banner(text, at=onscreen.HOOK_Y, size=60, width=1080 * (1 - 2 * onscreen.SIDE), one=False):
    """A hook in bold white letters, a normal sentence and never all in capitals, two lines at most (one: a single line, made smaller until it fits), its middle at `at`. Returns (picture, centre y, box as shares of the screen)."""
    from PIL import Image, ImageDraw, ImageFilter
    size, width, gap = int(size * U), width * U, int(6 * U)
    icons = [c for c in "".join(EMO.findall(text)) if c not in "\ufe0f\u200d"][:2]; words = EMO.sub("", onscreen.quiet(text)).split()
    while True:
        f = _font(size); ew = (size + gap) * len(icons) + (14 * U if icons else 0)
        lines = [words]
        if f.getlength(" ".join(words)) + ew > width and len(words) > 1 and not one:
            cut = min(range(1, len(words)), key=lambda i: max(f.getlength(" ".join(words[:i])), f.getlength(" ".join(words[i:])) + ew)); lines = [words[:cut], words[cut:]]
        wide = [f.getlength(" ".join(q)) + (ew if i == len(lines) - 1 else 0) for i, q in enumerate(lines)]
        if max(wide) <= width or size <= (30 if one else 36) * U: break
        size -= 2
    lh = int(size * 1.22); pad = int(30 * U); im = Image.new("RGBA", (int(max(wide)) + 2 * pad, lh * len(lines) + 2 * pad))
    def draw(on, colour, lift):
        for i, q in enumerate(lines): on.text(((im.width - wide[i]) / 2, pad + lh * i + lh / 2 + lift), " ".join(q), font=f, fill=colour, anchor="lm")
    shade = Image.new("RGBA", im.size); draw(ImageDraw.Draw(shade), (0, 0, 0, 255), 4 * U); im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(7 * U))); im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(3 * U)))
    draw(ImageDraw.Draw(im), (255, 255, 255, 255), 0)
    x = (im.width - wide[-1]) / 2 + f.getlength(" ".join(lines[-1])) + 14 * U
    for c in icons: e = emoji_image(c, size); im.alpha_composite(e, (int(x), int(pad + lh * (len(lines) - .5) - e.height / 2))); x += size + gap
    tall = lh * len(lines) / H; top = min(max(at - tall / 2, onscreen.TOP), onscreen.BOTTOM - tall); y0 = top * H - pad; cy = y0 + im.height / 2
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA), cy, [(W - max(wide)) / 2 / W, top, (W + max(wide)) / 2 / W, (top * H + lh * len(lines)) / H]

def drift(t):
    """Handheld feel: always moving, never more than 4 px of a 1080 picture."""
    return 4 * U * (.6 * np.sin(1.9 * t) + .4 * np.sin(3.7 * t + 1)), 4 * U * (.6 * np.sin(2.3 * t + 2) + .4 * np.sin(4.1 * t))
def shake(t, events, fps, size=18):
    for q in events:
        i = int((t - q) * 30 + .5)
        if 0 <= i < 6: a = size * U * (1 - i / 6) * (-1) ** i; return a, -.7 * a
    return 0.0, 0.0

def transition(img, kind, d):
    """d = seconds from the cut (negative before it)."""
    if kind == "zoom" and -.17 < d < .22:
        k = (1 + d / .17) ** 2 if d < 0 else (1 - d / .22) ** 3; img = warp(img, 1 + .45 * k)
        if k > .15: img = cv2.addWeighted(img, .5, warp(img, 1 + .09 * k), .5, 0)
    elif kind == "whip" and -.15 < d < .2:
        k = (1 + d / .15) ** 2 if d < 0 else (1 - d / .2) ** 3; img = warp(img, 1, (-W if d < 0 else W) * .7 * k); b = int(160 * U * k)
        if b > 3: img = cv2.blur(img, (b, 1))
    elif kind == "vblur" and -.13 < d < .24:
        k = (1 + d / .13) ** 2 if d < 0 else (1 - d / .24) ** 2.4; img = warp(img, 1 + .06 * k, 0, (-H if d < 0 else H) * .28 * k); b = int(420 * U * k)
        if b > 3: img = cv2.blur(img, (1, b))
    elif kind == "white" and -.004 <= d < .03: k = .92 if d < .012 else .5; img = cv2.addWeighted(img, 1 - k, np.full_like(img, 255), k, 0)      # two frames, once
    elif kind == "flash" and 0 <= d < .28:
        k = (1 - d / .28) ** 2; img = cv2.addWeighted(warp(img, 1 + .12 * k), 1 - .85 * k, np.full_like(img, 255), .85 * k, 0)
    elif kind == "glitch" and -.12 < d < .16:
        r = np.random.default_rng(int((d + 1) * 1000)); o = int(r.integers(14, 38) * U); img = np.dstack([np.roll(img[:, :, 0], o, 1), img[:, :, 1], np.roll(img[:, :, 2], -o, 1)])
        for _ in range(7): y = int(r.integers(0, H - int(130 * U))); hh = int(r.integers(20, 130) * U); img[y:y + hh] = np.roll(img[y:y + hh], int(r.integers(-150, 150) * U), 1)
    return img

def flash(img, t, flashes, fps=30):
    """A short warm-white lift on a beat: 12%, two frames. No colour tint, so the grade stays clean."""
    if any(-.5 / fps <= t - q < 1.5 / fps for q, _ in flashes): return cv2.addWeighted(img, .88, np.full_like(img, (235, 246, 255)), .12, 0)
    return img

class Vignette:
    def __init__(s):
        y, x = np.mgrid[0:H:8, 0:W:8]; d = np.hypot((x - W / 2) / (W * .62), (y - H * .45) / (H * .62)); s.d = np.clip(d - .45, 0, 1) ** 1.5; s.m = {}
    def __call__(s, img, k):
        q = int(round(np.clip(k, 0, 1) * 14))
        if q == 0: return img
        if q not in s.m: s.m[q] = cv2.merge([cv2.resize((255 * np.clip(1 - 1.5 * q / 14 * s.d, .05, 1)).astype(np.uint8), (W, H), interpolation=cv2.INTER_CUBIC)] * 3)
        return cv2.multiply(img, s.m[q], scale=1 / 255)

def frozen(img):
    """Black and white, except reds."""
    g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR); f = img.astype(np.int16); red = np.clip((f[:, :, 2] - np.maximum(f[:, :, 0], f[:, :, 1]) - 62) * 5, 0, 255).astype(np.uint8)
    a = cv2.GaussianBlur(red, (0, 0), 3 * U)[:, :, None].astype(np.float32) / 255; g = np.clip((g.astype(np.float32) - 128) * 1.2 + 140, 0, 255); hot = np.clip(img * np.float32([.55, .55, 1.25]), 0, 255)
    return (g * (1 - a) + hot * a).astype(np.uint8)

def paste(img, e, x, y, alpha=1.0):
    """Blend a BGRA picture with its centre at x, y."""
    x0, y0 = int(round(x - e.shape[1] / 2)), int(round(y - e.shape[0] / 2)); a, b, c, d = max(0, y0), min(H, y0 + e.shape[0]), max(0, x0), min(W, x0 + e.shape[1])
    if a >= b or c >= d: return
    e = e[a - y0:b - y0, c - x0:d - x0]; al = e[:, :, 3:].astype(np.float32) * (alpha / 255); img[a:b, c:d] = (img[a:b, c:d] * (1 - al) + e[:, :, :3] * al).astype(np.uint8)
def scaled(e, f): return cv2.resize(e, (max(2, int(e.shape[1] * f)), max(2, int(e.shape[0] * f))), interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
def bgra(im): return cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)
def faces(img, det=[None]):
    """[x, y, width, height] of every face, in a 1080x1920 picture whatever the size of img: multiply by U for the finished one."""
    if det[0] is None: det[0] = cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (270, 480), .6)
    f = det[0].detect(cv2.resize(img, (270, 480)))[1]; return [q[:4] * 4 for q in f] if f is not None else []

class Sticker:
    """Emoji that pops in. With follow, it sits on top of the face nearest to its x position."""
    def __init__(s, spec, at):
        from PIL import Image, ImageDraw, ImageFont
        s.at, s.end = at, at + spec.get("dur", 2); s.x, s.y, s.size, s.follow, s.pos, s.n = spec.get("x", .5), spec.get("y", .3), spec.get("size", 190) * U, spec.get("follow", False), None, 0
        im = Image.new("RGBA", (180, 180)); ImageDraw.Draw(im).text((90, 90), spec["emoji"], font=ImageFont.truetype(str(EMOJI), 109), embedded_color=True, anchor="mm"); s.im = bgra(im.crop(im.getbbox()))
    def draw(s, img, t):
        if not s.at <= t < s.end: return
        k = min(1, (t - s.at) / .13); grow = 1 + .25 * np.sin(np.pi * k) if k < 1 else 1; x, y, size = s.x * W, s.y * H, s.size
        if s.follow:
            if s.n % 2 == 0:
                fs = faces(img)
                if fs: b = min((q * U for q in fs), key=lambda q: abs(q[0] + q[2] / 2 - (s.pos[0] if s.pos is not None else x))); new = np.array([b[0] + b[2] / 2, b[1] - b[2] * .38, b[2] * .95]); s.pos = new if s.pos is None else s.pos * .55 + new * .45
            s.n += 1
            if s.pos is None: return
            x, y, size = s.pos
        paste(img, scaled(s.im, size * grow * max(.3, k) / s.im.shape[1]), x, y)

def text_image(lines, size, fill="white", glow="red", width=820):
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    size, width, edge = int(size * U), width * U, int(60 * U)
    while size > 30 * U and max(ImageFont.truetype(str(BLACK), size).getlength(q) for q in lines) > width: size -= 4
    f = ImageFont.truetype(str(BLACK), size); lh = int(size * 1.02); w, h = int(max(f.getlength(q) for q in lines)) + 2 * edge, lh * len(lines) + 2 * edge; a = Image.new("RGBA", (w, h)); d = ImageDraw.Draw(a)
    for i, q in enumerate(lines): d.text((w / 2, edge + lh * (i + .5)), q, font=f, fill=(*rgb(fill), 255), anchor="mm", stroke_width=max(3, size // 26), stroke_fill=(0, 0, 0, 255))
    g = Image.new("RGBA", (w, h), (*rgb(glow), 0)); g.putalpha(a.getchannel("A").filter(ImageFilter.GaussianBlur(20 * U)).point(lambda v: int(v * .75))); return bgra(Image.alpha_composite(g, a))

class Badge:
    """Call to action for the last seconds: dark glass pill with a slow, small pulse."""
    def __init__(s, text, at, end, y=1190):
        from PIL import Image, ImageDraw, ImageFont
        s.at, s.end, s.y = at, end, y * U; t = text.strip(); m = EMO.match(t); z = None if m else re.search(EMO.pattern + "$", t); icon = (m or z)[0].replace("\u200d", "")[:2] if m or z else ""; text = onscreen.quiet(EMO.sub("", t)); size = 50     # the emoji may lead or end the line
        while size > 26 and ImageFont.truetype(str(BLACK), size).getlength(text) > (720 if icon else 800): size -= 2
        f = ImageFont.truetype(str(BLACK), size); tw = int(f.getlength(text)); iw = 84 if icon else 0; w, h = tw + iw + 100, 118; k = 3; z2 = (int(w * U), int(h * U)); big = Image.new("L", (w * k, h * k)); ImageDraw.Draw(big).rounded_rectangle((0, 0, w * k - 1, h * k - 1), h * k // 2, fill=255); s.shape = np.array(big.resize(z2, Image.LANCZOS)).astype(np.float32) / 255
        rim = Image.new("RGBA", (w * k, h * k)); ImageDraw.Draw(rim).rounded_rectangle((4, 4, w * k - 5, h * k - 5), h * k // 2, outline=(255, 255, 255, 120), width=7); im = rim.resize(z2, Image.LANCZOS); f = ImageFont.truetype(str(BLACK), int(size * U))
        if icon: e = Image.new("RGBA", (180, 180)); ImageDraw.Draw(e).text((90, 90), icon, font=ImageFont.truetype(str(EMOJI), 109), embedded_color=True, anchor="mm"); e = e.crop(e.getbbox()); e = e.resize((max(1, int(e.width * 66 * U / max(e.size))), max(1, int(e.height * 66 * U / max(e.size)))), Image.LANCZOS); im.alpha_composite(e, (int((50 + tw + 16 if z else 42) * U), (z2[1] - e.height) // 2))
        ImageDraw.Draw(im).text(((50 + (0 if z else iw)) * U, z2[1] // 2 - 1), text, font=f, fill=(255, 255, 255, 255), anchor="lm"); s.im = bgra(im)
    def draw(s, img, t):
        if not s.at <= t < s.end: return
        d = t - s.at; k = min(1, d / .22); f = (.85 + .15 * k) * (1 + .022 * np.sin(2 * np.pi * 1.1 * d)); e = scaled(s.im, f); m = cv2.resize(s.shape, (e.shape[1], e.shape[0]))[:, :, None]; h, w = m.shape[:2]; x, y = int(W / 2 - w / 2), int(s.y - h / 2)
        r = img[y:y + h, x:x + w]; glass = cv2.resize(cv2.GaussianBlur(cv2.resize(r, (max(8, w // 8), max(8, h // 8))), (0, 0), 2.2), (w, h)).astype(np.float32) * .38 + np.float32([20, 15, 14]); a = m * .93 * k; img[y:y + h, x:x + w] = (r * (1 - a) + glass * a).astype(np.uint8); paste(img, e, W / 2, s.y, k)

class BehindText:
    """Big title drawn between the person and the background."""
    def __init__(s, text, at, dur, glow="red"):
        import mp_vision as v
        s.v, s.seg, s.at, s.end = v, v.segmenter(), at, at + dur; s.im = text_image(onscreen.quiet(text.replace("\\N", " ¦ ")).replace(" ¦ ", "\n").split("\n"), 250, glow=glow); s.y = s.old = None
    def mask(s, img):
        q = cv2.resize(img, (270, 480), interpolation=cv2.INTER_AREA); m = s.seg.segment(s.v.image(np.ascontiguousarray(q[:, :, ::-1]))).confidence_masks[-1].numpy_view().reshape(480, 270).astype(np.float32)
        if s.old is not None: m = .65 * m + .35 * s.old
        s.old = m; g = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255; b = lambda z: cv2.boxFilter(z, -1, (9, 9))      # snap the edge to the real outline
        mg, mm = b(g), b(m); a = (b(g * m) - mg * mm) / (b(g * g) - mg * mg + 1e-3); c = mm - a * mg
        full = cv2.resize(b(a), (W, H)) * (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255) + cv2.resize(b(c), (W, H)); return np.clip((full - .35) / .35, 0, 1)
    def draw(s, img, t):
        if not s.at <= t < s.end: return img
        if s.y is None: f = max(faces(img), key=lambda q: q[2], default=None); s.y = np.clip((f[1] + .12 * f[3]) * U - s.im.shape[0] * .22, 330 * U, 1150 * U) if f is not None else 520 * U
        k = min(1, (t - s.at) / .14); top = img.copy(); paste(top, scaled(s.im, 1.25 - .25 * k), W / 2, s.y, k * min(1, (s.end - t) / .15)); m = cv2.merge([s.mask(img)] * 3); return (top * (1 - m) + img * m).astype(np.uint8)

def _font(size): from PIL import ImageFont; return ImageFont.truetype(str(BLACK), int(size))
def _grad(w, h, stops, down=True):
    """Smooth colour change through the given colours."""
    from PIL import Image
    n = h if down else w; x = np.linspace(0, len(stops) - 1, n); a = np.stack([np.interp(x, range(len(stops)), [c[i] for c in stops]) for i in range(3)], -1); a = np.broadcast_to(a[:, None] if down else a[None], (h, w, 3)); return Image.fromarray(a.astype(np.uint8), "RGB").convert("RGBA")
HOT = [(255, 32, 48), (255, 92, 30), (255, 200, 40)]                       # red to gold
METAL = {1: [(255, 246, 190), (255, 215, 0), (190, 134, 11), (255, 226, 92)], 2: [(255, 255, 255), (224, 224, 224), (142, 146, 156), (238, 240, 244)], 3: [(255, 214, 170), (205, 127, 50), (128, 70, 22), (226, 156, 88)]}

class Glass:
    """A picture with see-through parts, drawn over a blurred, darkened piece of the video (frosted glass)."""
    def __init__(s, im, pill, k=2, tint=(12, 12, 16), strength=.78, frost=1.0):
        """im: RGBA at k times its size in a 1080 picture. pill: L mask of the glass, same size."""
        from PIL import Image
        z = (int(im.width * U / k), int(im.height * U / k)); s.im = bgra(im.resize(z, Image.LANCZOS)); s.m = np.array(pill.resize(z, Image.LANCZOS)).astype(np.float32) / 255; s.tint = np.float32(tint[::-1]); s.a = strength; s.frost = frost      # frost: how much of what shows through is blurred
    def draw(s, img, x, y, f=1.0, alpha=1.0):
        """x, y: left edge and middle. img can also be a Still, which remembers the drawing instead."""
        if isinstance(img, Still): return img.add(s, x, y, f, alpha)
        e, m = (s.im, s.m) if abs(f - 1) < .004 else (scaled(s.im, f), cv2.resize(s.m, (max(2, int(s.m.shape[1] * f)), max(2, int(s.m.shape[0] * f))))); h, w = m.shape; h, w = min(h, e.shape[0]), min(w, e.shape[1]); x, y = int(round(x)), int(round(y - h / 2)); a, c = max(0, y), max(0, x); b, d = min(H, y + h), min(W, x + w)
        if a >= b or c >= d: return
        r = img[a:b, c:d]; e = e[a - y:b - y, c - x:d - x]; m = m[a - y:b - y, c - x:d - x, None] * alpha; rh, rw = r.shape[:2]; soft = cv2.resize(cv2.GaussianBlur(cv2.resize(r, (max(4, rw // 10), max(4, rh // 10)), interpolation=cv2.INTER_AREA), (0, 0), 1.6), (rw, rh)).astype(np.float32)
        q = r * (1 - m) + ((r * (1 - s.frost) + soft * s.frost) * (1 - s.a) + s.tint * s.a) * m; o = e[:, :, 3:].astype(np.float32) * (alpha / 255); img[a:b, c:d] = np.clip(q * (1 - o) + e[:, :, :3] * o, 0, 255).astype(np.uint8)

def _pill(w, h, k, pad, border, glow=0, tint=None):
    """Transparent picture with a soft shadow and border, plus the mask of the glass. border: one colour or 'hot'."""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    W2, H2 = (w + 2 * pad) * k, (h + 2 * pad) * k; box = (pad * k, pad * k, (pad + w) * k - 1, (pad + h) * k - 1); r = h * k // 2; im = Image.new("RGBA", (W2, H2)); mask = Image.new("L", (W2, H2)); ImageDraw.Draw(mask).rounded_rectangle(box, r, fill=255); hole = ImageChops.invert(mask)
    sh = Image.new("L", (W2, H2)); ImageDraw.Draw(sh).rounded_rectangle((box[0], box[1] + 5 * k, box[2], box[3] + 5 * k), r, fill=80); sh = ImageChops.multiply(sh.filter(ImageFilter.GaussianBlur(7 * k)), hole); im.paste((0, 0, 0, 255), (0, 0), sh); hot = _grad(W2, H2, HOT, False)
    if glow: g = Image.new("L", (W2, H2)); ImageDraw.Draw(g).rounded_rectangle(box, r, fill=255); g = ImageChops.multiply(g.filter(ImageFilter.GaussianBlur(glow * k)), hole); lay = hot.copy(); lay.putalpha(g.point(lambda v: min(255, int(v * 1.5)))); im = Image.alpha_composite(im, lay)
    t = int((2.5 if border == "hot" else 1) * k); line = Image.new("L", (W2, H2)); ImageDraw.Draw(line).rounded_rectangle(box, r, outline=255, width=t); lay = hot.copy() if border == "hot" else Image.new("RGBA", (W2, H2), border[:3] + (255,)); lay.putalpha(line.point(lambda v: int(v * (1 if border == "hot" else border[3] / 255)))); return Image.alpha_composite(im, lay), mask

def _shadow_text(im, xy, text, font, fill, anchor, k, depth=3):
    from PIL import Image, ImageDraw, ImageFilter
    s = Image.new("RGBA", im.size); ImageDraw.Draw(s).text((xy[0], xy[1] + depth * k), text, font=font, fill=(0, 0, 0, 235), anchor=anchor); im.alpha_composite(s.filter(ImageFilter.GaussianBlur(depth * k * .7))); ImageDraw.Draw(im).text(xy, text, font=font, fill=fill, anchor=anchor)

def emoji_image(ch, size):
    from PIL import Image, ImageDraw, ImageFont
    e = Image.new("RGBA", (180, 180)); ImageDraw.Draw(e).text((90, 90), ch, font=ImageFont.truetype(str(EMOJI), 109), embedded_color=True, anchor="mm"); e = e.crop(e.getbbox()); f = size / max(e.size); return e.resize((int(e.width * f), int(e.height * f)), Image.LANCZOS)

class Header:
    """Title card of a ranking: the hook of its first seconds. The leaderboard comes when it is gone."""
    def __init__(s, text, y=onscreen.HOOK_Y):
        k = 2; m = EMO.search(text); icon = m[0].replace("\u200d", "").replace("\ufe0f", "")[:1] if m else ""; text = onscreen.quiet(EMO.sub("", text)); size = 62; ew = 84 if icon else 0
        while size > 30 and _font(size).getlength(text) + ew > 730: size -= 2
        tw = int(_font(size).getlength(text)); w, h, pad = tw + ew + 84, int(size * 1.72), 26; im, mask = _pill(w, h, k, pad, "hot", 5); cy = im.height // 2; _shadow_text(im, ((pad + 42) * k, cy), text, _font(size * k), (255, 255, 255, 255), "lm", k, 4)
        if icon: e = emoji_image(icon, 62 * k); im.alpha_composite(e, ((pad + 42 + tw + 20) * k, cy - e.height // 2))
        s.g = Glass(im, mask, k, tint=(15, 15, 20), strength=.40, frost=.35); s.x, s.y = (W - s.g.im.shape[1]) / 2, y * H
    def draw(s, img, t):
        a = onscreen.alpha(t); f = onscreen.size(t); w = s.g.im.shape[1]; a > .004 and s.g.draw(img, s.x - w * (f - 1) / 2, s.y, f, a)

class RankList:
    """Leaderboard on the left: a metal badge, a gap, then a glass pill with the title. Places not shown yet stay ???, the current one is bigger and glows."""
    X, TOP, END, GAP = onscreen.SIDE * W, onscreen.TOP * H, .40 * H, 14 * U
    def __init__(s, items):
        """items: [(clip time, rank, label)]"""
        s.items = sorted(items); n = max(q[1] for q in items); s.row = (s.END - s.TOP) / n; s.d = int(min(68, s.row / U * .74)); s.h = s.d * U; s.badge = {(r, now): s.metal(r, now) for _, r, _ in items for now in (0, 1)}; s.pill = {(r, k): s.title(l, k) for _, r, l in items for k in ("hidden", "seen", "now")}
    def metal(s, r, now):
        from PIL import Image, ImageDraw, ImageFilter
        k = 2; d = s.d; pad = 16; z = (d + 2 * pad) * k; im = Image.new("RGBA", (z, z)); box = (pad * k, pad * k, z - pad * k - 1, z - pad * k - 1); q = Image.new("RGBA", (z, z)); ImageDraw.Draw(q).ellipse((box[0], box[1] + 4 * k, box[2], box[3] + 4 * k), fill=(0, 0, 0, 190)); im.alpha_composite(q.filter(ImageFilter.GaussianBlur(5 * k)))
        if now: q = Image.new("RGBA", (z, z)); ImageDraw.Draw(q).ellipse(box, fill=(255, 120, 30, 255)); im.alpha_composite(q.filter(ImageFilter.GaussianBlur(7 * k)))
        stops = METAL.get(r, [(66, 66, 82), (42, 42, 53), (26, 26, 34), (52, 52, 66)]); disc = Image.new("L", (z, z)); ImageDraw.Draw(disc).ellipse(box, fill=255); face = Image.new("RGBA", (z, z)); face.paste(_grad(d * k, d * k, stops), (pad * k, pad * k)); face.putalpha(disc); im.alpha_composite(face); rim = Image.new("L", (z, z)); ImageDraw.Draw(rim).ellipse(box, outline=255, width=3 * k); edge = Image.new("RGBA", (z, z)); edge.paste(_grad(d * k, d * k, stops[::-1] if r in METAL else [(150, 150, 170), (80, 80, 96)]), (pad * k, pad * k)); edge.putalpha(rim); im.alpha_composite(edge)
        f = _font(s.d * .56 * k); c = z // 2
        if r in METAL: ImageDraw.Draw(im).text((c, c + 1.5 * k), str(r), font=f, fill=(255, 255, 255, 130), anchor="mm"); ImageDraw.Draw(im).text((c, c), str(r), font=f, fill=(34, 24, 8, 255), anchor="mm")
        else: _shadow_text(im, (c, c), str(r), f, (255, 255, 255, 255), "mm", k, 2)
        return Glass(im, Image.new("L", (z, z)), k)
    def title(s, label, kind):
        k = 2; text = "???" if kind == "hidden" else label; size = 34 if kind == "now" else 30
        while size > 20 and _font(size).getlength(text) > 470: size -= 1
        w = int(_font(size).getlength(text)) + 48; pad = 24; im, mask = _pill(w, s.d, k, pad, "hot" if kind == "now" else (255, 255, 255, 64), 7 if kind == "now" else 0); _shadow_text(im, ((pad + 24) * k, im.height // 2), text, _font(size * k), (255, 255, 255, 255), "lm", k, 2)
        return Glass(im, mask, k, tint=(20, 20, 28) if kind == "now" else (15, 15, 20), strength=.45 if kind == "now" else .30, frost=.35)
    def draw(s, img, t):
        now = max((q for q in s.items if q[0] <= t + 1e-6), default=s.items[0]); seen = {q[1] for q in s.items if q[0] < now[0]}
        for _, r, _ in sorted(s.items, key=lambda q: q[1] == now[1]):
            k = "now" if r == now[1] else "seen" if r in seen else "hidden"; y = s.TOP + s.row * (r - .5); d = t - now[0]; f = 1.08 + (.3 * np.exp(-d * 10) * np.cos(d * 24) if d < .55 else 0) if k == "now" else 1.0; al = {"now": 1, "seen": 1, "hidden": .8}[k]
            s.badge[(r, int(k == "now"))].draw(img, s.X - 16 * U * f - s.h * (f - 1) / 2, y, f, al); s.pill[(r, k)].draw(img, s.X + s.h * (1 + (f - 1) / 2) + s.GAP - 24 * U * f, y, f, al)

class Still:
    """Everything that does not move, worked out once: picture * keep + blurred picture * mist + paint."""
    def __init__(s, h=int(860 * U)): s.h = h; s.keep = np.ones((h, W, 1), np.float32); s.mist = np.zeros((h, W, 1), np.float32); s.paint = np.zeros((h, W, 3), np.float32)
    def add(s, g, x, y, f, alpha):
        e, m = (g.im, g.m) if abs(f - 1) < .004 else (scaled(g.im, f), cv2.resize(g.m, (max(2, int(g.m.shape[1] * f)), max(2, int(g.m.shape[0] * f))))); h, w = min(m.shape[0], e.shape[0]), min(m.shape[1], e.shape[1]); x, y = int(round(x)), int(round(y - h / 2)); a, c = max(0, y), max(0, x); b, d = min(s.h, y + h), min(W, x + w)
        if a >= b or c >= d: return
        e = e[a - y:b - y, c - x:d - x].astype(np.float32); m = m[a - y:b - y, c - x:d - x, None] * alpha; o = e[:, :, 3:] * (alpha / 255); z = (1 - m + m * (1 - g.a) * (1 - g.frost)) * (1 - o); R = np.s_[a:b, c:d]; s.keep[R] *= z; s.mist[R] = s.mist[R] * z + m * (1 - g.a) * g.frost * (1 - o); s.paint[R] = s.paint[R] * z + g.tint * g.a * m * (1 - o) + e[:, :, :3] * o
    def done(s): b = lambda q: cv2.merge([np.clip(q * 255, 0, 255).astype(np.uint8)] * 3); s.k, s.f, s.p = b(s.keep), b(s.mist), np.clip(s.paint, 0, 255).astype(np.uint8); return s
    def apply(s, img): r = img[:s.h]; soft = cv2.resize(cv2.GaussianBlur(cv2.resize(r, (W // 10, s.h // 10), interpolation=cv2.INTER_AREA), (0, 0), 1.6), (W, s.h)); img[:s.h] = cv2.add(cv2.add(cv2.multiply(r, s.k, scale=1 / 255), cv2.multiply(soft, s.f, scale=1 / 255)), s.p)

class Hud:
    """Header and leaderboard together. Moving moments are drawn live, still ones come from memory."""
    def __init__(s, header, board): s.header, s.board, s.kept = header, board, {}
    def draw(s, img, t):
        if s.header and t < onscreen.GONE: return s.header.draw(img, t)      # first the hook, then the places: never both
        if not s.board: return
        parts = [s.board]; now = max((q[0] for q in s.board.items if q[0] <= t + 1e-6), default=0)
        if t < .55 or t - now < .56:
            for q in parts: q.draw(img, t)
            return
        if now not in s.kept:
            z = Still()
            for q in parts: q.draw(z, t)
            s.kept[now] = z.done()
        s.kept[now].apply(img)
