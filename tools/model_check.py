"""Can a model screen the shots of a pack? Measured before it gets the job (user, 2027-01-01).
Numbered sheets like those of scene_indexer.tag, made of clean shots from the private vault; a third of each sheet is spoiled on purpose (a subtitle, a corner logo, a mark across the picture, a smeared picture),
so the right answer is known. Every model gets each sheet twice, the second time in another order: it has to find the spoiled ones, keep the clean ones, and say the same about a shot wherever it stands.
   python tools/model_check.py MODEL [MODEL ...]      prints numbers only (the log is public); the sheets go to state/check/ in the vault"""
import json, os, random, statistics as st, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
SPOIL = ("subtitle", "logo", "across", "smear"); PASS = 55                  # the slicer keeps clean shots over 55

def spoil(img, how, n=0):
    """One tile (300x168) with a fault that a pack really has."""
    import cv2, numpy as np
    img = img.copy(); h, w = img.shape[:2]
    def write(text, x, y, size, color=(255, 255, 255)): cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_DUPLEX, size, (0, 0, 0), 3, cv2.LINE_AA); cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_DUPLEX, size, color, 1, cv2.LINE_AA)
    if how == "subtitle": write(("I told you not to come back", "We have to leave tonight", "You never asked me why")[n % 3], 50, h - 14, .42)
    elif how == "logo": write(("tvN", "MBC", "@editpacks")[n % 3], w - (92 if n % 3 == 2 else 46), 22, .45)
    elif how == "across": top = img.copy(); cv2.putText(top, "SCENEPACK", (40, h // 2 + 10), cv2.FONT_HERSHEY_DUPLEX, 1.2, (255, 255, 255), 3, cv2.LINE_AA); img = cv2.addWeighted(top, .55, img, .45, 0)
    else: img = cv2.filter2D(img, -1, np.ones((1, 31), np.float32) / 31)
    return img

def tiles(channel, many, folder):
    """[(picture, its stored rate)]: the middle frame of shots from different arcs."""
    import cv2, r2
    L = []
    for k in sorted(k for k, _, _ in r2.listing(f"raw/{channel}/shots/") if k.endswith("index.json")): L += [(k.rsplit("/", 1)[0] + "/" + q["file"], q.get("rate")) for q in r2.get_json(k)["shots"]]
    random.Random(7).shuffle(L); out = []
    for k, rate in L:
        if len(out) == many: break
        f = Path(folder) / "shot.mp4"; r2.get(k, f); v = cv2.VideoCapture(str(f)); v.set(cv2.CAP_PROP_POS_FRAMES, int(v.get(cv2.CAP_PROP_FRAME_COUNT)) // 2); good, x = v.read(); v.release(); f.unlink()
        if good: out.append((cv2.resize(x, (300, 168), interpolation=cv2.INTER_AREA), rate))
    return out

def sheets(channel, folder, many=72):
    """Sheets of 36: [(number of the shot, picture, its stored rate, its fault or None)]."""
    T = tiles(channel, many, folder); out = []
    for a in range(0, len(T) - 35, 36):
        bad = {i: SPOIL[n % 4] for n, i in enumerate(random.Random(a).sample(range(36), 12))}
        out.append([(a + i, spoil(x, bad[i], i) if i in bad else x, rate, bad.get(i)) for i, (x, rate) in enumerate(T[a:a + 36])])
    return out

def score(rows):
    """Numbers of one model. rows: [(shot, its stored rate, its fault or None, first answer, second answer)], answers as scene_indexer.tag gives them or None."""
    said = [(r, b, q) for _, r, b, *Q in rows for q in Q if q]; keep = lambda q: q["clean"] and q["rate"] > PASS
    share = lambda L: round(sum(L) / len(L), 2) if L else None; both = [(p, q) for *_, p, q in rows if p and q]
    return {"answered": share([bool(q) for *_, p, q2 in rows for q in (p, q2)]), "spoiled found": {h: share([not q["clean"] for _, b, q in said if b == h]) for h in SPOIL}, "spoiled let through": share([keep(q) for _, b, q in said if b]),
            "clean called dirty": share([not q["clean"] for _, b, q in said if not b]), "clean kept": share([keep(q) for _, b, q in said if not b]), "rate, middle": st.median([q["rate"] for _, _, q in said]) if said else None,
            "off the stored rate": round(st.mean([q["rate"] - r for r, b, q in said if not b and r is not None]), 1) if said else None, "same verdict in both orders": share([keep(p) == keep(q) for p, q in both]), "rate moves by": round(st.mean([abs(p["rate"] - q["rate"]) for p, q in both]), 1) if both else None}

def main(models):
    import auto_director as brain, gemini, r2, scene_indexer
    scene_indexer.LEVEL = {False: 0, True: 0}                                # the marks as the model gives them
    os.environ.pop("OPENAI_API_KEY", None); brain.DOWN.add("OPENAI"); D = tempfile.TemporaryDirectory(); S = [(c, s) for c in ("channel_lumacue", "channel_nearr") for s in sheets(c, D.name)]; Q = []
    for n, (c, s) in enumerate(S):
        for turned in (0, 1):
            order = s[:]; turned and random.Random(99 + n).shuffle(order); f = scene_indexer.picture([x for _, x, _, _ in order], Path(D.name) / f"{n}{turned}.jpg"); Q.append((n, c, order, f)); r2.put(f"state/check/{n}{turned}.jpg", f)
    print(f"{len(S)} sheets of 36, each in two orders", flush=True); all_ = {}
    for m in models:
        gemini.MODELS = (m,); gemini.SCREENER = m; gemini.PATIENCE = 200; by = {}; took = []; none = 0
        for n, c, order, f in Q:
            brain.DOWN.discard("GEMINI"); t = time.time(); got = scene_indexer.tag(f, 36, *([c] if c in scene_indexer.QUIET else [])); took.append(round(time.time() - t, 1)); none += not got
            for i, (shot, _, rate, bad) in enumerate(order, 1): by.setdefault((n, shot), [shot, rate, bad]).append(got.get(i))
        for c in sorted({c for c, _ in S}): R = [v for (n, _), v in by.items() if S[n][0] == c]; all_[f"{m} {c}"] = score(R); print(f"{m} {c[8:]}: {json.dumps(all_[f'{m} {c}'])}", flush=True)
        print(f"{m}: seconds {took}, sheets without an answer {none}", flush=True); all_[f"{m} rows"] = [[n, *v] for (n, _), v in by.items()]
    r2.put_json("state/check/answers.json", all_)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(__doc__) if len(sys.argv) < 2 else main(sys.argv[1:])
