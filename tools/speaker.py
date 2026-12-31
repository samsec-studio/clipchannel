"""Where to point the 9:16 crop: finds faces (YuNet), measures lip movement (MediaPipe) and pans to whoever is talking."""
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent; _lm = None
SOFT, MARGIN = .2, .18          # a face blurrier than this is out of focus; in slow motion the subject stays this far (share of the crop) from its edges

def sharpness(small, q):
    """How in focus a face box is, whatever the light."""
    x, y, w, h = [int(v) for v in q]; c = small[max(0, y):max(0, y + h), max(0, x):max(0, x + w)]
    if not c.size: return 0.0
    c = cv2.cvtColor(c, cv2.COLOR_BGR2GRAY); return float(cv2.Laplacian(c, cv2.CV_64F).var() / (c.var() + 25))

def action(prev, now):
    """Where the moving, in-focus thing is (0..1 across), from optical flow with the camera's own movement taken out. nan when nothing moves."""
    flow = cv2.calcOpticalFlowFarneback(prev, now, None, .5, 3, 15, 3, 5, 1.2, 0); move = np.linalg.norm(flow - np.median(flow.reshape(-1, 2), axis=0), axis=2)
    w = move * cv2.GaussianBlur(np.abs(cv2.Laplacian(now, cv2.CV_32F)), (0, 0), 6); w = np.where(w >= np.percentile(w, 90), w, 0).sum(0)
    if move.max() < .8 or w.sum() <= 0: return np.nan
    return float((w * np.arange(len(w))).sum() / w.sum() / (len(w) - 1))

def follow(x, gone, act):
    """Where the face is lost, glide to the action; with nothing moving, stay put."""
    at = x[0] if not gone[0] else next((v for v in act if np.isfinite(v)), .5); out = np.array(x, float)
    for j in range(len(out)):
        if not gone[j]: at = out[j]
        elif np.isfinite(act[j]): at += .3 * (act[j] - at)
        out[j] = at
    return out

def lip_gap(f, b):
    global _lm
    import mp_vision as v
    if _lm is None: _lm = v.face_landmarker()
    cx, cy, r = b[0] + b[2] / 2, b[1] + b[3] / 2, max(b[2], b[3]); h, w = f.shape[:2]
    c = f[int(max(0, cy - r)):int(min(h, cy + r)), int(max(0, cx - r)):int(min(w, cx + r))]
    if min(c.shape[:2]) < 24: return None
    q = _lm.detect(v.image(cv2.cvtColor(cv2.resize(c, (256, 256)), cv2.COLOR_BGR2RGB)))
    if not q.face_landmarks: return None
    p = q.face_landmarks[0]; d = lambda i, j: np.hypot(p[i].x - p[j].x, p[i].y - p[j].y); return float(d(13, 14) / max(1e-6, d(10, 152)))

def steady(gaps, fps=8, least=1.3):
    """[(first, last + 1)] of the stretches in which a mouth keeps its shape (shut, or a little open while listening). gaps: lip_gap of every picture, None without a face."""
    out = []; i = 0
    while i < len(gaps):
        if gaps[i] is None: i += 1; continue
        j = i + 1; lo = hi = gaps[i]
        while j < len(gaps) and gaps[j] is not None and abs(gaps[j] - gaps[j - 1]) <= .014 and max(hi, gaps[j]) - min(lo, gaps[j]) <= .03: lo, hi = min(lo, gaps[j]), max(hi, gaps[j]); j += 1
        if (j - i) / fps >= least: out.append((i, j)); i = j
        else: i += 1
    return out

def silent(src, a, b, fps=8):
    """[(from, to)] in seconds: the parts of a shot in which the largest face is seen and does not speak. A still picture cannot tell that, the lips over time can."""
    import kdrama
    sw, sh, _ = kdrama.probe(str(src)); h = int(960 * sh / sw / 2) * 2; det = kdrama.finder(960, h, 1); gaps = []
    for f in kdrama.decode(kdrama.proxy(src), a, b - a, fps, 960, h):
        _, B = det.detect(f); gaps.append(lip_gap(f, max(B, key=lambda q: q[3])) if B is not None and len(B) else None)
    return [(round(a + i / fps, 2), round(a + (j - 1) / fps, 2)) for i, j in steady(gaps, fps)]

def sideways(det, small):
    """Faces lying on their side (someone on the floor): look again with the picture turned. Boxes come back in the upright picture."""
    H_, W_ = small.shape[:2]; out = []; det.setInputSize((H_, W_))
    for turn, back in ((cv2.ROTATE_90_CLOCKWISE, lambda x, y, w, h: (y, H_ - x - w, h, w)), (cv2.ROTATE_90_COUNTERCLOCKWISE, lambda x, y, w, h: (W_ - y - h, x, h, w))):
        _, b = det.detect(cv2.rotate(small, turn)); out += [np.float32(back(*q[:4])) for q in (b if b is not None else [])]
    det.setInputSize((W_, H_)); return out

def keyed(shots, n, fps, start, speed, glide=.4):
    """Hand-set framing for a conversation: [[source time, centre 0..1], ...]. The picture glides to each new centre."""
    K = sorted(shots); out = []
    for i in range(n):
        t = start + i / fps * speed; x = K[0][1]
        for (_, before), (at, to) in zip(K, K[1:]):
            u = min(1.0, max(0.0, (t - at + glide / 2) / glide))
            if u: x = before + (to - before) * u * u * (3 - 2 * u)
        out.append(float(x))
    return out

def crop_path(it, n, fps, w, h, focus="auto", talking=None, start=0.0, speed=1.0, far=False):
    """Crop centre (0..1) per frame. far: film scenes, where somebody small in a wide shot is still the subject. The crop always fills the frame: with nobody found it stays in the middle, or on the action in a close-up."""
    if isinstance(focus, list): return keyed(focus, n, fps, start, speed)
    if focus == "fit": return [.5] * n
    if isinstance(focus, (int, float)): return [float(focus)] * n
    dh = int(480 * h / w) // 2 * 2; det = cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (480, dh), .6); k = w / 480
    step = max(1, round(fps / 8)); cuts, seen, prev = [0], [], None; acts, blurred, last = {}, set(), None; gh = int(320 * h / w) // 2 * 2
    for i, f in enumerate(it):
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.int16)
        cut = prev is not None and np.abs(g - prev).mean() > 24 and i - cuts[-1] > fps * .3; prev = g
        if cut: cuts.append(i); last = None
        if i % step and not cut: continue
        gray = cv2.cvtColor(cv2.resize(f, (320, gh)), cv2.COLOR_BGR2GRAY); acts[i] = np.nan if last is None else action(last, gray); last = gray
        small = cv2.resize(f, (480, dh)); _, b = det.detect(small); b = [q[:4] for q in (b if b is not None else []) if q[2] > 14] or [q for q in sideways(det, small) if q[2] > 14]
        away = []
        if far and not b: det.setInputSize((w, h)); _, r = det.detect(f); det.setInputSize((480, dh)); away = [q[:4] / k for q in (r if r is not None else []) if q[2] > 14 and q[-1] >= .6]
        big = max((q[2] for q in b), default=0); b = [q for q in b if q[2] > .35 * big]      # tiny faces far behind go first, or a moving (smeared) subject loses to them
        sharp = [q for q in b if sharpness(small, q) >= (SOFT / 2 if speed < 1 else SOFT)]      # slow motion is action: a smeared face is still the subject
        if len(sharp) < len(b): blurred.add(i)
        b = sorted([q * k for q in sharp + away], key=lambda q: -q[2])[:4]
        b = [q for q in b if q[2] > .35 * b[0][2]]                                  # ignore small faces far behind
        seen.append((i, [((q[0] + q[2] / 2) / w, q[2] / w, lip_gap(f, q) if len(b) > 1 and focus == "auto" else None) for q in b]))
    view = min(1, h * 9 / 16 / w); out = []
    for a, b in zip(cuts, cuts[1:] + [n]):
        S = [(i, fs) for i, fs in seen if a <= i < b]; tracks = []
        for j, (i, fs) in enumerate(S):
            free = list(range(len(tracks)))
            for x, s, l in fs:
                m = min(free, key=lambda q: abs(tracks[q][-1][1] - x), default=None)
                if m is not None and abs(tracks[m][-1][1] - x) < min(.25, .1 * (j - tracks[m][-1][0])): tracks[m].append((j, x, s, l)); free.remove(m)      # a skipped frame must not split one person in two
                else: tracks.append([(j, x, s, l)])
        tracks = [t for t in tracks if len(t) >= max(1, .2 * len(S))]; act = [acts[i] for i, _ in S]
        if not tracks or sum(bool(fs) for _, fs in S) < max(1, .25 * len(S)):
            if S and any(i in blurred for i, _ in S) and np.isfinite(act).any():       # a close-up of hands or a thing, faces only blurred behind
                x = follow(np.full(len(S), .5), np.ones(len(S), bool), act); out += list(np.interp(np.arange(a, b), [i for i, _ in S], x))
            else: out += [.5] * (b - a)
            continue
        m = len(S); X = np.array([np.interp(np.arange(m), [q[0] for q in t], [q[1] for q in t]) for t in tracks]); Z = np.array([np.mean([q[2] for q in t]) for t in tracks]); A = np.zeros((len(tracks), m))
        for r, t in enumerate(tracks):
            p = [(q[0], q[3]) for q in t if q[3] is not None]
            if len(p) > 3:
                v = np.interp(np.arange(m), [q[0] for q in p], [q[1] for q in p]); A[r] = np.convolve(np.pad(np.abs(np.diff(v, prepend=v[0])), 4, mode="edge"), np.ones(9) / 9, "valid")
        A = A * np.sqrt(Z / Z.max())[:, None]
        if focus == "left": who = np.full(m, X.mean(1).argmin())
        elif focus == "right": who = np.full(m, X.mean(1).argmax())
        else:
            cur = int(np.argmax(A[:, :max(1, int(fps / step))].mean(1))) if A.max() > .004 else int(Z.argmax()); who, lead, since = [], 0, 99
            for j in range(m):
                c = int(A[:, j].argmax()); speech = talking is None or talking[min(len(talking) - 1, S[j][0])]
                lead = lead + 1 if speech and c != cur and A[c, j] > max(.006, 1.35 * A[cur, j]) else 0; since += 1
                if lead >= 3 and since > 8: cur, lead, since = c, 0, 0                # clearly talking for 0.4 s, and at least 1 s since the last switch
                who.append(cur)
            who = np.array(who)
        x = np.zeros(m); s = 0
        for e in [*(np.flatnonzero(np.diff(who)) + 1), m]:
            v = X[who[s], s:e]
            for q in range(len(tracks)):                                              # someone right next to the speaker: keep both in view
                if q != who[s] and abs(X[q, s:e].mean() - v.mean()) < view * .5: v = (v + X[q, s:e]) / 2; break
            x[s:e] = np.median(v) if np.ptp(v) < .07 else v; s = e
        gone = np.convolve(np.pad(np.array([not fs for _, fs in S], float), 2, mode="edge"), np.ones(5) / 5, "valid") > .5      # no sharp face for most of 0.6 s
        x = follow(x, gone, act)
        t = np.interp(np.arange(a, b), [i for i, _ in S], x); q = int(fps * .5) | 1
        smooth = np.convolve(np.pad(t, q // 2, mode="edge"), np.hanning(q + 2)[1:-1] / np.hanning(q + 2).sum(), "valid")
        if speed < 1: smooth = np.clip(smooth, t - (.5 - MARGIN) * view, t + (.5 - MARGIN) * view)      # slow motion: never half out of frame
        out += list(smooth)
    return out
