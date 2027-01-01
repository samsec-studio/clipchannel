"""The rules for every word on a picture (user, 2026-12-31), in one place for all renderers.
  Where    12% of the width stays free left and right (the buttons of TikTok and Instagram); no hook or subtitle above y 16% or below y 70%
  Hook     Doomroast at y 22%, Lumacue drama and anime and NEARR at y 64%; in with a small pop of 0.15 s, gone between 3.8 and 4.2 s, so that the climax plays on a clean picture. The wide sport edit has none
  Words    what is said, two or three words at y 64%, the spoken one in the colour of the account
  Stream   clips cut from a stream or a creator's video on Doomroast (STREAM; user, 2027-01-01): words centred at y 68%, a thick outline, the spoken word in bright yellow, the handle far below them at y 86%, clear of chests and faces, softer pushes
  Wide     films, dramas and daily sport stand as a whole 16:9 picture on black (BOX, BOXED): the line above it at y 26%, words at y 69% and the handle at y 74% under it
  Memes    have their own places: y 12% and 86% on upright clips, 40 px above and below a wide one (meme.py; user, 2027-01-01)
  Handle   the account name, 40%, centred at y 82%, or at y 74% right under a wide picture: nobody can cut it away without cutting the clip
  Letters  4 to 7 words written for that scene, a normal sentence or lowercase: never capitals, never an opening label such as NO MERCY:, never a stock line. No line is better than a stock line
  Loop     the last three pictures flow into the first one through a soft flash, the last 0.25 s of sound swell into the opening (mixer.bridge)
Places are shares of the screen, times are seconds."""
import re
import cv2, numpy as np

SIDE, TOP, BOTTOM = .12, .16, .70
HOOK_Y, LOW_Y, LOWEST = .22, .64, .665                                       # LOWEST: how far down captions may go to leave a face free; two lines still end above BOTTOM
POP, FADE, GONE = .15, 3.8, 4.2
HANDLE_Y, UNDER_Y = .82, .74
ACCENT = {"channel_doomroast": "#FF4500", "channel_nearr": "#FFE4E6"}        # vermilion, warm ivory-rose
LABEL = re.compile(r"^\s*(?:(?i:no mercy|coldest|zero fear|the goat|the one|she knew|define \w+)|(?=[^:a-z]*[A-Z]{2})[A-Z0-9$][^:a-z]{0,28}?)\s*:(?=\s|$)\s*")      # an opening label (NO MERCY:, COLDEST:, EGO CHECK:): never on a video (user, 2026-12-31)
BRIDGE = ((.25, .10), (.50, .18), (.80, .10))                                # the last three pictures: how much of the opening picture, how much warm white
WARM = (232, 246, 255)                                                       # BGR
SHORT = {"I", "TV", "UK", "US", "USA", "EU", "UAE", "UFC", "MMA", "NBA", "NFL", "WWE", "F1", "VAR", "KO", "GOAT", "POV", "FC", "PSG", "FIFA", "UEFA", "OK", "OMG", "WTF", "LOL", "BMW", "AI", "PC", "PS5", "FBI", "CIA", "IRL", "NPC", "NYC", "LA", "DJ", "MVP", "HR", "PR", "ID", "ATM"}

PLAIN = {"y": LOW_Y, "lowest": LOWEST, "bottom": BOTTOM, "handle": HANDLE_Y, "outline": 3, "step": .13}
STREAM = {"y": .68, "lowest": .70, "bottom": .74, "handle": .86, "outline": 7, "step": .07, "accent": "#FFE600"}      # bottom: where a tilted line may end, still clear of the handle

ACTS = {"y": .50, "lowest": .50, "bottom": .62, "handle": .86, "outline": 6, "step": .07, "accent": "#2EFF5E"}      # streamer and IRL clips told in three acts (tools/acts.py; user, 2027-01-01): every word in the middle of the picture

BOX = (.341796875, .658203125)                                                # the whole 16:9 picture in the middle of black: 810 of 2560 lines (user, 2027-01-01)
BOXED = {"y": .688, "lowest": .688, "bottom": .725, "handle": UNDER_Y, "outline": 3, "step": .13, "title": .265}      # words, line and handle stand on the black, never on the picture

def accent(channel): return ACCENT.get(channel, ACCENT["channel_doomroast"])
def streamer(plan):
    """Is it a full-screen clip of a streamer or creator on Doomroast? Film scenes, memes and the two other accounts keep their own look."""
    import branding
    return plan.get("style") == "hype" and plan.get("preset") in (None, "streamer_hype") and plan.get("scene") in (None, "skit") and not plan.get("page") and branding.channel_of(plan) == "channel_doomroast"
def three_acts(plan):
    """Is it one of the clips that are told in three acts (tools/acts.py): a single moment of a streamer, not a ranking, and a story of the dark kind (tools/story_arc.py; user, 2027-01-01)? A plan with its own "acts" counts too."""
    import story_arc
    return streamer(plan) and plan.get("acts") is not False and not story_arc.warm(plan) and (story_arc.dark(plan) or story_arc.flex(plan) or isinstance(plan.get("acts"), dict)) and not (plan.get("ranks") or plan.get("variant") or plan.get("hook_cold_open") or any("rank" in s for s in plan.get("segments") or []))
def places(plan):
    """Where the words and the handle of this plan stand, and how the spoken word looks."""
    import branding, routing
    if routing.letterbox(plan): return {**BOXED, "accent": accent(branding.channel_of(plan))}
    return ({**ACTS, "y": .67, "lowest": .67, "bottom": .74} if plan.get("words_low") else ACTS) if three_acts(plan) else STREAM if streamer(plan) else {**PLAIN, "accent": accent(branding.channel_of(plan))}

# ---------------------------------------------------------------- letters
def _bare(w): return re.sub(r"[^A-Za-z0-9]", "", w)
def shouted(w): b = _bare(w); return len(re.sub(r"\d", "", b)) >= 2 and b.isupper() and b not in SHORT
def calm(word):
    """One spoken word without shouting: "WHAT" -> "what"; UFC, TV and I stay."""
    return word.lower() if shouted(word) else word

def shouting(text):
    """Is a whole line written in capitals? One word in capitals for weight is none."""
    W = [w for w in bare(text).split() if len(re.sub(r"[^A-Za-z]", "", w)) >= 2]; loud = sum(map(shouted, W)); return loud > 0 and 2 * loud > len(W) and (loud > 1 or len(W) == 1)

def bare(text):
    """The line without an opening label: "NO MERCY: He warned them twice." is "He warned them twice."."""
    t = " ".join(str(text or "").split())
    while m := LABEL.match(t): t = t[m.end():]
    return t

def quiet(text):
    """The line as it may stand on a video: no opening label, and a normal sentence when it was written in capitals."""
    t = bare(text)
    if shouting(t): t = " ".join(map(calm, t.split())); t = re.sub(r"[A-Za-z]", lambda m: m[0].upper(), t, count=1)
    return t

def sentence(text):
    """The line of a meme: an ordinary sentence with a capital at its start (user, 2027-01-01)."""
    t = re.sub(r"\bi\b(?=$|[\s'’,.!?])", "I", quiet(text)); return re.sub(r"[A-Za-z]", lambda m: m[0].upper(), t, count=1)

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
    def __init__(s, write, on=True, box=None, soft=0): s.write, s.on, s.box, s.first, s.wait, s.soft = write, on, box, None, [], soft      # soft: so many pictures dissolve slowly into the opening, without any flash (warm stories); box: (first, last) line of a wide picture on black; the flash stays inside it
    def add(s, img):
        if not s.on: return s.write(img)
        if s.first is None: s.first = img.copy()
        s.wait.append(img)
        if len(s.wait) > (s.soft or len(BRIDGE)): s.write(s.wait.pop(0))
    def close(s):
        for i, img in enumerate(s.wait):
            if s.soft: x = (i + 1) / (len(s.wait) + 1); s.write(cv2.addWeighted(img, 1 - x * x * (3 - 2 * x), s.first, x * x * (3 - 2 * x), 0)); continue
            new = bridge(img, s.first, len(s.wait) - 1 - i)
            if s.box and new is not img: new[:s.box[0]] = img[:s.box[0]]; new[s.box[1]:] = img[s.box[1]:]
            s.write(new)
        s.wait = []

def patches(first):
    """The same bridge as three see-through pictures (BGRA) for ffmpeg's overlay, the first one for the third picture from the end."""
    out = []
    for mix, white in BRIDGE:
        k = 1 - white; a = 1 - k * (1 - mix); c = np.clip((first.astype(np.float32) * (k * mix) + np.float32(WARM) * white) / a, 0, 255).astype(np.uint8); out.append(np.dstack([c, np.full(c.shape[:2], round(a * 255), np.uint8)]))
    return out
