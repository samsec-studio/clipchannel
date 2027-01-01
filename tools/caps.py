"""Captions (ASS): two or three big words at a time that pop in, white with a crisp black outline, the spoken one in the colour of the account (user, 2026-12-31); a line with a hype word is tilted, with that word bigger. Places and colours: onscreen.py."""
from pathlib import Path
from PIL import ImageFont
import onscreen
from common import FONT, FONT_NAME
from look import DW as W, DH as H, rgb                        # written for 1080x1920; libass scales everything to the finished size
def col(c): r, g, b = rgb(c); return f"&H{b:02X}{g:02X}{r:02X}&"
def key(w): return "".join(ch for ch in w.lower() if ch.isalnum())
def tm(t): t = max(0, t); return f"{int(t//3600)}:{int(t//60)%60:02d}:{t%60:05.2f}"
SPRING = r"\fscx122\fscy122\t(0,90,\fscx100\fscy100)"
SIDE, WIDE = round(onscreen.SIDE * W), 1080 * (1 - 2 * onscreen.SIDE) - 8      # the margins, and how wide a line may be with its outline
HEAD = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: T,{FONT_NAME},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H60000000,0,0,0,0,100,100,0,0,1,3,1,5,{SIDE},{SIDE},0,1
Style: P,{FONT_NAME},54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H60000000,0,1,0,0,100,100,2,0,1,2,2,5,{SIDE},{SIDE},0,1
Style: Box,{FONT_NAME},62,&H00101010,&H00101010,&H00FFFFFF,&H00FFFFFF,0,0,0,0,100,100,0,0,3,18,0,5,{SIDE},{SIDE},0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
_f = ImageFont.truetype(str(FONT), 200); EM = sum(_f.getmetrics()) / 200                     # libass counts the whole line height as the font size, designers count the em
def fit(text, em, width):
    """ASS font size for text of em pixels, smaller if it would be wider than width."""
    w = _f.getlength(text) / 200; return round(min(em, width / max(w, .1)) * EM)

def chunks(words, hype):
    """Two or three words that belong together. A single word only when it stands alone in time."""
    G = []; g = []; text = lambda q: " ".join(x["w"] for x in q)
    for w in words:
        if g and (len(g) >= 3 or len(text(g + [w])) > 17 or w["s"] - g[-1]["e"] > .5 or g[-1]["w"][-1:] in ".?!" or w["piece"] != g[-1]["piece"]): G.append(g); g = []
        g.append(w)
    if g: G.append(g)
    i = 0
    while i < len(G):                                                      # join lonely words to a neighbour
        if len(G[i]) == 1:
            for j in (i + 1, i - 1):
                if 0 <= j < len(G):
                    a, b = sorted((i, j)); q = G[a] + G[b]
                    if len(q) <= 3 and len(text(q)) <= 18 and G[b][0]["s"] - G[a][-1]["e"] < .55 and G[a][0]["lim"] == G[b][0]["lim"]: G[a:b + 1] = [q]; i = max(0, a - 1); break
        i += 1
    return G

CAPTION_Y = round(onscreen.LOW_Y * H)                   # y 64% (user, 2026-12-31): the lower third, above the buttons of the apps
def write(fname, words, total, hype, labels=(), hook=None, hook_time=(0, onscreen.GONE), page=None, glow=True, y=CAPTION_Y, banner=None, active=onscreen.ACCENT["channel_doomroast"], place=onscreen.PLAIN):
    y = int(min(max(y, round(place["y"] * H)), round(place["lowest"] * H))); ev = []; flip = 0; safe = lambda s: onscreen.calm(s).replace("{", "").replace("}", "").replace("\\", "").strip().rstrip(".,")
    def put(a, b, style, tags, text, plain, c="white", halo=True, soft="&HB0&", who="", ink=True):
        if halo and glow: ev.append(f"Dialogue: 0,{tm(a)},{tm(b)},{style},{who},0,0,0,,{{{tags}\\1a&HFF&\\4a&HFF&\\3c{col(c)}\\3a{soft}\\bord12\\blur12\\shad0}}{plain}"); ev.append(f"Dialogue: 1,{tm(a)},{tm(b)},{style},{who},0,0,0,,{{{tags}\\1a&HFF&\\bord7\\blur2\\shad3}}{plain}")
        if ink: ev.append(f"Dialogue: 2,{tm(a)},{tm(b)},{style},{who},0,0,0,,{{{tags}}}{text}")
    G = chunks(words, hype); bord = "" if place["outline"] == 3 else f"\\bord{place['outline']}"
    for i, g in enumerate(G):
        a = g[0]["s"]; nxt = G[i + 1][0]["s"] if i + 1 < len(G) else total; end = min(nxt if nxt - g[-1]["e"] < .6 else g[-1]["e"] + .45, g[-1]["lim"]); T = [safe(x["w"]) for x in g]; hot = [hype.get(key(x["w"])) for x in g]
        if end - a < .05: continue
        big = next((c for c in hot if c), None); em = 98 if big else 88; size = fit(" ".join(T), em, WIDE); flip += bool(big); up = int(size * 1.14); size = int(size * (.96 if big else 1))
        wide = _f.getlength(" ".join(T)) / 200 * (up if big else size) / EM; k = min(1, .94 * WIDE / max(1, wide)); size, up = int(size * k), int(up * k); pop = int(100 * min(1.18, WIDE / max(1, wide * k)))      # the pop-in stays inside the safe edges
        line = lambda j: " ".join("{\\1c" + col(active if i == j else "white") + (f"\\fs{up}" if h else f"\\fs{size}") + "}" + t for i, (t, h) in enumerate(zip(T, hot)))
        tilt = (3.5 if flip % 2 else -3.5) if big else 0; still = f"\\pos(540,{y})\\frz{tilt}"; tags = still + f"\\fscx{pop}\\fscy{pop}\\t(0,90,\\fscx100\\fscy100)"
        turn = [a, *(min(end, max(a, x["s"])) for x in g[1:]), end]         # each word is lit from its own start to the start of the next one
        for j, (u, v) in enumerate(zip(turn, turn[1:])):
            if v - u < .02: continue
            move = tags if u - a < .02 else still + f"\\fscx{(q := round(100 + (pop - 100) * max(0, 1 - (u - a) / .09)))}\\fscy{q}" + (f"\\t(0,{round(90 - 1000 * (u - a))},\\fscx100\\fscy100)" if u - a < .09 else ""); put(u, v, "T", move + bord, line(j), "", halo=False, who="caption")
    vanish = lambda a, b: f"\\fad({round(1000 * onscreen.POP)},{round(1000 * (onscreen.GONE - onscreen.FADE))})"; middle = round(onscreen.HOOK_Y * H)
    if hook:
        hook = "\\N".join(onscreen.quiet(hook.replace("\\N", " ¦ ")).split(" ¦ "))
        if "\\N" not in hook and len(hook) > 12: i = min((i for i, ch in enumerate(hook) if ch == " "), key=lambda i: abs(i - len(hook) / 2), default=None); hook = hook if i is None else hook[:i] + "\\N" + hook[i + 1:]
        q = hook.split("\\N"); put(*hook_time, "T" if glow else "Box", f"\\pos(540,{middle})\\fs{fit(max(q, key=len), 84, WIDE)}{vanish(*hook_time)}", hook, hook, halo=False)
    if banner: banner = onscreen.quiet(banner); q = banner.split("\\N"); put(0, min(onscreen.GONE, total), "Box", f"\\pos(540,{middle})\\fs{fit(max(q, key=len), 72, WIDE - 36)}{vanish(0, total)}", banner, banner, halo=False)
    for at, l in labels:
        c = l.get("color", "white"); put(at, min(total, at + l.get("dur", 2)), "T", f"\\pos({int(l.get('x', .5) * W)},{int(l.get('y', .61) * H)})\\fs{fit(l['text'], l.get('size', 120), WIDE / 1.22)}{SPRING}", "{\\1c" + col(c) + "}" + l["text"], l["text"], c, soft="&H60&")
    if page:
        t = 0.0; ps = fit(page, 44, 700); x0 = 540 - _f.getlength(page) / 200 * ps / EM / 2
        while t < total:
            for s, d in [(page[:i] + "|", .07) for i in range(len(page) + 1)] + [(page + c, .4) for c in "|\u00a0|\u00a0|\u00a0"] + [(page[:i] + "|", .04) for i in range(len(page), -1, -1)]:
                if t >= total: break
                put(t, min(total, t + d), "P", "\\an4\\pos(%d,%d)\\alpha&H99&\\fs%d" % (x0, round(onscreen.HANDLE_Y * H), ps), s, s); t += d
            t += .5
    Path(fname).write_text(HEAD + "\n".join(ev), encoding="utf-8-sig")
