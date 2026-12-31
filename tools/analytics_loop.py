"""Every morning: how did the posted videos do, and what follows from it (user, 2026-12-31).
   python tools/analytics_loop.py              reads the numbers, moves the weights, orders clones, sends the digest
   python tools/analytics_loop.py --dry-run    the same, but nothing is saved or sent
   python tools/analytics_loop.py --dashboard  only the numbers of the Telegram Mini App (tools/dashboard.py); the first way writes them too
What was posted is written down in the private vault: posted/<account>/<clip>.json by the Instagram Worker, published/youtube/<account>/<video>.json by youtube_scheduler.upload, each with what the clip was made of ("features").
Each video is looked at 24, 48 and 72 hours after it went up, and compared only with this account's other videos on the same platform at the same age (state/performance.json in the vault).
Winner: in the top quarter of 7 days, or watched for 80% and more, or shared by 2% and more of the people it reached. Its source, song, look and kind of line gain weight, three clone slots open, and it becomes an example in config/golden_examples.json.
Flop: under 35% of the middle after 48 hours. Its line, song or source loses weight, but only the ones that did badly over at least three videos. Every video counts once in each direction. The numbers of the rules: config/performance_weights.json.
Posting hours (user, 2026-12-31): views per hour after 1 hour and after 24 hours, for each hour of the day and account ("hours" in config/performance_weights.json). From 14 posts with numbers on, state/slot_plan.json tells the Worker which slots are the strongest.
After the numbers: one bio comment under each video that passed 10,000 views (tools/engagement_bot.py); --dashboard does that too, every few hours.
Weights and clones only change what is tried first. They pass no gate, change no look and post nothing.
YouTube's watch time needs a login with the permission yt-analytics.readonly, Instagram's numbers need instagram_manage_insights; without them the views alone decide. The log is public and holds numbers only."""
import argparse, json, os, re, statistics, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, notify, r2, weights, youtube_scheduler as yts
MEMORY, GOLDEN = "state/performance.json", ROOT / "config/golden_examples.json"
MARKS, LATE, KEEP = (24, 48, 72), 168, 60                                   # hours after posting; until when a missing watch time is asked for again; days in the memory
METRICS = "views,reach,likes,shares,saved,ig_reels_avg_watch_time"          # "plays" is gone from Meta's API: it is "views" now
REPORT = "https://youtubeanalytics.googleapis.com/v2/reports"
CI = bool(os.environ.get("GITHUB_ACTIONS")); SHORT = {f"channel_{c}": c for c in ("doomroast", "lumacue", "nearr")}

def when(t): return datetime.fromisoformat(str(t).replace("Z", "+00:00"))
def age(p, now): return (now - when(p["posted"])).total_seconds() / 3600

# ---------------------------------------------------------------- the numbers
def collect(memory, now):
    """Adds what was posted since the last look."""
    for lane, prefix in (("instagram", "posted/"), ("youtube", "published/youtube/"), ("tiktok", "published/tiktok/")):
        for key, _, _ in r2.listing(prefix):
            channel, name = key.split("/")[-2], f"{lane}:{Path(key).stem}"
            if name in memory or channel not in SHORT: continue
            r = r2.get_json(key)
            try: old = not r or when(r["posted"]) < now - timedelta(days=KEEP)
            except (KeyError, ValueError): old = True
            if not old: memory[name] = {"lane": lane, "channel": channel, "id": str(r[{"instagram": "media", "tiktok": "post"}.get(lane, "id")]), "posted": r["posted"], "features": r.get("features") or {}, "snaps": {}, **({"launch": r["launch"]} if r.get("launch") else {}), **({"slot": r["slot"]} if re.fullmatch(r"\d\d:\d\d", str(r.get("slot"))) else {})}
    for name in [n for n, p in memory.items() if when(p["posted"]) < now - timedelta(days=KEEP)]: del memory[name]

def due(p, now):
    """The look that is due: 24, 48 or 72 hours, or None."""
    mark = max((m for m in MARKS if age(p, now) >= m), default=None)
    if not mark or age(p, now) > LATE + 72: return None
    snap = p["snaps"].get(str(mark)); return mark if not snap or mark == 72 and "retention" not in snap and age(p, now) < LATE else None

def instagram(posts):
    """{id: numbers}, and why some have none."""
    out, why = {}, set(); accounts = insta.accounts()
    for p in posts:
        login = accounts.get(p["channel"])
        if not login: why.add("no Instagram login"); continue
        try: L = insta.graph(f"{p['id']}/insights?metric={METRICS}", login["token"]).get("data", [])
        except RuntimeError: why.add("Instagram gave no numbers (is instagram_manage_insights allowed?)"); continue      # or the Reel was removed
        q = {x["name"]: v for x in L if isinstance(v := (x.get("values") or [{}])[0].get("value", (x.get("total_value") or {}).get("value")), (int, float))}
        if "views" not in q: continue
        n = {k: q[k] for k in ("views", "reach", "likes", "shares", "saved") if k in q}; seconds, length = (q.get("ig_reels_avg_watch_time") or 0) / 1000, p["features"].get("length")
        if seconds: n["seconds"] = round(seconds, 1)
        if seconds and length: n["retention"] = round(100 * seconds / length, 1)
        out[p["id"]] = n
    return out, why

def login(channel):
    own = ROOT / f"credentials/token_{SHORT[channel]}.json"; return own if own.exists() else yts.TOKEN if channel == "channel_nearr" and yts.TOKEN.exists() else None

def youtube(posts):
    out, why = {}, set(); before = yts.TOKEN
    for channel in {p["channel"] for p in posts}:
        file = login(channel); ids = [p["id"] for p in posts if p["channel"] == channel]
        if not file: why.add("no YouTube login"); continue
        yts.TOKEN = file
        try:
            head = yts.auth()
            for i in range(0, len(ids), 50):
                for v in yts.call(f"{yts.API}/youtube/v3/videos?part=statistics&id={','.join(ids[i:i + 50])}", None, head)[2].get("items", []):
                    s = v.get("statistics", {}); out[v["id"]] = {k: int(s[a]) for k, a in (("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount")) if str(s.get(a, "")).isdigit()}
            start = min(p["posted"] for p in posts if p["channel"] == channel)[:10]
            try:
                rows = yts.call(f"{REPORT}?ids=channel==MINE&startDate={start}&endDate={datetime.now(timezone.utc):%Y-%m-%d}&metrics=views,averageViewDuration,averageViewPercentage,shares&dimensions=video&filters=video=={','.join(ids[:200])}", None, head)[2].get("rows") or []
                for vid, _, seconds, percent, shares in rows:
                    if vid in out: out[vid].update(seconds=round(float(seconds), 1), retention=round(float(percent), 1), shares=int(shares))
            except (RuntimeError, ValueError): why.add("no watch time from YouTube (the login needs yt-analytics.readonly)")
        except RuntimeError: why.add("YouTube gave no numbers")
        finally: yts.TOKEN = before
    return {k: v for k, v in out.items() if "views" in v}, why

def tiktok(posts):
    """Zernio's numbers. Its readings with their times ("samples") give the views after the first hour too."""
    import tiktok_publisher as tik
    out, why = {}, set()
    for channel in {p["channel"] for p in posts}:
        own = tik.login(channel); L = [p for p in posts if p["channel"] == channel]
        if not own: why.add("no Zernio login"); continue
        for i in range(0, len(L), 10):                                     # samples: at most ten posts in one question
            part_ = {p["id"]: p for p in L[i:i + 10]}
            try: rows = tik.zernio(f"metrics/posts?postId={','.join(part_)}&include=samples", own[0]).get("data") or []
            except tik.ZernioError: why.add("Zernio gave no numbers"); continue
            for q in rows:
                p, m = part_.get(str(q.get("postId"))), q.get("metrics") or {}
                if not p or not isinstance(m.get("views"), (int, float)): continue
                out[p["id"]] = {a: int(m[b]) for a, b in (("views", "views"), ("likes", "likes"), ("shares", "shares"), ("saved", "saves"), ("reach", "reach")) if isinstance(m.get(b), (int, float))}
                early = [(60 * (when(s["syncedAt"]) - when(p["posted"])).total_seconds() / 3600, s["views"]) for s in q.get("samples") or [] if s.get("syncedAt") and isinstance(s.get("views"), (int, float))]; early = [s for s in early if 40 <= s[0] <= 180]
                if early and not p.get("hour1"): t, v = min(early, key=lambda s: abs(s[0] - 60)); p["hour1"] = {"views": int(v), "minutes": round(t)}
    return out, why

def first_hour(memory):
    """The views after an hour that the Worker noted for Instagram and YouTube."""
    for lane in ("instagram", "youtube"):
        for channel in SHORT:
            P = [p for p in memory.values() if p["lane"] == lane and p["channel"] == channel and not p.get("hour1")]; seen = r2.get_json(f"state/hour1_{lane}_{channel}.json") or {} if P else {}
            for p in P:
                if p["id"] in seen: p["hour1"] = {k: seen[p["id"]][k] for k in ("views", "minutes")}

def measure(memory, now):
    why, n = set(), 0
    for lane, ask in (("instagram", instagram), ("youtube", youtube), ("tiktok", tiktok)):
        P = [p for p in memory.values() if p["lane"] == lane and due(p, now)]
        got, w = ask(P) if P else ({}, set()); why |= w
        for p in P:
            if p["id"] not in got: continue
            old = p["snaps"].get(str(due(p, now)))
            if old: old.update({k: got[p["id"]][k] for k in ("seconds", "retention", "shares") if k in got[p["id"]]})      # the watch time came later: the views stay the ones of that age
            else: p["snaps"][str(due(p, now))] = {**got[p["id"]], "age": round(age(p, now))}; n += 1
    return n, why

# ---------------------------------------------------------------- the strongest hours
def hour_of(p):
    """The hour in West Africa Time in which a video was planned to go out. The slot counts, because the Worker needs a few minutes."""
    return int(p["slot"][:2]) if p.get("slot") else (when(p["posted"]) + timedelta(hours=1)).hour

def launch_of(p):
    """The hour of the slot in which the clip started on TikTok: Instagram and YouTube follow two and four hours later, so this is what the Worker can choose."""
    return int(p["launch"][:2]) if p.get("launch") else hour_of(p)

def hours(memory, R):
    """{channel: {"posts", "ready", "order", "by_hour"}}. A video is compared only with the middle of its own account and platform; a single big hit counts five times the middle at most, and an hour with few videos stays close to 1."""
    import tomllib
    H = R.get("hours") or {}; slots = [s.strip() for s in tomllib.loads((ROOT / "cloudflare/drip-publisher/wrangler.toml").read_text(encoding="utf-8"))["vars"]["SLOTS"].split(",")]; out = {}
    day = lambda p: p["snaps"]["24"]["views"] / max(1, p["snaps"]["24"]["age"]); early = lambda p: p["hour1"]["views"] / max(1, p["hour1"]["minutes"]) * 60 if p.get("hour1") else None
    middle = lambda L: round(statistics.median(L), 2) if L else None
    for channel in SHORT:
        P = [p for p in memory.values() if p["channel"] == channel and "24" in p["snaps"]]; T = {}
        if not P: continue
        base = {(lane, k): statistics.median(L) for lane in {p["lane"] for p in P} for k, f in (("day", day), ("early", early)) if (L := [x for p in P if p["lane"] == lane and (x := f(p)) is not None])}
        def score(p):
            part = lambda k, f: None if f(p) is None or not base.get((p["lane"], k)) else min(H.get("most", 5), f(p) / base[p["lane"], k]); a, b = part("day", day), part("early", early); w = H.get("first_hour", .3)
            return 1.0 if a is None and b is None else a if b is None else b if a is None else (1 - w) * a + w * b
        for p in P: T.setdefault(hour_of(p), []).append(p)
        G = {}
        for p in P: G.setdefault(launch_of(p), []).append(p)
        value = {h: round((sum(map(score, L)) + 2) / (len(L) + 2), 2) for h, L in T.items()}; start = {h: (sum(map(score, L)) + 2) / (len(L) + 2) for h, L in G.items()}; ready = len(P) >= H.get("least_posts", 14)
        out[channel] = {"posts": len(P), "ready": ready, "order": sorted(slots, key=lambda s: (-start.get(int(s[:2]), 1.0), slots.index(s))) if ready else [],
                        "by_hour": [{"wat": f"{h:02d}:00", "utc": f"{(h - 1) % 24:02d}:00", "posts": len(L), "per_hour_1h": middle([x for p in L if (x := early(p)) is not None]), "per_hour_24h": middle([day(p) for p in L]), "score": value[h]} for h, L in sorted(T.items())]}
    return out

# ---------------------------------------------------------------- winners and flops
def peers(p, mark, memory, days):
    """The views of the account's videos on the same platform at the same age, a week round this one."""
    return [q["snaps"][mark]["views"] for q in memory.values() if q["channel"] == p["channel"] and q["lane"] == p["lane"] and mark in q["snaps"] and abs((when(q["posted"]) - when(p["posted"])).total_seconds()) <= days * 86400]

def won(p, memory, R):
    """Why a video is a winner, or ""."""
    W = R["winner"]
    for mark, s in p["snaps"].items():
        V = peers(p, mark, memory, R["days"])
        if len(V) >= R["least_posts"] and s["views"] > statistics.median(V) and s["views"] >= sorted(V, reverse=True)[max(1, round(len(V) * W["top"])) - 1]: return "views"
        if s["views"] >= W["least_views"] and s.get("retention", 0) >= W["retention"]: return "watch time"
        if p["lane"] == "instagram" and s.get("reach", 0) >= W["least_views"] and s.get("shares", 0) / s["reach"] >= W["share_rate"]: return "shares"
    return ""

def part(p, memory, R):
    """Its views as a part of the middle, at its oldest look from 48 hours on, or None while there is too little to compare with."""
    M = [m for m in p["snaps"] if int(m) >= R["loser"]["after_hours"]]
    if not M: return None
    V = peers(p, max(M, key=int), memory, R["days"]); return p["snaps"][max(M, key=int)]["views"] / max(1, statistics.median(V)) if len(V) >= R["least_posts"] else None

def judge(memory, d):
    """Moves the weights in d. Returns (winners, flops): the videos of this run."""
    R = d["rules"]; W, L = R["winner"], R["loser"]; good, bad = [], []
    def move(p, what, by):
        name = str(p["features"].get(what) or "").strip()
        if not name: return False
        T = d["channels"].setdefault(p["channel"], {}).setdefault(what, {}); name = next((k for k in T if weights.flat(k) == weights.flat(name)), name)
        T[name] = round(min(W["most"], max(L["floor"], T.get(name, 1.0) + by)), 2); return True
    for p in memory.values():
        if not p.get("won") and (why := won(p, memory, R)):
            p["won"] = why; good.append(p)
            for what in weights.FIELDS: move(p, what, W["add"])
    for p in memory.values():
        if p.get("won") or p.get("lost") or (x := part(p, memory, R)) is None or x >= L["under"]: continue
        p["lost"] = []; bad.append(p)
        for what in L["what"]:
            mine = weights.flat(p["features"].get(what)); same = [y for q in memory.values() if mine and q["channel"] == p["channel"] and weights.flat(q["features"].get(what)) == mine and (y := part(q, memory, R)) is not None]
            if len(same) >= L["samples"] and statistics.median(same) < 1 and move(p, what, -L["take"]): p["lost"].append(what)      # a song that does well elsewhere is not to blame for one flop
        p["lost"] = p["lost"] or ["nothing yet"]
    return good, bad

def clone(good, L, R):
    """The list of clone slots with those of the new winners. One recipe has one slot."""
    now = time.time(); C = R["clones"]; recipe = lambda s: tuple(weights.flat(s.get(k)) for k in ("channel", "source_channel", "audio_track", "preset"))
    for p in good:
        f = p["features"]
        if not all(f.get(k) for k in ("source_channel", "audio_track", "preset")): continue
        s = {"id": f"{p['lane']}:{p['id']}", "channel": p["channel"], **{k: f.get(k) or "" for k in (*weights.FIELDS, "search_query", "hook")}, "left": C["each"], "tries": 0, "at": now}
        L = [q for q in L if recipe(q) != recipe(s)] + [s]
    L = [s for s in L if s["left"] > 0 and s["tries"] < 9 and s["at"] > now - C["days"] * 86400]; out = []
    for s in sorted(L, key=lambda s: -s["at"]):                             # the newest winners keep their slots, at most six videos for an account
        room = C["open"] - sum(q["left"] for q in out if q["channel"] == s["channel"])
        if room > 0: out.append({**s, "left": min(s["left"], room)})
    return out

def teach(good, book):
    """Winners as examples for the vision model, the newest five of each kind."""
    book = {**book, "winners": list(book.get("winners", []))}
    for p in good:
        f = p["features"]
        if not f.get("benchmark"): continue
        book["winners"] = [w for w in book.get("winners", []) if (w["benchmark"], w.get("hook")) != (f["benchmark"], f.get("hook"))] + [{"benchmark": f["benchmark"], **{k: f[k] for k in ("hook", *weights.FIELDS, "vision_score", "length") if f.get(k)}, "won_by": p["won"], "at": p["posted"][:10]}]
    keep = [w for b in {w["benchmark"] for w in book.get("winners", [])} for w in [q for q in book["winners"] if q["benchmark"] == b][-5:]]
    return {**book, "winners": [w for w in book.get("winners", []) if w in keep]}

# ---------------------------------------------------------------- the message
def combo(f): return " + ".join(str(x)[:44] for x in (f.get("source_channel"), str(f.get("audio_track") or "").replace("_", " "), weights.WORDS.get(f.get("hook_pattern")), f.get("preset")) if x) or "not noted"
def handle(channel): return insta.channels().get(channel, {}).get("handle", channel)
def digest(memory, good, bad, slots, why, now, days=7):
    new = [p for p in memory.values() if p["snaps"] and age(p, now) <= days * 24 + 24]
    if not new: return ""
    last = lambda p: p["snaps"][max(p["snaps"], key=int)]; best = max(new, key=lambda p: last(p)["views"]); s = last(best)
    say = lambda s: ", ".join(x for x in (f"{s['views']:,} views", f"watched {s['retention']:.0f}%" if "retention" in s else "", f"{s['shares']:,} shares" if s.get("shares") else "", f"{s['saved']:,} saves" if s.get("saved") else "") if x)
    T = ["📈 Daily winner digest", "", f"🏆 Best of the week: {handle(best['channel'])} on { {'instagram': 'Instagram', 'tiktok': 'TikTok'}.get(best['lane'], 'YouTube')}", f"\"{str(best['features'].get('hook') or 'no line')[:80]}\"", say(s), f"Combo: {combo(best['features'])}", "",
         f"New winners: {len(good)}, flops: {len(bad)}, videos looked at: {len(new)}"]
    T += [f"✅ {handle(p['channel'])}: \"{str(p['features'].get('hook') or 'no line')[:50]}\" ({p['won']})" for p in good[:4]]; watched = [last(p)["retention"] for p in new if "retention" in last(p)]
    if watched: T.append(f"Middle watch time: {statistics.median(watched):.0f}%")
    T += ["", "🔁 Cloning next:"] + [f"{handle(s['channel'])}, {s['left']}x: {combo(s)}" for s in slots[:6]] if slots else ["", "🔁 Nothing to clone yet."]
    return "\n".join(T + [f"⚠️ {w}" for w in sorted(why)])

def act(now):
    """What follows at once from fresh numbers: the bio line, a second title, the list for remasters. Each on its own, so that one that fails does not stop the others."""
    import dashboard, engagement_bot, remaster, title_rescue
    for job in (lambda: engagement_bot.breakouts(now), lambda: title_rescue.run(now), lambda: remaster.winners(r2.get_json(dashboard.MEMORY) or {}, now)):
        try: job()
        except (RuntimeError, KeyError, ValueError, OSError) as x: print(f"one step stopped ({type(x).__name__})")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--dashboard", action="store_true"); a = ap.parse_args(); now = datetime.now(timezone.utc)
    if not r2.ready(): print("Nothing to learn from yet: the vault is not set up."); return 0
    import dashboard
    if a.dashboard: dashboard.build(); act(now); return 0
    memory = r2.get_json(MEMORY) or {}; collect(memory, now); n, why = measure(memory, now); first_hour(memory)
    d = json.loads(json.dumps(weights.load(again=True))); both = lambda: json.dumps([d["channels"], d.get("hours") or {}], sort_keys=True); was = both(); d["hours"] = hours(memory, d["rules"]); good, bad = judge(memory, d); L = clone(good, r2.get_json(weights.SLOTS) or [], d["rules"])
    text = digest(memory, good, bad, L, why, now); print(f"{len(memory)} posted videos known, {n} looked at now, {len(good)} winners, {len(bad)} flops, {sum(s['left'] for s in L)} clones ordered" + (f", {len(why)} notes in Telegram" if why else ""))
    if not CI and text: print(text)
    if a.dry_run: return 0
    if both() != was: weights.save({**d, "updated": now.strftime("%Y-%m-%dT%H:%M:%SZ")})
    if good:
        book = json.loads(GOLDEN.read_text(encoding="utf-8")); new = teach(good, book)
        if new != book: GOLDEN.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    r2.put_json("state/slot_plan.json", {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "channels": {c: {"order": h["order"], "posts": h["posts"]} for c, h in d["hours"].items() if h["ready"]}})      # read by the Worker (held() in index.js)
    r2.put_json(weights.SLOTS, L); r2.put_json(MEMORY, memory)                # last: a run that stopped before this judges the same videos again
    by_hand = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if text: notify.digest(text)
    elif by_hand: notify.message("📈 The analytics loop works. No posted video has numbers yet: they come 24 hours after the first post, and nothing is posted while preview mode is on.")
    dashboard.build(); act(now); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
