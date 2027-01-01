"""Google's free models on ONE key (user, 2027-01-01): each model has its own free limit, so a question goes to the first model of MODELS that is not resting.
"Too many requests" rests a model for 60 seconds, a used-up day rests it for the whole run, a busy server for 30 seconds; the question goes on to the next model at once. When all of them rest, it waits for the first one that is back.
One key only. Keys of other people or other accounts in turns would be a way round Google's limits, which its terms forbid ("will not attempt to circumvent"): not built and must not be.
Every answer carries "_by", the model that gave it: the models are not equally strict (tools/golden.py: calibration)."""
import atexit, base64, http.client, json, os, re, threading, time, urllib.error, urllib.request
MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-3.5-flash", "gemini-3.6-flash", "gemini-4-helium", "gemma-4-26b-a4b-it")
REST, BUSY, PATIENCE = 60, 30, 200                                          # seconds; PATIENCE: how long one question may wait for a model
AWAY, LOCK, USED, LIMITS = {}, threading.Lock(), {}, set()                                 # model -> when it may be asked again; answers of each model in this run
NEVER = float("inf")
class Refused(OSError): "The key itself is not accepted."

def call(key, model, prompt, image=None, timeout=45, mime="image/jpeg", fps=None):
    """mime, fps: a video instead of a picture, and how many of its pictures a second are looked at."""
    parts = [{"text": prompt}] + ([] if image is None else [{"inline_data": {"mime_type": mime, "data": base64.b64encode(image).decode()}, **({"video_metadata": {"fps": fps}} if fps else {})}])
    body = {"contents": [{"parts": parts}], **({} if model.startswith("gemma") else {"generationConfig": {"responseMimeType": "application/json"}})}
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

def ask(key, prompt, image=None, models=None, now=time.time, sleep=time.sleep, **film):
    """A dict, or None when no model answers in time. Refused when the key is not accepted."""
    end, models = now() + PATIENCE, models or MODELS
    while True:
        for m in models:
            with LOCK: free = AWAY.get(m, 0) <= now()
            if not free: continue
            try: got = read(call(key, m, prompt, image, **({"timeout": 150, **film} if film else {})))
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

def told(): return ", ".join(f"{n} {m}" for m, n in USED.items()) + "".join(f"; {m} reached {q}" for m, q in sorted(LIMITS))
if os.environ.get("GITHUB_ACTIONS"): atexit.register(lambda: (USED or LIMITS) and print("free AI answers: " + told(), flush=True))      # numbers only: how far the free day reaches
