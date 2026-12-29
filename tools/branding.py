"""Page watermark and the loop fade, both set in config/branding.json."""
import json
import numpy as np
from common import FONT, ROOT

DEFAULT = {"enabled": True, "handle": "@clipchannel", "opacity": .26, "x": .76, "y": .14, "loop_fade_s": .35}
def load():
    f = ROOT / "config/branding.json"; return {**DEFAULT, **(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {})}

def mark(size=40):
    """The handle as a see-through BGRA picture, or None when switched off."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    c = load()
    if not c["enabled"] or not c["handle"].strip(): return None
    f = ImageFont.truetype(str(FONT), size); w, h = int(f.getlength(c["handle"])) + 24, int(size * 1.6); s = Image.new("RGBA", (w, h)); ImageDraw.Draw(s).text((w / 2, h / 2 + 2), c["handle"], font=f, fill=(0, 0, 0, 255), anchor="mm"); im = s.filter(ImageFilter.GaussianBlur(3))
    ImageDraw.Draw(im).text((w / 2, h / 2), c["handle"], font=f, fill=(255, 255, 255, 255), anchor="mm"); a = np.array(im); a[:, :, 3] = (a[:, :, 3] * float(c["opacity"])).astype(np.uint8); return a[:, :, [2, 1, 0, 3]].copy()

def place(picture, width):
    """Centre of the watermark across the screen, kept off the right edge for a long handle."""
    return min(load()["x"] * width, .95 * width - (picture.shape[1] / 2 if picture is not None else 0))

def fade(x, rate, head=True, tail=True):
    """Sound faded in and out over loop_fade_s, so the loop point has no click."""
    n = min(int(load()["loop_fade_s"] * rate), len(x) // 4)
    if n < 2: return x
    x = x.copy(); r = np.sin(np.linspace(0, np.pi / 2, n))[:, None]
    if head: x[:n] *= r
    if tail: x[-n:] *= r[::-1]
    return x
