"""Several clips in one question to Google's free model (user, 2027-01-01: one request for up to eight clips saves seven). How it works: first() runs every job up to the moment at which visual_director.judge would ask about its clip and stops it there,
puts the waiting clips of the same kind into one request, and the caller runs each job again, which now finds its answer. What such a job asked before that moment (marks, logos) is remembered too, so nothing is asked twice.
A clip without an answer of its own, a model that rests, no key: the question is asked for that clip alone, as always. So a batch can only save requests, never change what is checked.
SIZE and MODELS were measured on 2027-01-01 with eight clips, three of them wrong for the account, in two orders: gemini-3.1-flash-lite kept them apart, eight at a time. gemini-3.5-flash-lite mixed them up (a mixed edit got 91), so it is asked about one clip at a time."""
import collections, hashlib, os
SIZE, MODELS = 8, ("gemini-3.1-flash-lite",)
HOLD, READY, SAVED, KEPT = None, {}, {}, []                                 # the clips that wait (None: nobody collects), their answers, other answers from the first pass
class Later(BaseException): "This clip waits for the others of its batch."

def able():
    import auto_director as brain
    return bool(brain.setting("GEMINI_API_KEY")) and "GEMINI" not in brain.DOWN and not brain.setting("GEMINI_MODEL") and brain.setting("TOGETHER").lower() != "off"

def answer(key, head, own, example, picture):
    """The answer that waits for this clip, or None when it has to be asked alone. While clips are collected: the clip is noted and its job stops."""
    if key in READY: return READY.pop(key)
    if HOLD is not None: HOLD.append((key, head, own, example, picture)); raise Later
    return None

def memo(prompt, image, ask):
    """Other questions of a collected job: asked once, the second run gets the same answer."""
    if HOLD is None and not SAVED: return ask()
    k = hashlib.sha256(prompt.encode() + b"\0" + (image if isinstance(image, bytes) else b"")).digest()
    if HOLD is None: L = SAVED.get(k); return L.pop(0) if L else ask()
    got = ask(); SAVED.setdefault(k, []).append(got); return got

def first(jobs):
    """[("done", value), ("failed", what was raised) or None (waits: run it again)] for a list of jobs without arguments."""
    global HOLD
    SAVED.clear(); READY.clear()
    if len(jobs) < 2 or not able(): return [None] * len(jobs)
    out = []; HOLD = []
    try:
        for job in jobs:
            try: out.append(("done", job()))
            except Later: out.append(None)
            except (Exception, SystemExit) as x: out.append(("failed", x))
        wait = HOLD
    finally: HOLD = None
    import auto_director as brain, gemini
    G = collections.defaultdict(list)
    for q in wait: G[q[1], q[3]].append(q)
    for (head, example), L in G.items():
        for i in range(0, len(L), SIZE):
            part = L[i:i + SIZE]
            if len(part) < 2: continue
            try: got = gemini.many(brain.setting("GEMINI_API_KEY"), head, [(q[2], q[4]) for q in part], example, MODELS)
            except OSError: got = None
            good = {q[0]: g for q, g in zip(part, got or []) if g}; READY.update(good); print(f"asked about {len(part)} clips at once: {len(good)} answers", flush=True)
    return out

def value(r, job):
    """What a job gives: from the first pass, or by running it again now that its answer is there."""
    if r is None: return job()
    if r[0] == "failed": raise r[1]
    return r[1]
