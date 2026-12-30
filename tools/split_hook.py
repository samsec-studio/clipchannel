"""Open loop: for the first 1.4 s a small rounded card shows the reaction that is coming, then shrinks into the picture.
Switch on with "reaction_pip": true in a plan. Only used when the climax comes after 4 s."""
import subprocess
import cv2, numpy as np
import look
from look import U, W, H
SHOW, LEAVE, AFTER, PW, PH = 1.4, .35, 4.0, int(280 * U), int(373 * U)

def wanted(plan, climax): return bool(plan.get("reaction_pip")) and climax is not None and climax > AFTER

def grab(src, t):
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=-2:'min(ih,2160)':flags=lanczos", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)

def card(frame):
    """BGRA card with a white rim, cut around the biggest face."""
    h, w = frame.shape[:2]; f = max(look.faces(frame), key=lambda q: q[2], default=None)
    cx, cy = (f[0] + f[2] / 2, f[1] + f[3] / 2) if f is not None else (w / 2, h * .4)
    ch = int(min(h, max(h * .45, f[3] * 2.6 if f is not None else h * .8))); cw = min(w, int(ch * PW / PH))
    x = int(np.clip(cx - cw / 2, 0, w - cw)); y = int(np.clip(cy - ch / 2, 0, h - ch))
    pic = cv2.resize(frame[y:y + ch, x:x + cw], (PW, PH), interpolation=cv2.INTER_AREA)
    def rounded(inset, r):
        m = np.zeros((PH * 2, PW * 2), np.uint8); a, b, c, d = inset * 2, inset * 2, (PW - inset) * 2 - 1, (PH - inset) * 2 - 1; r *= 2
        cv2.rectangle(m, (a + r, b), (c - r, d), 255, -1); cv2.rectangle(m, (a, b + r), (c, d - r), 255, -1)
        for p in ((a + r, b + r), (c - r, b + r), (a + r, d - r), (c - r, d - r)): cv2.circle(m, p, r, 255, -1, cv2.LINE_AA)
        return cv2.resize(m, (PW, PH), interpolation=cv2.INTER_AREA)
    outer, inner = rounded(0, int(30 * U)), rounded(int(6 * U), int(25 * U)); k = (inner / 255)[:, :, None]
    rgb = (pic * k + 255 * (1 - k)).astype(np.uint8)
    return np.dstack([rgb, outer])

def box(x, y): return [x / W, y / H, (x + PW) / W, (y + PH) / H]

def draw(img, c, t, x, y):
    """x, y = top-left corner."""
    if t >= SHOW: return
    f = 1 + .12 * max(0, 1 - t / .2) ** 3; alpha = min(1, .4 + t / .1); cx, cy = x + PW / 2, y + PH / 2
    if t > SHOW - LEAVE:
        k = ((t - (SHOW - LEAVE)) / LEAVE) ** 3; f = 1 - .7 * k; alpha = 1 - k; cx += (W / 2 - cx) * k * .5; cy += (H * .42 - cy) * k * .5
    look.paste(img, look.scaled(c, f) if abs(f - 1) > .004 else c, cx, cy, alpha)
