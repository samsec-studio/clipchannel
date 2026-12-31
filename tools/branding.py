"""Page watermark and the loop fade: config/branding.json. The handle of each channel: config/channels.json."""
import json, re
import numpy as np
from common import FONT, ROOT

DEFAULT = {"enabled": True, "default_channel": "channel_doomroast", "opacity": .26, "x": .76, "y": .14, "loop_fade_s": .35}
def load():
    f = ROOT / "config/branding.json"; return {**DEFAULT, **(json.loads(f.read_text(encoding="utf-8")) if f.exists() else {})}

def channels(): return {k: v for k, v in json.loads((ROOT / "config/channels.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}

def channel_of(plan):
    """Which channel a plan's video belongs to, or None for the action scenes, which are on none of the three."""
    C = channels()
    if plan.get("channel") in C: return plan["channel"]
    ranked = plan.get("ranks") or any("rank" in s for s in plan.get("segments", []))
    for kind in (plan.get("preset"), plan.get("niche"), plan.get("style"), "top5" if ranked else None):
        if kind == "action_cinema": return None
        got = next((name for name, c in C.items() if kind in c["kinds"]), None)
        if got: return got
    return load()["default_channel"]

LUMACUE = ("football_aura", "cinematic_drama", "kdrama_velocity", "cinema_landscape_90", "anime", "cinema", "romance", "sport")      # presets, styles and kinds of scene (tools/scenes.py)
def streamer(text):
    """True when a title or account name is about one of the streamers, or streaming in general."""
    S = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8")); names = [n for q in S["original_streams"] for n in (q["full_name"], *q["profiles"])] + S["niches"]["streamers"]["tiktok_profiles"]
    return bool(re.search(r"i\s?show\s?speed|streamer|livestream|twitch|" + "|".join(re.escape(n) for n in names if n not in ("complex", "rap")), str(text), re.I))

def wrong_channel(plan):
    """Why a plan may not go to its account, or None: the look and the footage (routing.banned), and Lumacue takes sport aura, K-drama, film aura and anime, never a streamer's clip (user, 2026-12-30)."""
    import routing
    if why := routing.banned(plan): return why
    if channel_of(plan) != "channel_lumacue": return None
    if not {plan.get("preset"), plan.get("style"), plan.get("scene")} & set(LUMACUE): return "Lumacue takes only sport aura, drama, film aura and anime"
    used = json.dumps([plan.get("source"), plan.get("source_url"), plan.get("segments"), plan.get("setup"), plan.get("shots")])
    ids = set(re.findall(r"(?:v=|youtu\.be/)([\w-]{11})", used)) | set(re.findall(r"([\w-]{11})_\d+_\d+(?:_4k)?(?:_nobars)?_hd", used))
    seen = [json.loads(f.read_text(encoding="utf-8")) for i in ids if (f := ROOT / f"temp/radar/{i}.info.json").exists()]      # every stream that was looked at leaves its details here
    if any(streamer(f"{v.get('channel')} {v.get('uploader_id')} {v.get('title')}") for v in seen) or streamer(plan.get("source_title", "")): return "this is a streamer's clip, and those go to Doomroast"

def handle(plan):
    name = channel_of(plan); return channels()[name]["handle"] if name else ""

def mark(plan, size=40):
    """The handle as a see-through BGRA picture, or None when switched off."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    from look import U
    c = load(); name = handle(plan); size = int(size * U)
    if not c["enabled"] or not name: return None
    import signatures; below = signatures.badge(channel_of(plan), plan.get("series")) if plan.get("series") else ""      # Doomroast: the name of the series, small, under the handle (user, 2026-12-31)
    f = ImageFont.truetype(str(FONT), size); small = ImageFont.truetype(str(FONT), int(size * .62)); w, h = int(max(f.getlength(name), small.getlength(below))) + int(24 * U), int(size * (2.5 if below else 1.6)); y = size * .8; s = Image.new("RGBA", (w, h)); [ImageDraw.Draw(s).text((w / 2, a + 2 * U), t, font=b, fill=(0, 0, 0, 255), anchor="mm") for t, b, a in ((name, f, y), (below, small, y + size * .95)) if t]; im = s.filter(ImageFilter.GaussianBlur(3 * U))
    [ImageDraw.Draw(im).text((w / 2, q), t, font=b, fill=(255, 255, 255, 255), anchor="mm") for t, b, q in ((name, f, y), (below, small, y + size * .95)) if t]; a = np.array(im); a[:, :, 3] = (a[:, :, 3] * float(c["opacity"])).astype(np.uint8); return a[:, :, [2, 1, 0, 3]].copy()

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
