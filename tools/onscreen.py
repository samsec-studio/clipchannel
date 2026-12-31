"""The rules for every word on a picture (user, 2026-12-31), in one place for all renderers.
  Where    12% of the width stays free left and right (the buttons of TikTok and Instagram); no hook or subtitle above y 16% or below y 70%
  Hook     Doomroast at y 22%, Lumacue drama and anime and NEARR at y 64%; in with a small pop of 0.15 s, gone between 3.8 and 4.2 s, so that the climax plays on a clean picture. The wide sport edit has none
  Words    what is said, two or three words at y 64%, the spoken one in the colour of the account
  Handle   the account name, 40%, centred at y 82%, or at y 74% right under a wide picture: nobody can cut it away without cutting the clip
  Letters  never a whole line in capitals: a normal sentence or lowercase. Only the tag of a Lumacue line stands in capitals (NO MERCY: He warned them twice.)
  Loop     the last three pictures flow into the first one through a soft flash, the last 0.25 s of sound swell into the opening (mixer.bridge)
Places are shares of the screen, times are seconds."""
import re
import numpy as np

SIDE, TOP, BOTTOM = .12, .16, .70
HOOK_Y, LOW_Y, LOWEST = .22, .64, .665                                       # LOWEST: how far down captions may go to leave a face free; two lines still end above BOTTOM
POP, FADE, GONE = .15, 3.8, 4.2
HANDLE_Y, UNDER_Y = .82, .74
ACCENT = {"channel_doomroast": "#FF4500", "channel_nearr": "#FFE4E6"}        # vermilion, warm ivory-rose
TAGS = ("NO MERCY:", "COLDEST:", "ZERO FEAR:")
BRIDGE = ((.25, .10), (.50, .18), (.80, .10))                                # the last three pictures: how much of the opening picture, how much warm white
WARM = (232, 246, 255)                                                       # BGR
SHORT = {"I", "TV", "UK", "US", "USA", "EU", "UAE", "UFC", "MMA", "NBA", "NFL", "WWE", "F1", "VAR", "KO", "GOAT", "POV", "FC", "PSG", "FIFA", "UEFA", "OK", "OMG", "WTF", "LOL", "BMW", "AI", "PC", "PS5", "FBI", "CIA", "IRL", "NPC", "NYC", "LA", "DJ", "MVP", "HR", "PR", "ID", "ATM"}

def accent(channel): return ACCENT.get(channel, ACCENT["channel_doomroast"])

# ---------------------------------------------------------------- letters
def _bare(w): return re.sub(r"[^A-Za-z0-9]", "", w)
def shouted(w): b = _bare(w); return len(re.sub(r"\d", "", b)) >= 2 and b.isupper() and b not in SHORT
def calm(word):
    """One spoken word without shouting: "WHAT" -> "what"; UFC, TV and I stay."""
    return word.lower() if shouted(word) else word

def shouting(text):
    """Is a whole line written in capitals? One word in capitals for weight is none, and neither is the tag of a Lumacue line."""
    W = [w for w in split(text)[1].split() if len(re.sub(r"[^A-Za-z]", "", w)) >= 2]; loud = sum(map(shouted, W)); return loud > 0 and 2 * loud > len(W) and (loud > 1 or len(W) == 1)

def split(text):
    """("NO MERCY:", "He warned them twice.") for a line with one of the tags, else ("", the line)."""
    t = " ".join(str(text or "").split()); m = re.match(r"(" + "|".join(re.escape(q[:-1]) for q in TAGS) + r")\s*:\s*", t, re.I); return (m[1].upper() + ":", t[m.end():]) if m else ("", t)

def quiet(text):
    """The line as a normal sentence when it is written in capitals, else as it is; the tag of a Lumacue line stays in capitals and a sentence follows it."""
    tag, t = split(text)
    if shouting(t): t = " ".join(map(calm, t.split())); t = re.sub(r"[A-Za-z]", lambda m: m[0].upper(), t, count=1)
    if tag and t: t = re.sub(r"[A-Za-z]", lambda m: m[0].upper(), t, count=1)
    return f"{tag} {t}".strip()

# ---------------------------------------------------------------- time
def alpha(t, end=None):
    """How strongly the hook is seen at t. end: when it must be gone at the latest (the drop, a short clip)."""
    gone = min(GONE, end or GONE); return float(max(0.0, min(1.0, t / POP)) * max(0.0, min(1.0, (gone - t) / (GONE - FADE))))
def size(t): return 1 - .10 * max(0.0, 1 - max(0.0, t) / POP) ** 2           # it grows into its place and never past the margins
def gone(end=None): return round(min(GONE, end or GONE), 2)

def draw(img, pic, x, y, t, end=None):
    """The hook on one frame. pic: BGRA, x and y: its centre."""
    import look
    a = alpha(t, end)
    if a > .004: k = size(t); look.paste(img, pic if k > .998 else look.scaled(pic, k), x, y, a)

# ---------------------------------------------------------------- the loop
def bridge(img, first, left):
    """The picture that has `left` pictures after it, flowing into the opening one. Untouched before the last three."""
    if first is None or left >= len(BRIDGE): return img
    mix, white = BRIDGE[len(BRIDGE) - 1 - left]; k = (1 - white); return np.clip(img.astype(np.float32) * (k * (1 - mix)) + first.astype(np.float32) * (k * mix) + np.float32(WARM) * white, 0, 255).astype(np.uint8)

class Loop:
    """Takes every picture of a video on its way to the encoder and lets the last three flow into the first one, however many there are."""
    def __init__(s, write, on=True): s.write, s.on, s.first, s.wait = write, on, None, []
    def add(s, img):
        if not s.on: return s.write(img)
        if s.first is None: s.first = img.copy()
        s.wait.append(img)
        if len(s.wait) > len(BRIDGE): s.write(s.wait.pop(0))
    def close(s):
        for i, img in enumerate(s.wait): s.write(bridge(img, s.first, len(s.wait) - 1 - i))
        s.wait = []

def patches(first):
    """The same bridge as three see-through pictures (BGRA) for ffmpeg's overlay, the first one for the third picture from the end."""
    out = []
    for mix, white in BRIDGE:
        k = 1 - white; a = 1 - k * (1 - mix); c = np.clip((first.astype(np.float32) * (k * mix) + np.float32(WARM) * white) / a, 0, 255).astype(np.uint8); out.append(np.dstack([c, np.full(c.shape[:2], round(a * 255), np.uint8)]))
    return out
