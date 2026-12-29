"""Where to point the 9:16 crop: finds faces (YuNet), measures lip movement (MediaPipe) and pans to whoever is talking."""
from pathlib import Path
import cv2, numpy as np
ROOT = Path(__file__).resolve().parent.parent; _lm = None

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

def sideways(det, small):
    """Faces lying on their side (someone on the floor): look again with the picture turned. Boxes come back in the upright picture."""
    H_, W_ = small.shape[:2]; out = []; det.setInputSize((H_, W_))
    for turn, back in ((cv2.ROTATE_90_CLOCKWISE, lambda x, y, w, h: (y, H_ - x - w, h, w)), (cv2.ROTATE_90_COUNTERCLOCKWISE, lambda x, y, w, h: (W_ - y - h, x, h, w))):
        _, b = det.detect(cv2.rotate(small, turn)); out += [np.float32(back(*q[:4])) for q in (b if b is not None else [])]
    det.setInputSize((W_, H_)); return out

def crop_path(it, n, fps, w, h, focus="auto", talking=None):
    """Crop centre (0..1) per frame. The crop always fills the frame: with nobody found, it stays in the middle."""
    if focus == "fit": return [.5] * n
    if isinstance(focus, (int, float)): return [float(focus)] * n
    dh = int(480 * h / w) // 2 * 2; det = cv2.FaceDetectorYN.create(str(ROOT / "tools/models/yunet.onnx"), "", (480, dh), .6); k = w / 480
    step = max(1, round(fps / 8)); cuts, seen, prev = [0], [], None
    for i, f in enumerate(it):
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.int16)
        cut = prev is not None and np.abs(g - prev).mean() > 24 and i - cuts[-1] > fps * .3; prev = g
        if cut: cuts.append(i)
        if i % step and not cut: continue
        small = cv2.resize(f, (480, dh)); _, b = det.detect(small); b = [q[:4] for q in (b if b is not None else []) if q[2] > 14] or [q for q in sideways(det, small) if q[2] > 14]; b = sorted([q * k for q in b], key=lambda q: -q[2])[:4]
        b = [q for q in b if q[2] > .35 * b[0][2]]                                  # ignore small faces far behind
        seen.append((i, [((q[0] + q[2] / 2) / w, q[2] / w, lip_gap(f, q) if len(b) > 1 and focus == "auto" else None) for q in b]))
    view = min(1, h * 9 / 16 / w); out = []
    for a, b in zip(cuts, cuts[1:] + [n]):
        S = [(i, fs) for i, fs in seen if a <= i < b]; tracks = []
        for j, (i, fs) in enumerate(S):
            free = list(range(len(tracks)))
            for x, s, l in fs:
                m = min(free, key=lambda q: abs(tracks[q][-1][1] - x), default=None)
                if m is not None and abs(tracks[m][-1][1] - x) < .1: tracks[m].append((j, x, s, l)); free.remove(m)
                else: tracks.append([(j, x, s, l)])
        tracks = [t for t in tracks if len(t) >= max(1, .2 * len(S))]
        if not tracks or sum(bool(fs) for _, fs in S) < max(1, .25 * len(S)): out += [.5] * (b - a); continue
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
        t = np.interp(np.arange(a, b), [i for i, _ in S], x); q = int(fps * .5) | 1
        out += list(np.convolve(np.pad(t, q // 2, mode="edge"), np.hanning(q + 2)[1:-1] / np.hanning(q + 2).sum(), "valid"))
    return out
