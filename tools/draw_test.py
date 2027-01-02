"""Draws a few seconds of every kind of video from made-up footage and measures the result: nothing of anybody else's is used, nothing is sent and nothing is stored. Runs on GitHub (draw_test.yml), because this PC does not render (user, 2026-12-31).
   python tools/draw_test.py stream|warm|meme|wide|weekly|spoken|drama"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import cv2, numpy as np
import acts, caps, mixer, onscreen, series, signatures, vibe_matcher
from common import FLASH

SAID = "why would he do that in front of all these people right now when nobody asked him to say a single word".split()
def footage(name, seconds, talks):
    """A moving test picture with a tone, and the words that are "said" in its first nine seconds."""
    (ROOT / "temp").mkdir(exist_ok=True); (ROOT / "work").mkdir(exist_ok=True); f = ROOT / f"temp/{name}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=1920x1080:r=30:d={seconds},eq=brightness=-0.25", "-f", "lavfi", "-i", f"sine=f=220:d={seconds}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-metadata", "title=OLD TITLE", str(f)], check=True)
    W = [{"w": w, "s": round(.4 + i * .45, 2), "e": round(.75 + i * .45, 2), "p": .9} for i, w in enumerate(SAID)] if talks else []
    (ROOT / f"work/{name}.json").write_text(json.dumps({"language": "en", "duration": seconds, "heard": ["en", .95], "segments": [{"start": 0, "end": 9.8, "text": " ".join(SAID), "words": W}] if W else []}), encoding="utf-8"); return f

def frame(video, t):
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.4f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=360:640", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout; return np.frombuffer(b, np.uint8).reshape(640, 360, 3)

def last_pictures(video, length):
    """Every picture of the last half second, as they really lie in the file."""
    b = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{length - .5:.4f}", "-i", str(video), "-vf", "scale=360:640", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout; return np.frombuffer(b, np.uint8).reshape(-1, 640, 360, 3).astype(float)

def shares(pic, first, before):
    """How much of a picture is the opening one and how much the one before the bridge. Works before and after the colour look (measured 2026-12-31: the last picture has 0.72 to 0.94 of it with the bridge; without one the share does not rise)."""
    A = np.stack([first.ravel(), before.ravel(), np.ones(first.size)], 1).astype(float); a, b, _ = np.linalg.lstsq(A, pic.astype(float).ravel(), rcond=None)[0]; return float(a), float(b)

def main(kind):
    bad = []; name = f"draw_test_{kind}"; ending = kind == "ending"; kind = "drama" if ending else kind; out = ROOT / f"output/check/{name}.mp4"; plan = ROOT / f"plans/{name}.json"; plan.parent.mkdir(exist_ok=True)
    def ok(what, good, seen=""): print(("ok    " if good else "FAIL  ") + what + (f" ({seen})" if seen != "" else ""), flush=True); good or bad.append(what)
    base = {"channel": "channel_doomroast", "title": "why would he even try that", "credit": "draw test", "out": f"output/check/{name}.mp4"}; short = []; weekly = kind == "weekly"
    if weekly: kind = "wide"; out = ROOT / f"output/weekly/{name}.mp4"; base["out"] = f"output/weekly/{name}.mp4"      # the Saturday special: turned, full screen
    if kind == "wide":
        import landscape
        key, t = landscape.tune(pace="moment"); drop = t["drop_timestamp"]; C, a, d = landscape.story_cuts(ROOT / key, drop, drop + 5, landscape.PACE["moment"], landscape.DEED, landscape.PACE["moment"]); f = footage(name, 40, False)
        p = {**base, "style": landscape.STYLE, "channel": "channel_lumacue", "flash_first": True, "one_match": True, "beats": [a, d], "music": key, "cuts": [round(x, 3) for x in C], "drop": drop, "scene": "football", "bed": {"source": str(f), "hit": 12.0},
             "shots": [{"source": str(f), "t": i * 1.5, "hold": 1.4} for i in range(len(C) - 1)]}
    elif kind == "drama":
        f = footage(name, 60, False); at = lambda t: {"source": str(f), "t": float(t), "hold": 3.5}
        p = {**base, "style": "kdrama_velocity", "channel": "channel_lumacue", "world": "lumacue", "title": "He warned them twice already.", "vibe": "dark_high_tension", "moods": [], "music": "auto", "setup": [at(t) for t in (2, 7, 12, 17)], "shots": [at(t) for t in range(22, 58, 4)]}
        if ending: p.update(shots=[*p["shots"][:5], *({**at(t), "end": True} for t in range(42, 58, 3))], most=11, ends=6)
    else:
        f = footage(name, 16, kind != "meme"); flex = kind == "flex"; kind = "stream" if flex else kind; cut = {"source": str(f), "start": .2, "end": 14.0}
        p = {"stream": {**base, "preset": "streamer_hype", "style": "hype", "gate": "edges", "music": "auto", "story_arc_type": "chaos_fail", "hook_banner": "bro really thought nobody was recording", "climax_time": 10.0, "segments": [cut], "extras": {"zooms": [11.5], "mood": "comedic_pause", "duck": 20, "covered": {"top": False, "center": False, "bottom": False}},
                        "acts": {"fixed": True, "turn": 5.0, "cues": [{"t": .4, "text": "WALKS IN", "key": "WALKS", "color": "red"}, {"t": 2.8, "text": "NOBODY SAYS A WORD", "key": "NOBODY", "color": "yellow"}], "hot": [{"word": "nobody", "color": "red"}]}, "focal": [{"start": 10.6, "end": 12.4, "scale": 1.2, "x": .8, "y": .8, "cut": False}]},
             "warm": {**base, "style": "hype", "gate": "edges", "music": "auto", "story_arc_type": "emotional_celebration", "hook_banner": "his name was on the whole tower", "climax_time": 9.0, "segments": [{**cut, "end": 4.6}, {**cut, "start": 5.6, "transition": "cut", "linger": 0, "climax_time": 9.0, "punch": [9.0], "shake": [9.0]}], "extras": {"mood": "hard_drop", "duck": 14}},
             "meme": {**base, "style": "wasted_meme", "caption": "bro really thought nobody was watching", "music": "auto", "punch": 10.0, "source": str(f), "segments": [{"start": .2, "end": 14.0}], "extras": {"zooms": [10.2], "duck": 14, "covered": {"top": False, "center": False, "bottom": False}}},
             "spoken": {**base, "channel": "channel_nearr", "title": "he said it far too late", "scene": "romance", "spoken": True, "vibe": "heartbreak_emotional", "music": "auto", "climax_time": 10.0, "segments": [cut]}}[kind]; short = ["--seconds", "8"] if kind not in ("meme", "stream", "warm") else []      # a clip in three acts is drawn to its end
    if kind == "stream" and "flex" in name: p["story_arc_type"] = "epic_flex"
    plan.write_text(json.dumps(p), encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(plan), "--no-qa", *short], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace"); ok("it was drawn", not r.returncode and out.exists(), r.stderr.strip()[-700:] if r.returncode else "")
    if bad: return 1
    v = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height,avg_frame_rate:format=duration:format_tags", "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout); s = v["streams"][0]; tags = {k.lower(): x for k, x in v["format"].get("tags", {}).items()}
    ok("1440x2560 at 60 fps", (s["width"], s["height"], s["avg_frame_rate"]) == (1440, 2560, "60/1"), f"{s['width']}x{s['height']} {s['avg_frame_rate']}"); ok("our own title, not the old one", tags.get("title") and "OLD" not in tags["title"] and tags.get("artist", "").startswith("@")); ok("the footage is credited in the file", "draw test" in tags.get("comment", ""))
    q = json.loads((ROOT / f"work/{name}.qa.json").read_text(encoding="utf-8")); light = lambda t: float(frame(out, t)[260:380].mean()); length = float(v["format"]["duration"]); print(f"      {length:.2f} s")
    if kind not in ("wide", "stream"):                                       # the hook is there, in its place, and gone after four seconds (on a meme it stays)
        a, b = (.25, .33) if kind == "meme" else (.20, .33); white = lambda t: int((frame(out, t)[int(a * 640):int(b * 640), 36:324].min(2) > 238).sum()); u = next(u for u in q["ui"] if u["name"] in ("hook", "title", "header"))["box"]
        ok("the hook is there", white(2.0) > 400, white(2.0)); ok("the hook keeps the margins", u[0] >= .10 and u[2] <= .90 and u[1] >= .15 and u[3] <= .71, " ".join(f"{x:.2f}" for x in u))
        if kind == "meme": ok("the hook stays from the first picture to the last", all(white(t) > .9 * white(2.0) for t in (.02, 4.6, 8.0, length - .1)), " ".join(str(white(t)) for t in (.02, 2.0, 4.6, 8.0, length - .1)))      # user, 2027-01-01
        elif kind != "spoken": ok("the hook is gone", white(4.6) < .2 * white(2.0), white(4.6))
    if kind in ("wide", "drama"): tail = last_pictures(out, length); part = [shares(x, frame(out, 0), tail[-7]) for x in tail[-4:]]; ok("the end flows into the start", part[-1][0] > .6 and part[-1][1] < .35 and part[-1][0] - part[0][0] > .25 and part[1][0] < part[2][0] < part[3][0], "share of the opening picture in the last four: " + " ".join(f"{a:.2f}" for a, _ in part))
    if kind == "meme":                                                       # raw and simple (user, 2027-01-01)
        src = frame(f, 2.2); x = frame(out, 2.0); mid = x[int(.34 * 640):int(.65 * 640)].reshape(-1, 3).mean(0); raw = src.reshape(-1, 3).mean(0); ok("the colours are those of the source", np.abs(mid - raw).max() < 7, f"{np.round(mid)} {np.round(raw)}")
        ok("no flash, no song, no words", not q.get("flash") and not q.get("music") and not q.get("subtitles")); y = q["ui"][0]["box"][3]; ok("the line stands 40 px above the wide picture", abs(y - (656.5 - 40) / 1920) < .004, f"{y:.3f}"); ok("it starts with a capital", json.loads(plan.read_text(encoding="utf-8"))["caption"][0].islower() and onscreen.sentence("bro i saw it") == "Bro I saw it")
    if kind == "meme":                                                       # the slow push-in on the punchline (user, 2027-01-01): the upper edge of the wide picture stays, what is in it comes nearer
        a_, b_ = frame(out, 10.0), frame(out, 6.0); ok("the push-in stays inside the frame", a_[:210].max() < 30 or abs(int((a_[:215].max(2) > 60).sum()) - int((b_[:215].max(2) > 60).sum())) < 400)
    elif kind == "stream":                                                   # three acts (user, 2027-01-01)
        d = q.get("acts") or {}; ok("it has three acts", d.get("turn") and d.get("still") and len(d.get("cues", [])) == 2, str(d)); turn, still = d.get("turn") or 5, d.get("still") or length - 1.2
        ok("no flash of the climax and no line at the top", not q.get("flash") and not any(u["name"] in ("hook", "header") for u in q["ui"])); flexed = "flex" in name; ok("the last picture stands as long as it should", abs(length - still - acts.hold(p)) < .06, f"{length - still:.2f}")
        
        hit = (d.get("payoff") or [0])[0]; ok("the payoff has its build-up and a slow moment", hit > turn + 2.5 and any(abs(x - hit) < 1.5 and v == acts.SLOW for x, v in d.get("slow") or []), f"{d.get('payoff')} {d.get('slow')}")
        for what, t_ in (("turn", turn), ("payoff", hit)): L = [light(t_ + k / 60 - .004) for k in (-4, 1, 9)]; ok(f"a white flash of 0.08 s at the {what}", L[1] > L[0] + 50 and L[1] > L[2] + 40, " ".join(f"{i:.0f}" for i in L))
        v_ = mixer.read(out); low = lambda a, b: float(np.sqrt((cv2.blur(v_[int(a * 48000):int(b * 48000)].mean(1)[None], (400, 1)) ** 2).mean())); ok("a deep hit on the payoff", low(hit, hit + .3) > 1.5 * low(hit - .5, hit - .2), f"{low(hit - .5, hit - .2):.3f} {low(hit, hit + .3):.3f}")
        pale = lambda t: float(np.ptp(frame(out, t).astype(int), axis=2).mean()); ok("the closer look", len(q.get("focal") or []) == 1 and q["focal"][0][2] == 1.2, q.get("focal")); x_ = frame(out, sum(q["focal"][0][:2]) / 2 if q.get("focal") else 8); ok("no black edge in it", min(x_[:, 0].mean(), x_[:, -1].mean(), x_[0].mean(), x_[-1].mean()) > 8); ok("act 1 is paler", pale(turn - 1.2) < .93 * pale(turn + 1.2), f"{pale(turn - 1.2):.0f} {pale(turn + 1.2):.0f}")
        fine = lambda t: float(cv2.Laplacian(cv2.cvtColor(frame(out, t), cv2.COLOR_BGR2GRAY), cv2.CV_64F)[40:250].std()); ok("it stops in a blur and clears", fine(still + .15) < .6 * fine(still + .95), f"{fine(still + .15):.0f} {fine(still + .95):.0f}")
        mid = lambda t: int((frame(out, t)[270:345, 145:215].min(2) > 225).sum()); green = lambda t: int((lambda g: (g[..., 1] - g[..., [0, 2]].max(2) > 90).sum())(frame(out, t)[270:345, 40:320].astype(int))); ok("the green counter stands there and no skull" if flexed else "the skull stands there", green(still + 1.9) > 900 and mid(still + 1.9) < 500 if flexed else mid(still + .95) > 900, f"{mid(still + .95)} {green(still + .95)}")
        if (ROOT / "temp").is_dir(): cv2.imwrite(str(ROOT / f"output/check/{'flex' if flexed else 'stream'}_sheet.jpg"), cv2.hconcat([frame(out, t) for t in (1.3, 4.2, turn + .03, turn + 1.5, hit + .03, hit + .5, still + .1, still + .95)]))
    elif kind == "warm":                                                     # a warm story (tools/story_arc.py; user, 2027-01-01)
        ok("no acts, no flash, no skull", q.get("warm") is True and not q.get("acts") and not q.get("flash")); ok("two pieces with a hard cut, shown to the end", 12.3 < length < 13.95 and len(q.get("cuts") or []) == 1, f"{length:.2f} {q.get('cuts')}")
        L = [light(t) for t in np.arange(.5, length - .4, .5)]; ok("no flash anywhere", max(L) - min(L) < 60, f"{min(L):.0f} to {max(L):.0f}")
        t = vibe_matcher.songs().get(q.get("music")); ok("a soft song", t and vibe_matcher.fits(t, vibe_matcher.ALLOWED["stream_warm"]) > 0, q.get("music")); tail = last_pictures(out, length); part = [shares(x, frame(out, 0), tail[0])[0] for x in tail[-20:]]; ok("the end dissolves into the opening", part[-1] > .85 and part[-1] - part[0] > .4 and all(b > a - .06 for a, b in zip(part, part[1:])), " ".join(f"{a:.2f}" for a in part[::4])); ok("without white", float(tail[-3:].mean()) < float(tail[0].mean()) + 35)
        v_ = mixer.read(out); r_ = lambda a, b: float(np.sqrt((v_[int(a * 48000):int(b * 48000)] ** 2).mean())); ok("it goes out softly", r_(length - .12, length) < .5 * r_(length - 2, length - 1), f"{r_(length - .12, length):.3f} {r_(length - 2, length - 1):.3f}")
    elif kind in ("spoken", "drama"): ok("no flash before a drama", not q.get("flash")); kind == "drama" or ok("words may stand on it", q.get("spoken") is True)
    else:
        x = q.get("flash") or 0; ok("the payoff comes first", abs(x - FLASH) < .02, x); L = [light(x + k / 60 - .004) for k in (-3, 0, 1, 4)]; ok("two white frames", L[1] > L[0] + 40 and L[1] > L[2] > L[3], " ".join(f"{i:.0f}" for i in L))
        if kind == "wide":
            i = p["beats"][0] + p["beats"][1]; same = np.abs(frame(out, .3).astype(int) - frame(out, q["drop"] + .3)).mean(); other = np.abs(frame(out, .3).astype(int) - frame(out, x + .3)).mean(); ok("it is the picture of the drop", same < other, f"{same:.1f} against {other:.1f}"); ok("the drop moved with it", abs(q["drop"] - (p["drop"] - p["cuts"][0] + x)) < .02)
    if weekly: x = frame(out, 6.0); ok("full screen, nothing black", x[:60].mean() > 20 and x[-60:].mean() > 20 and not q.get("boxed"), f"{x[:60].mean():.0f} {x[-60:].mean():.0f}")
    elif kind in ("wide", "spoken", "drama"):                                # the whole wide picture on pure black (user, 2027-01-01)
        x = frame(out, 6.0); ok("pure black above and below the picture", x[:60].max() < 12 and x[-120:].max() < 12 and x[225:415].mean() > 20, f"{x[:60].max()} {x[-120:].max()}"); ok("its maker says so", q.get("boxed") is True)
    if kind in ("stream", "spoken"):
        T = [l for l in (ROOT / f"work/{name}.ass").read_text(encoding="utf-8-sig").splitlines() if l.startswith("Dialogue: 2") and ",caption," in l]; ok("words, one at a time", len(T) >= 4, len(T)); y = round(onscreen.places(p)["y"] * 1920); ok("in their place", T and all(f",{y})" in l for l in T), y)
        if kind == "spoken": ok("the title is gone before the first word", T and min(float(l.split(",")[1].split(":")[-1]) for l in T) >= onscreen.GONE - .01)
        else: C = [float(l.split(",")[1].split(":")[-1]) for l in T if ",C,caption" in l]; ok("the spoken words begin with act 2", C and min(C) >= turn - .06, min(C, default=""))
    if kind in ("stream", "warm"): u = next(u for u in q["ui"] if u["name"] == "watermark")["box"]; ok("the name stands at y 86%", abs((u[1] + u[3]) / 2 - .86) < .003, f"{(u[1] + u[3]) / 2:.3f}")
    if kind in ("stream", "warm", "meme"): ok("it belongs to a series", q.get("series") in [r["id"] for r in series.rows("channel_doomroast")], q.get("series"))
    ok("the locked signatures", not signatures.drift(), "; ".join(signatures.drift()))
    import qa_check; top = qa_check.loudness(out)[1]; ok("the true peak", top <= -1, f"{top:.1f} dBTP")
    ok("loudness", abs(mixer.lufs(mixer.read(out)) + 14) < 2.5, f"{mixer.lufs(mixer.read(out)):.1f} LUFS")
    print("ALL OK" if not bad else f"{len(bad)} faults"); return 1 if bad else 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if len(sys.argv) != 2 or sys.argv[1] not in ("stream", "flex", "warm", "meme", "wide", "weekly", "spoken", "drama", "ending"): sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
