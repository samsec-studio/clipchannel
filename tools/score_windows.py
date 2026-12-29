"""Ranks the best 3-minute parts of a long stream from text data only. Used by vod_miner.py.
Reads temp/vod.info.json, temp/transcript.json, and temp/com.info.json or temp/vod_audio.* when present."""
import json, re, subprocess
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent; TEMP = ROOT / "temp"
STEP, WIN, CHUNK = 15, 60, 180                      # 60 s windows every 15 s, reported as 3-minute parts
REACT = {"bro": .5, "what": .5, "nah": 1.5, "crazy": 1.2, "laugh": 1.5, "laughing": 1.5, "clutch": 1.5, "hell": 1, "wtf": 2, "yo": .6, "chat": .6, "stop": .8,
         "scared": 2, "scary": 1.5, "help": 1, "run": .8, "oh": .3, "god": .8, "ew": 1.5, "bruh": 1.5, "why": .5, "wait": .7, "insane": 1.3, "dead": 1, "funny": 2,
         "haha": 2, "damn": 1.2, "ronaldo": 1.2, "messi": 1, "siu": 2, "suey": 1.5, "sui": 1.5, "bark": 2, "barking": 2, "kiss": 1.5, "marry": 2, "girlfriend": 1.5, "ugly": 2}
PHRASES = {"no way": 2, "oh my god": 1.5, "what the": 1.5, "are you serious": 2, "let's go": 1, "shut up": 2, "get out": 1.5, "i'm dead": 2, "what is that": 2,
           "what is this": 1.5, "don't touch": 2, "i can't": .8, "how much": .4, "no no no": 2, "what did you say": 2, "you crazy": 2}
norm = lambda w: re.sub(r"[^a-z']", "", w.lower())

def parse_vtt(p):
    """YouTube repeats each line while it rolls; keep only the timed words. Returns the same shape as transcribe.py."""
    sec = lambda h: sum(float(x) * k for x, k in zip(h.split(":"), (3600, 60, 1)))
    segs = []
    for block in re.split(r"\n\s*\n", p.read_text(encoding="utf-8").replace("\r", "").replace("&nbsp;", " ").replace("\n \n", "\n\u00a0\n")):
        m = re.search(r"(\d+:\d+:[\d.]+) --> (\d+:\d+:[\d.]+)[^\n]*\n(.*)", block, re.S)
        if not m: continue
        a, b = sec(m[1]), sec(m[2])
        if b - a < .05: continue
        line = m[3].split("\n")[-1]                                       # the new line; earlier ones are repeats
        if not line.strip(" \u00a0"): continue
        turn = "&gt;&gt;" in line or ">>" in re.sub(r"<[^>]+>", "", line)
        line = line.replace("&gt;", "").replace("&lt;", "").replace("&amp;", "&").replace("&#39;", "'")
        parts = re.split(r"<(\d+:\d+:[\d.]+)>", line); t, ws = a, []
        for i in range(0, len(parts), 2):
            if i: t = sec(parts[i - 1])
            for w in re.sub(r"</?c[^>]*>|>>", "", parts[i]).split(): ws.append([w, t])
        if not ws: continue
        if len(parts) == 1 and segs and " ".join(x[0] for x in ws) == segs[-1]["text"]: continue
        out = [{"w": w, "s": round(t, 3), "e": round(min(b, ws[i + 1][1] if i + 1 < len(ws) and ws[i + 1][1] > t else t + .45), 3)} for i, (w, t) in enumerate(ws)]
        segs.append({"start": a, "end": b, "text": " ".join(x["w"] for x in out), "turn": turn, "words": out})
    return segs

def z(x):
    m = np.median(x); s = np.percentile(x, 84) - m; return np.clip((x - m) / (s if s > 1e-6 else x.std() + 1e-6), -1, 4)

def loudness(f, n):
    """Shouting level per step, read as a stream so 7 hours fits in memory."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], stdout=subprocess.PIPE); v = np.zeros(n)
    for i in range(n):
        b = p.stdout.read(8000 * STEP * 2)
        if len(b) < 16000: break
        x = np.frombuffer(b[:len(b) // 1600 * 1600], np.int16).reshape(-1, 800) / 32768; v[i] = np.percentile(20 * np.log10(np.sqrt((x ** 2).mean(1)) + 1e-5), 95)
    p.stdout.close(); p.terminate(); return v

def score(top=15, vid=None, theme=None):
    """vid: use temp/radar/<vid>.info.json and temp/captions/<vid>.json instead of the last mined stream. theme: a pattern; only parts that talk about it count."""
    info = json.loads((TEMP / (f"radar/{vid}.info.json" if vid else "vod.info.json")).read_text(encoding="utf-8")); segs = json.loads((TEMP / (f"captions/{vid}.json" if vid else "transcript.json")).read_text(encoding="utf-8"))["segments"]
    dur = float(info["duration"]); n = int(dur // STEP) + 1; k = WIN // STEP; react, words, turns, bleep, caps = (np.zeros(n) for _ in range(5)); hit = {}
    for s in segs:
        i = min(n - 1, int(s["start"] // STEP)); turns[i] += s.get("turn", False); low = " ".join(norm(w["w"]) for w in s["words"])
        for w in s["words"]:
            j = min(n - 1, int(w["s"] // STEP)); words[j] += 1; v = REACT.get(norm(w["w"]), 0); react[j] += v; bleep[j] += w["w"].count("__"); caps[j] += len(norm(w["w"])) > 2 and w["w"].isupper()   # YouTube writes shouting in capitals
            if v >= 1.2: hit.setdefault(j, []).append(norm(w["w"]))
        for q, v in PHRASES.items():
            c = low.count(q)
            if c: react[i] += v * c; hit.setdefault(i, []).append(q)
    roll = lambda x: np.convolve(x, np.ones(k), "full")[k - 1:k - 1 + n]                  # sum over the window that starts here
    sig = {"reactions": (roll(react), 1.0), "fast talk": (roll(words), .35), "back-and-forth": (roll(turns), .35), "bleeped words": (np.minimum(roll(bleep), 4), .6), "shouting": (np.minimum(roll(caps), 25), 1.4)}
    heat = info.get("heatmap") or []
    if heat:
        h = np.zeros(n)
        for x in heat: h[int(x["start_time"] // STEP):int(x["end_time"] // STEP) + 1] = x["value"]
        sig["most replayed"] = (roll(h), 2.0)
    if theme:
        th = np.zeros(n)
        for s in segs: th[min(n - 1, int(s["start"] // STEP))] += len(re.findall(theme, s["text"], re.I))
        sig["theme"] = (np.minimum(roll(th), 6), 2.0)
    com, marks = TEMP / ("none" if vid else "com.info.json"), []
    if com.exists():
        c = np.zeros(n)
        for x in json.loads(com.read_text(encoding="utf-8")).get("comments") or []:
            ts = re.findall(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\d:])", x.get("text") or "")
            for a, b, d in ts:
                t = int(a or 0) * 3600 + int(b) * 60 + int(d)
                if 0 < t < dur: c[int(t // STEP)] += (1 + np.log1p(x.get("like_count") or 0)) / len(ts) ** .5; marks.append(t)
        if marks: sig["viewer timestamps"] = (np.minimum(roll(c), 12), 1.5)
    snd = None if vid else next(iter(TEMP.glob("vod_audio.*")), None)
    if snd: sig["loud audio"] = (roll(loudness(snd, n)), 1.0)
    parts = {q: w * (np.clip(x / (np.percentile(x[x > 0], 90) + 1e-6), 0, 2.5) if q in ("viewer timestamps", "bleeped words", "shouting") and (x > 0).any() else z(x)) for q, (x, w) in sig.items()}
    total = sum(parts.values()); total[max(0, n - k):] -= 9; total[:2] -= 3; picks = []
    if theme: total[sig["theme"][0] < 2] -= 99
    for i in np.argsort(-total):
        if total[i] < -50: break
        if all(abs(i - j) * STEP >= CHUNK for j in picks): picks.append(int(i))
        if len(picks) >= top: break
    ch = info.get("chapters") or []; out = []
    for r, i in enumerate(picks, 1):
        a = max(0, i * STEP - (CHUNK - WIN) // 2); b = min(dur, a + CHUNK)
        out.append({"rank": r, "score": round(float(total[i]), 2), "start": a, "end": b, "hot": [i * STEP, i * STEP + WIN], "chapter": next((c["title"] for c in ch if c["start_time"] <= i * STEP < c["end_time"]), ""),
                    "why": {q: round(float(v[i]), 2) for q, v in sorted(parts.items(), key=lambda q: -q[1][i]) if v[i] > .3}, "reactions": sorted({w for j in range(i, i + k) for w in hit.get(j, [])}),
                    "viewer_marks": sorted({t for t in marks if a <= t <= b}),
                    "text": [f"[{s['start']:.1f}] {'>> ' if s.get('turn') else ''}{s['text']}" for s in segs if a <= s["start"] < b]})
    res = {"video": info.get("webpage_url"), "title": info.get("title"), "duration": dur, "signals": list(sig), "candidates": out}
    (TEMP / (f"radar/{vid}.candidates.json" if vid else "candidates.json")).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8"); return res
