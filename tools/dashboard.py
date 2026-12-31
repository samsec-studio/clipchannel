"""The numbers of the Telegram Mini App "ClipChannel Studio" (user, 2026-12-31): analytics/dashboard.json in the private vault, read by the Worker clip-drip (/studio/api/data).
   python tools/analytics_loop.py --dashboard     asks YouTube, Instagram and Zernio, then writes the file (analytics_loop.yml does it every morning)
   python tools/dashboard.py --vault              only the arcs and the queues, nothing is asked outside (harvest_vault.yml does it after each harvest); makes an empty dashboard when there is none
Three brands, three platforms, nine accounts. All public videos of an account count, also those that were uploaded by hand.
The platforms only say how many views a video has in all, so the days come from our own memory (state/studio.json): what was gained since the last look. The first look at an older video is only its starting point.
What a platform does not tell stays null and is never guessed: YouTube's Data API gives no shares, reach or saves. "plays" is gone from Meta's API, it is "views" now.
Zernio: GET https://api.zernio.com/v2/metrics/posts (docs.zernio.com, read 2026-12-31). The build log is public: it gets counts only."""
import json, re, sys, tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, r2, stock, tiktok_publisher as tiktok, vault, weights, youtube_scheduler as yts
FILE, MEMORY = "analytics/dashboard.json", "state/studio.json"
BRANDS = {"channel_doomroast": "doomroast", "channel_lumacue": "lumacue", "channel_nearr": "nearr"}; PLATFORMS = ("youtube", "instagram", "tiktok")
METRICS = ("views", "likes", "comments", "shares", "saved", "reach"); GIVES = {"youtube": METRICS[:3], "instagram": METRICS, "tiktok": METRICS}
WINDOWS = {"24h": 1, "7d": 7, "30d": 30}; DAYS, YOUNG, BACK, KEEP = 30, 36, 90, 120      # days in the charts; hours: a video that is younger when it is first seen gained all its views now; days asked of a platform; days in the memory
LANES = {"instagram": "posted/", "youtube": "published/youtube/", "tiktok": "published/tiktok/"}; NOT_LINKED = "not linked"

def when(t): return datetime.fromisoformat(str(t).replace("Z", "+00:00").replace("+0000", "+00:00"))
def iso(t): return t.strftime("%Y-%m-%dT%H:%M:%SZ")
def day_of(now): return f"{now - timedelta(hours=12):%Y-%m-%d}"             # the morning run counts for the day before
def numbers(d): return {k: int(v) for k, v in d.items() if k in METRICS and isinstance(v, (int, float)) and not isinstance(v, bool)}

# ---------------------------------------------------------------- what the platforms say: [{"id", "posted", "url", "title", "n"}]
def youtube(channel, now):
    import analytics_loop
    file = analytics_loop.login(channel)
    if not file: return NOT_LINKED, []
    before, yts.TOKEN = yts.TOKEN, file
    try:
        head = yts.auth(); ask = lambda path: yts.call(f"{yts.API}/youtube/v3/{path}", None, head)[2].get("items", [])
        mine = ask("channels?part=contentDetails&mine=true")
        if not mine: return "no channel on this login", []
        try: ids = [q["contentDetails"]["videoId"] for q in ask(f"playlistItems?part=contentDetails&maxResults=50&playlistId={mine[0]['contentDetails']['relatedPlaylists']['uploads']}")]
        except RuntimeError as x:
            if "404" not in str(x): raise
            ids = []                                                       # a channel without any video has no such list yet
        out = []
        for v in ask(f"videos?part=statistics,snippet,status&id={','.join(ids)}") if ids else []:
            if v.get("status", {}).get("privacyStatus") != "public": continue
            s = v.get("statistics", {}); out.append({"id": v["id"], "posted": v["snippet"]["publishedAt"], "url": f"https://www.youtube.com/shorts/{v['id']}", "title": v["snippet"].get("title", ""), "n": {k: int(s[a]) for k, a in (("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount")) if str(s.get(a, "")).isdigit()}})
        return "ok", out
    except RuntimeError as x: return refused(x), []
    finally: yts.TOKEN = before

def instagram(channel, now):
    own = insta.accounts().get(channel)
    if not own: return NOT_LINKED, []
    out, silent = [], 0
    try: L = insta.graph(f"{own['ig_id']}/media?fields=id,media_product_type,timestamp,permalink,caption,like_count,comments_count&limit=50", own["token"]).get("data", [])
    except RuntimeError as x: return refused(x), []
    for m in L:
        if m.get("media_product_type") != "REELS" or when(m["timestamp"]) < now - timedelta(days=BACK): continue
        n = {"likes": m.get("like_count"), "comments": m.get("comments_count")}
        try: n |= {q["name"]: (q.get("values") or [{}])[0].get("value", (q.get("total_value") or {}).get("value")) for q in insta.graph(f"{m['id']}/insights?metric=views,reach,shares,saved", own["token"]).get("data", [])}
        except RuntimeError: silent += 1
        out.append({"id": m["id"], "posted": m["timestamp"], "url": m.get("permalink", ""), "title": m.get("caption") or "", "n": numbers(n)})
    return ("no insights permission" if out and silent == len(out) else "ok"), out

def zernio(channel, now):
    own = tiktok.login(channel)
    if not own: return NOT_LINKED, []
    out, more = [], ""
    try:
        for _ in range(4):
            # accountId alone: Zernio refuses "platform" beside it (400 invalid_field_value)
            got = tiktok.zernio(f"metrics/posts?accountId={own[1]}&fromDate={now - timedelta(days=BACK):%Y-%m-%d}&toDate={now:%Y-%m-%d}&limit=100{more}", own[0])
            for q in got.get("data") or []:
                m = q.get("metrics") or {}
                if q.get("publishedAt") and m.get("views") is not None: out.append({"id": str(q.get("postId") or q.get("externalPostId")), "posted": q["publishedAt"], "url": q.get("platformPostUrl") or "", "title": "", "n": numbers({**m, "saved": m.get("saves")})})
            next_ = (got.get("pagination") or {}).get("nextCursor")
            if not next_: break
            import urllib.parse; more = "&cursor=" + urllib.parse.quote(str(next_), safe="")
        return "ok", out
    except tiktok.ZernioError as x:
        said = re.match(r"Zernio said (\d+) (\w*)|Zernio did not answer \((\w+)\)", str(x)); print("dashboard: tiktok: " + " ".join(q for q in said.groups() if q) if said else "dashboard: tiktok: no reason given")      # the number and the short code only
        return "statistics are not in the Zernio plan" if x.status == 402 else refused(x), []

ASK = {"youtube": youtube, "instagram": instagram, "tiktok": zernio}
def refused(x):
    """A few plain words. The platform's own message may hold names, so it stays out."""
    return "login refused" if not re.search(r"(?i)quota|rate.?limit", str(x)) and re.search(r"\b(401|403|190)\b|invalid_grant|expired", str(x), re.I) else "no answer today"

# ---------------------------------------------------------------- our own memory: what was gained on which day
def records(M, now):
    """What our clips were made of, by the number the platform knows them by. Each file is read once."""
    K = M.setdefault("files", {}); R = M.setdefault("made", {})
    for lane, prefix in LANES.items():
        for key, _, at in r2.listing(prefix):
            if key in K or at < now - timedelta(days=KEEP): continue
            q = r2.get_json(key) or {}; f = q.get("features") or {}; K[key] = iso(at); keep = {k: str(f[k])[:120] for k in ("hook", "hook_pattern", "audio_track", "remaster_of") if f.get(k)} | {"clip": q.get("clip") or ("" if lane == "youtube" else Path(key).stem)} | {"posted": q.get("posted")}
            for i in {q.get("media")} if lane == "instagram" else {q.get("id")} if lane == "youtube" else {q.get("post"), q.get("video")}:
                if i: R[f"{lane}:{i}"] = {**keep, "channel": key.split("/")[-2]}

def made_of(R, platform, p):
    """The record of a video, or {}: TikTok's is found by Zernio's number or by the one in the address."""
    last = re.search(r"/video/(\d+)", p["url"]); return R.get(f"{platform}:{p['id']}") or (R.get(f"{platform}:{last[1]}") if last else None) or {}

def note(M, name, posts, now):
    """Adds what the videos of one account gained since the last look to today."""
    day = day_of(now); T = M.setdefault("days", {}).setdefault(name, {}).setdefault(day, {}); platform = name.split(":")[1]
    for p in posts:
        q = M.setdefault("posts", {}).setdefault(f"{platform}:{p['id']}", {"account": name}); old = q.get("n"); fresh = now - when(p["posted"]) < timedelta(hours=YOUNG)
        for k, v in p["n"].items():
            gain = max(0, v - old[k]) if old and k in old else v if fresh and not old else 0
            if gain: T[k] = T.get(k, 0) + gain; d = q.setdefault("days", {}).setdefault(day, {}); d[k] = d.get(k, 0) + gain
        q.update(n={**(old or {}), **p["n"]}, seen=iso(now), posted=p["posted"], url=p["url"], title=" ".join(p["title"].split())[:90] or q.get("title", ""), **{k: v for k, v in made_of(M.get("made", {}), platform, p).items() if k not in ("channel", "posted")})

def tidy(M, now):
    old = iso(now - timedelta(days=KEEP)); short = f"{now - timedelta(days=2 * DAYS + 5):%Y-%m-%d}"
    M["posts"] = {k: q for k, q in M.get("posts", {}).items() if q.get("seen", "") > old}; M["files"] = {k: t for k, t in M.get("files", {}).items() if t > old}
    M["made"] = {k: q for k, q in M.get("made", {}).items() if str(q.get("posted") or "9") > old}
    for q in [*M["posts"].values()]: q["days"] = {d: n for d, n in q.get("days", {}).items() if d > short}
    M["days"] = {a: {d: n for d, n in T.items() if d > short} for a, T in M.get("days", {}).items()}

# ---------------------------------------------------------------- the file
def total(T, days, k): return sum(T.get(d, {}).get(k, 0) for d in days)
def rate(n): base = n.get("reach") or n.get("views"); return round(100 * n["shares"] / base, 2) if base and n.get("shares") is not None else None
def song(name): return re.sub(r"_[0-9a-f]{8}$", "", name or "").replace("_", " ").strip()

def account(M, channel, platform, status, days):
    name = f"{BRANDS[channel]}:{platform}"; T = M.get("days", {}).get(name, {}); P = [q for q in M.get("posts", {}).values() if q["account"] == name]; give = [k for k in GIVES[platform] if not P or any(k in q["n"] for q in P)]      # TikTok tells reach and saves only of business logins
    week = [f"{when(days[-1] + 'T00:00:00Z') - timedelta(days=i):%Y-%m-%d}" for i in range(14)]; now_, before = total(T, week[:7], "views"), total(T, week[7:], "views")
    return {"brand": BRANDS[channel], "platform": platform, "handle": insta.channels().get(channel, {}).get("handle", ""), "status": status, "posts": len(P),
            "total": {k: sum(q["n"].get(k, 0) for q in P) if k in give else None for k in METRICS}, "series": {k: [T.get(d, {}).get(k, 0) for d in days] if k in give else None for k in METRICS},
            "windows": {w: {k: total(T, days[-n:], k) if k in give else None for k in METRICS} for w, n in WINDOWS.items()}, "week_before": before, "trend_7d": round(100 * (now_ - before) / before, 1) if before else None}

def clips(M, days):
    """The strongest videos of every account, for each window and in all."""
    out = {}
    for k, q in M.get("posts", {}).items():
        brand, platform = q["account"].split(":"); g = {w: total(q.get("days", {}), days[-n:], "views") for w, n in WINDOWS.items()}
        out.setdefault(q["account"], []).append({"brand": brand, "platform": platform, "hook": q.get("hook") or q.get("title") or "", "audio": song(q.get("audio_track")), "url": q.get("url", ""), "posted": q["posted"], "views": q["n"].get("views", 0), "likes": q["n"].get("likes"), "shares": q["n"].get("shares"), "share_rate": rate(q["n"]), "gained": g})
    keep = []
    for L in out.values():
        for by in (lambda c: c["views"], *(lambda c, w=w: c["gained"][w] for w in WINDOWS)): keep += [c for c in sorted(L, key=by, reverse=True)[:8] if c not in keep]
    return sorted(keep, key=lambda c: -c["views"])

def combos(M):
    """Which kind of line with which song brought how much. Only clips the engine made: of others nobody wrote it down."""
    C = {}
    for q in M.get("posts", {}).values():
        if not q.get("audio_track") or not q["n"].get("views"): continue
        brand, platform = q["account"].split(":"); c = C.setdefault((brand, platform, q.get("hook_pattern") or "", song(q["audio_track"])), {"clips": 0, "views": 0, "shares": 0, "base": 0}); n = q["n"]; c["clips"] += 1; c["views"] += n["views"]
        if n.get("shares") is not None: c["shares"] += n["shares"]; c["base"] += n.get("reach") or n["views"]
    return sorted(({"brand": b, "platform": p, "line": h.replace("_", " ") or "no line", "audio": a, **c} for (b, p, h, a), c in C.items()), key=lambda c: -c["views"] / c["clips"])[:60]

def footage(): return {"goal": stock.TARGET, "arcs": {b: len(stock.arcs(c)) for c, b in BRANDS.items()}, "packages": {b: len(vault.waiting(c)) for c, b in BRANDS.items()}, "reddit_posts": len(stock.posts()), "bytes": r2.used(), "limit": r2.ROOM}

def slots(now, first, n, order=None):
    """The next n slots of an account, as the Worker counts them (due() and held() in src/index.js): in its first week only the second and the fourth of the day; with an order of the strongest hours the n clips take the best ones of each day, but one day in five all of them."""
    V = tomllib.loads((ROOT / "cloudflare/drip-publisher/wrangler.toml").read_text(encoding="utf-8"))["vars"]; S = [s.strip() for s in V["SLOTS"].split(",")]; off = timedelta(hours=float(V.get("UTC_OFFSET", 0))); local = (now + off).replace(second=0, microsecond=0); out = []
    rank = lambda s: order.index(s) if s in order else len(order)
    for d in range(400):
        date = (local + timedelta(days=d)).date(); left = []
        for i, s in enumerate(S):
            h, m = map(int, s.split(":")); at = (local + timedelta(days=d)).replace(hour=h, minute=m) - off
            warm = not first or at - when(first) < timedelta(days=float(V.get("WARM_DAYS", 7)))
            if at > now and (i in (1, 3) or not warm): left.append((s, iso(at), warm))
        if order and left and not any(w for *_, w in left) and (date - datetime(1970, 1, 1).date()).days % 5: best = sorted(left, key=lambda q: rank(q[0]))[:n - len(out)]; left = [q for q in left if q in best]
        out += [q[1] for q in left][:n - len(out)]
        if len(out) >= n: return out
    return out

def queues(M, now):
    """How many approved clips wait for a slot, and when the next ones go. YouTube keeps its own clock: there it is the uploads with a time that is still to come."""
    out = {}; plan = r2.get_json("state/slot_plan.json") or {}; plan = plan.get("channels") or {} if plan.get("updated") and now - when(plan["updated"]) < timedelta(days=14) else {}
    for c, b in BRANDS.items():
        out[b] = {}
        for platform, prefix, memory in (("instagram", "queue", "drip"), ("tiktok", "tiktok", "tiktok")):
            L = [k.rsplit("_", 1)[-1][:16] for k, _, _ in sorted(r2.listing(f"{prefix}/{c}/"))]; n = len(L); out[b][platform] = {"waiting": n, "next": slots(now, (r2.get_json(f"state/{memory}_{c}.json") or {}).get("first"), max(1, min(n, 40)), (plan.get(c) or {}).get("order"))[:5]}; waits = {**(waits if platform == "tiktok" else {}), platform: L}
        T = dict(zip(waits["tiktok"], slots(now, (r2.get_json(f"state/tiktok_{c}.json") or {}).get("first"), max(1, min(len(waits["tiktok"]), 40)), (plan.get(c) or {}).get("order"))))      # TikTok starts, the others follow
        def after(clip, hours):
            t = T.get(clip) or (r2.get_json(f"published/tiktok/{c}/{clip}.json") or {}).get("posted"); return iso(max(now, when(t) + timedelta(hours=hours))) if t else None
        follow = [after(v, 2) for v in waits["instagram"][:5]]
        if any(follow): free = iter(out[b]["instagram"]["next"]); out[b]["instagram"]["next"] = sorted(t for t in (f or next(free, None) for f in follow) if t)
        line = [k.rsplit("_", 1)[-1][:16] for k, _, _ in sorted(r2.listing(f"youtube/{c}/"))]
        later = sorted([t for v in line[:5] if (t := after(v, 4))] + [q["posted"] for k, q in M.get("made", {}).items() if k.startswith("youtube:") and q["channel"] == c and q.get("posted") and when(q["posted"]) > now]); out[b]["youtube"] = {"waiting": len(later) + len(line) - sum(1 for v in line[:5] if after(v, 4)), "next": [iso(when(t)) for t in later[:5]]}
    return out

def shape(M, status, now):
    end = when(day_of(now) + "T00:00:00Z"); days = [f"{end - timedelta(days=DAYS - 1 - i):%Y-%m-%d}" for i in range(DAYS)]
    return {"version": 1, "generated": M.get("asked"), "since": M.get("since"), "days": days, "accounts": [account(M, c, p, status.get(f"{b}:{p}", "not asked yet"), days) for c, b in BRANDS.items() for p in PLATFORMS],
            "clips": clips(M, days), "combos": combos(M), "vault": footage(), "queue": queues(M, now), "vault_at": iso(now)}

def build(ask=True, now=None):
    """Writes the file and returns it. ask: whether the platforms are asked, or only the vault is counted."""
    now = now or datetime.now(timezone.utc); M = r2.get_json(MEMORY) or {}; records(M, now)
    if ask:
        M["status"] = {}
        for c, b in BRANDS.items():
            for p in PLATFORMS:
                try: said, posts = ASK[p](c, now)
                except (KeyError, ValueError, TypeError, OSError, AttributeError) as x: said, posts = "no answer today", []; print(f"dashboard: {p} could not be read ({type(x).__name__})")
                M["status"][f"{b}:{p}"] = said; note(M, f"{b}:{p}", posts, now)
        M["asked"] = iso(now); M.setdefault("since", day_of(now))
    tidy(M, now); D = shape(M, M.get("status", {}), now); r2.put_json(FILE, D); r2.put_json(MEMORY, M)
    ok = sum(a["status"] == "ok" for a in D["accounts"]); print(f"dashboard: {ok} of 9 accounts answered, {sum(a['posts'] for a in D['accounts'])} videos, {sum(D['vault']['arcs'].values())} arcs, {sum(q['waiting'] for b in D['queue'].values() for q in b.values())} clips with a slot"); return D

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if not r2.ready(): sys.exit("The vault is not set up yet.")
    if sys.argv[1:] != ["--vault"]: sys.exit(__doc__)
    build(ask=False)
