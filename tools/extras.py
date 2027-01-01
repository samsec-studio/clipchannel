"""More from the one answer about a clip (user, 2027-01-01): what visual_director.judge asks while footage is chosen also brings five lines with marks, the places for a soft push-in, where faces are, and how the music should behave. No further question for any clip.
The words for the platforms, the second line, the translations and the line for the app come in the one answer of hook_lab.write about the finished clip.
Everything here is advice that is checked: times have to lie inside the clip, a missing or odd answer changes nothing. What the user locked stays: films and dramas have no push-in (1.02x at most), memes keep their own sound alone."""
import re
ZOOM, MOST_ZOOMS, APART = .08, 2, 2.5                                       # 1.00x to 1.08x, at most twice, seconds between two
BANDS = {"top": (.07, .17), "center": (.45, .55), "bottom": (.77, .87)}     # where our words could stand, in shares of the height
MOODS = ("raw_original_only", "comedic_pause", "tense_synth", "sad_piano", "hard_drop")
DUCK = (8, 24)                                                             # dB between the music alone and the music under speech

def question(account, memes=False):
    """(the text, its part of the example answer)"""
    import hook_lab
    hooks = "" if memes else ("hooks: five different lines for the first four seconds of this clip, one from each of these angles, in this order: " + "; ".join(f"{i}. {a}" for i, a in enumerate(hook_lab.SIDES.get(account, hook_lab.SIDES["channel_doomroast"]), 1)) + f". Each: {hook_lab.rule(account or 'channel_doomroast')}. No line gives the end away or claims what is not seen. stop: 1 to 10, how surely this line stops the thumb of a ruthless twenty-year-old within half a second; be honest, most lines are a 4 to 6; 0 for a line that is untrue or tells the end. ")
    return (hooks + "zooms: one or two times, copied from the frame labels, of the very punchline or the strongest feeling in a face, where a slow small push-in helps; none when nothing deserves it. "
        "covered: for three bands of the picture, each a tenth of its height, whether eyes or a face that matters, or writing that is already in the picture (not the yellow time labels), lie in the middle of that band in many of the frames: top (from 7 to 17 percent of the height, counted from above), center (45 to 55), bottom (77 to 87). "
        f"sound: mood, one of raw_original_only (its own sound says everything), comedic_pause (the music stops right before the punchline), tense_synth, sad_piano, hard_drop; duck_db, {DUCK[0]} to {DUCK[1]}: by how many dB the music goes down under speech (quiet or unclear voices need more). ",
        ("" if memes else '"hooks": [{"text": "", "stop": 0}], ') + '"zooms": ["00:00.0"], "covered": {"top": false, "center": false, "bottom": false}, "sound": {"mood": "", "duck_db": 12}')

def lines(got, known=()):
    """The good lines of the contest, strongest first."""
    import hook_lab
    out = {}
    for q in got.get("hooks") if isinstance(got.get("hooks"), list) else []:
        if not isinstance(q, dict) or "\n" in str(q.get("text")): continue
        t = hook_lab.good_line(q.get("text"))
        try: stop = float(q.get("stop"))
        except (TypeError, ValueError): continue
        if t and 1 <= stop <= 10 and t not in known: out[t] = max(stop, out.get(t, 0))
    return sorted(out, key=lambda t: -out[t])

def read(got, start, end):
    """The checked extras of one answer, {} when it has none. Times are seconds of the file."""
    import visual_director
    out = {}; L = lines(got)
    if len(L) >= 2: out.update(hook=L[0], runner_up=L[1])
    Z = []
    for z in got.get("zooms") if isinstance(got.get("zooms"), list) else []:
        t = visual_director.seconds(z)
        if t is not None and start + 1 <= t <= end - .5 and all(abs(t - q) >= APART for q in Z): Z.append(round(t, 2))
    if Z: out["zooms"] = sorted(Z[:MOST_ZOOMS])
    c = got.get("covered")
    if isinstance(c, dict) and all(isinstance(c.get(k), bool) for k in BANDS): out["covered"] = {k: c[k] for k in BANDS}
    s = got.get("sound") if isinstance(got.get("sound"), dict) else {}
    if s.get("mood") in MOODS: out["mood"] = s["mood"]
    try: out["duck"] = round(min(DUCK[1], max(DUCK[0], float(s.get("duck_db")))), 1)
    except (TypeError, ValueError): pass
    return out

def moved(extras, offset):
    """The same with its times on the clock of the stream."""
    return {**extras, **({"zooms": [round(t + offset, 2) for t in extras["zooms"]]} if extras.get("zooms") else {})}

def ducked(extras, music_db):
    """(under speech, alone) in dB: never louder under speech than the preset has it."""
    return (min(music_db[0], round(music_db[1] - extras["duck"], 1)), music_db[1]) if (extras or {}).get("duck") else tuple(music_db)

def faces(files):
    """Shares of the height at which eyes lie in the middle of the picture, for [(file, from, to, (x, y, w, h) of the picture in it)]: measured with the face finder that lies here (YuNet), nobody is recognized. [(y of the eyes, height of the face)] of twelve pictures; [] when none is seen."""
    import subprocess, cv2, numpy as np; from pathlib import Path
    model = Path(__file__).resolve().parent / "models/yunet.onnx"; out = []; n = max(2, 12 // max(1, len(files)))
    if not model.exists(): return out
    for f, a, b, (x, y, w, h) in files:
        tw, th = 480, max(2, int(480 * h / w / 2) * 2); raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(f), "-an", "-vf", f"crop={w}:{h}:{x}:{y},fps={n / max(.5, b - a):.4f},scale={tw}:{th}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
        det = cv2.FaceDetectorYN.create(str(model), "", (tw, th), .7)
        for im in np.frombuffer(raw[:len(raw) // (tw * th * 3) * tw * th * 3], np.uint8).reshape(-1, th, tw, 3)[:n]:
            _, F = det.detect(im)
            out.append([(float(q[1] + .4 * q[3]) / th, float(q[3]) / th) for q in (F if F is not None else []) if q[2] >= .09 * tw and .15 * tw < q[0] + q[2] / 2 < .85 * tw])
    return out

def over_face(seen, a, b):
    """Do words between these shares of the height lie over a face in a quarter of the pictures?"""
    return bool(seen) and sum(any(a < y + .45 * h and b > y - .4 * h for y, h in F) for F in seen) >= max(2, .25 * len(seen))
