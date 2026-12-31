"""Camera physics for zoom punches, and the directional blur on hard cuts. Times are in 30 fps frames, so 30 and 60 fps videos move alike."""
import cv2, numpy as np
SNAP, SETTLE, OVER = 3 / 30, 12 / 30, .15        # 3 frames in, 12 frames to settle, 15% past the target

def punch(d, hold=1.9, out=.3):
    """How far a zoom punch is in, d seconds after its beat: 0 = not at all, 1 = the full step."""
    if not 0 <= d < hold + out: return 0.0
    if d < SNAP: return float((1 + OVER) * (1 - (1 - d / SNAP) ** 3))
    if d < SNAP + SETTLE: x = (d - SNAP) / SETTLE; return float(1 + OVER * (1 - x) ** 3 * np.cos(1.5 * np.pi * x))
    return 1.0 if d < hold else float((1 - (d - hold) / out) ** 3)

def push(d, rise=.9, hold=.5, back=.6):
    """A slow push-in on a blow, 0 to 1: it is half way in when the blow lands, and goes back softly."""
    d += rise / 2; x = d / rise if d < rise else 1.0 if d < rise + hold else 1 - (d - rise - hold) / back
    x = min(1.0, max(0.0, x)); return float(x * x * (3 - 2 * x))

def ffmpeg_punch(extra, fps):
    """The same snap and settle as a zoompan expression: 1 before, 1 + extra after."""
    t = f"(on/{fps})"; x = f"(({t}-{SNAP:.4f})/{SETTLE:.4f})"
    return f"1+{extra:.4f}*if(lt({t},{SNAP:.4f}),{1 + OVER}*(1-pow(1-{t}/{SNAP:.4f},3)),if(lt({t},{SNAP + SETTLE:.4f}),1+{OVER}*pow(1-{x},3)*cos(4.7124*{x}),1))"

def blur(img, length, vertical=False):
    n = int(length) | 1
    if n < 5: return img
    return cv2.filter2D(img, -1, np.full((n, 1) if vertical else (1, n), 1 / n, np.float32), borderType=cv2.BORDER_REPLICATE)

def cut_blur(img, d, vertical=False):
    """d = seconds from the cut. Three 30 fps frames are smeared, the one on the cut the most."""
    w = 1.5 / 30
    return blur(img, 121 * img.shape[1] / 1080 * (1 - .6 * abs(d) / w), vertical) if -w <= d < w else img
