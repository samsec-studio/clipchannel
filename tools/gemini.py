"""Google's free models on ONE key (user, 2027-01-01): each model has its own free limit, so a question goes to the first model of MODELS that is not resting.
"Too many requests" rests a model for 60 seconds, a used-up day rests it for the whole run, a busy server for 30 seconds; the question goes on to the next model at once. When all of them rest, it waits for the first one that is back.
One key only. Keys of other people or other accounts in turns would be a way round Google's limits, which its terms forbid ("will not attempt to circumvent"): not built and must not be.
Every answer carries "_by", the model that gave it: the models are not equally strict (tools/golden.py: calibration)."""
import atexit, base64, http.client, json, os, re, threading, time, urllib.error, urllib.request
MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-4-helium", "gemma-4-26b-a4b-it")
REST, BUSY, PATIENCE = 60, 30, 200                                          # seconds; PATIENCE: how long one question may wait for a model
PACE = {"gemma-4-26b-a4b-it": 2.5}; STEADY = 4.5                             # seconds between two questions to the same model (user, 2027-01-01), so that the limits for a minute are never reached
SLOW = 150                                                                 # seconds Gemma may take for an answer
NEXT = {}                                                                  # model -> when its next question may go out
AWAY, LOCK, USED, LIMITS = {}, threading.Lock(), {}, set()                                 # model -> when it may be asked again; answers of each model in this run
NEVER = float("inf")
SCREENER = "gemma-4-26b-a4b-it"                                            # looks over the sheets of raw packs (auto_director.screen), so that the light models keep their day for edit lists and lines (user, 2027-01-01)
class Refused(OSError): "The key itself is not accepted."

def call(key, model, prompt, image=None, timeout=45, mime="image/jpeg", fps=None):
    """mime, fps: a video instead of a picture, and how many of its pictures a second are looked at."""
    parts = [{"text": prompt}] + ([] if image is None else [{"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}, **({"video_metadata": {"fps": fps}} if fps else {})}])
    gemma = model.startswith("gemma")      # without long thinking a full sheet takes it 30 to 40 s; with it, it never answered in time (measured 2027-01-01)
    body = {"contents": [{"parts": parts}], "generationConfig": {"thinkingConfig": {"thinkingLevel": "minimal"}} if gemma else {"responseMimeType": "application/json"}}
    return post(key, model, body, max(timeout, SLOW) if gemma else timeout)

def post(key, model, body, timeout):
    q = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", json.dumps(body).encode(), {"x-goog-api-key": key, "Content-Type": "application/json", "User-Agent": "clip-engine/1.0"})
    with urllib.request.urlopen(q, timeout=timeout) as r: d = json.loads(r.read())
    return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"] if not p.get("thought"))

def read(text):
    """The JSON object in an answer. ValueError without one."""
    a, b = text.find("{"), text.rfind("}"); got = json.loads(text[a:b + 1]) if 0 <= a < b else None
    if not isinstance(got, dict): raise ValueError("no answer in JSON")
    return got

def pause(code, text):
    """How long a model rests after a refusal. A used-up day names a limit "PerDay" and no other one."""
    if code == 429: L = re.findall(r'"quotaId":\s*"([^"]+)"', text); return NEVER if "limit: 0" in text or L and all("PerDay" in q for q in L) else REST
    return NEVER if code in (400, 404) else BUSY

def ask(key, prompt, image=None, models=None, now=time.time, sleep=time.sleep, patience=None, **film):
    """A dict, or None when no model answers in time. Refused when the key is not accepted."""
    models = models or (MODELS if image is None else tuple(m for m in MODELS if m != SCREENER))      # Gemma judges no picture unless it is asked by name: how strict it is there was never measured
    return turns(lambda m: read(call(key, m, prompt, image, **({"timeout": 150, **film} if film else {}))), models, now, sleep, PATIENCE if patience is None else patience)

def turns(run, models, now, sleep, patience):
    """run(model) with the first model that is not resting; waits for one when all of them rest."""
    end = now() + patience
    while True:
        for m in models:
            with LOCK: free = AWAY.get(m, 0) <= now()
            if not free: continue
            with LOCK: at = max(now(), NEXT.get(m, 0)); NEXT[m] = at + PACE.get(m, STEADY)
            if at > now(): sleep(at - now())
            try: got = run(m)
            except urllib.error.HTTPError as x:
                try: text = x.read(20000).decode("utf-8", "replace")
                except (OSError, http.client.HTTPException): text = ""     # the refusal itself got lost on the way
                if x.code in (401, 403) or "API_KEY_INVALID" in text or "API key not valid" in text: raise Refused(f"HTTP {x.code}") from None
                with LOCK: AWAY[m] = now() + pause(x.code, text); LIMITS.update((m, q) for q in re.findall(r'"quotaId":\s*"([^"]+)"', text))
                continue
            except (OSError, http.client.HTTPException):
                with LOCK: AWAY[m] = now() + BUSY
                continue
            except (ValueError, KeyError, IndexError, TypeError): continue      # a useless answer: the next model
            with LOCK: USED[m] = USED.get(m, 0) + 1
            return {**got, "_by": m}
        back = min((AWAY.get(m, 0) for m in models), default=NEVER); wait = max(1.0, back - now())
        if now() + wait > end: return None
        sleep(wait)

def shape(x):
    """The schema of an example answer: true is a yes or no, 0 a number, "" a text, [x] a list, {} a group."""
    if isinstance(x, bool): return {"type": "BOOLEAN"}
    if isinstance(x, (int, float)): return {"type": "NUMBER"}
    if isinstance(x, list): return {"type": "ARRAY", "items": shape(x[0]) if x else {"type": "STRING"}}
    if isinstance(x, dict): return {"type": "OBJECT", "properties": {k: shape(v) for k, v in x.items()}, "required": list(x), "propertyOrdering": list(x)}
    return {"type": "STRING"}

def titled(picture, n):
    """A clip's picture with CLIP n in large letters above it, 960 wide."""
    import cv2, numpy as np
    x = cv2.imdecode(np.frombuffer(picture, np.uint8), cv2.IMREAD_COLOR); x = cv2.resize(x, (960, round(x.shape[0] * 960 / x.shape[1])), interpolation=cv2.INTER_AREA); bar = np.zeros((60, 960, 3), np.uint8); cv2.putText(bar, f"CLIP {n}", (380, 46), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 0), 4, cv2.LINE_AA)
    return cv2.imencode(".jpg", np.vstack([bar, x]), [cv2.IMWRITE_JPEG_QUALITY, 86])[1].tobytes()

def many(key, head, clips, example, models, now=time.time, sleep=time.sleep):
    """One request about several clips (tools/together.py): [an answer or None for each]. clips: [(its own words, its picture as JPEG)]. example: the answer wanted for one clip, as JSON text. The answer is bound to a schema: what is seen comes first, the marks last, so that each mark follows from its own picture."""
    n = len(clips); one = json.loads(example); order = ["what", *(k for k in one if k not in ("what", "niche_score", "visual_score")), *(k for k in ("niche_score", "visual_score") if k in one)]; item = shape({"clip": 0, **{k: one.get(k, "") for k in order}})
    parts = [{"text": f"There are {n} clips, each with its own picture and its own words; the picture of clip 1 carries the title CLIP 1, and so on. Judge every clip alone by the question below, as if it were the only one; never compare clips and never carry anything from one to another. First write in what, in one sentence, what the picture of that very clip shows, then its marks.\nThe question for each clip:\n{head}"}]
    for i, (own, picture) in enumerate(clips, 1): parts += [{"text": f"\nCLIP {i}. {own}\nPicture of clip {i}:"}, {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(titled(picture, i)).decode()}}]
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "responseSchema": {"type": "ARRAY", "items": item, "minItems": n, "maxItems": n}}}
    def run(m):
        got = json.loads(post(key, m, body, 150)); by = {}
        for q in got if isinstance(got, list) else []:
            i = q.get("clip") if isinstance(q, dict) else None
            if isinstance(i, (int, float)) and i == int(i) and 1 <= i <= n: by[int(i)] = None if int(i) in by else q      # a number given twice belongs to nobody
        if not any(by.values()): raise ValueError("no clip was answered")
        return {"clips": [by.get(i) for i in range(1, n + 1)]}
    got = turns(run, models, now, sleep, 75)
    return [q and {**q, "_by": got["_by"]} for q in got["clips"]] if got else None

def told(): return ", ".join(f"{n} {m}" for m, n in USED.items()) + "".join(f"; {m} reached {q}" for m, q in sorted(LIMITS))
if os.environ.get("GITHUB_ACTIONS"): atexit.register(lambda: (USED or LIMITS) and print("free AI answers: " + told(), flush=True))      # numbers only: how far the free day reaches
