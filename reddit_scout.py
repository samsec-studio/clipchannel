"""Finds popular short videos on Reddit. Reads post details only (titles, scores, lengths).
   python reddit_scout.py                 the list
   python reddit_scout.py --links         the pages to save from your own browser if Reddit refuses the program
   python reddit_scout.py --get URL --permission "u/name said yes on 30 Dec"      one post you may use -> download + wasted_meme plan
   python reddit_scout.py --check Unexpected funnyvideos                            does Reddit answer right now?
   python reddit_scout.py --stock                                                   harvest_vault.yml: clean posts for Doomroast into the private vault, for the next days
Ways to get the lists, tried in this order (on GitHub, too, everything comes directly and costs nothing, since 2027-01-01: the lists of reddit.com with the user's own login, the videos from v.redd.it):
  1. credentials/reddit.json {"client_id": "...", "client_secret": "..."} (Reddit's official app login): live numbers
     Without it, and only through the proxy: Reddit's public .json lists, first without and then with your cookies; one refusal ends this way
  2. Pullpush (api.pullpush.io), a public archive of Reddit run by others. No login or cookies. It gives real scores, lengths and video
     links, but it runs months behind (newest post 13 Oct when tried on 29 Dec 2026) and is often slow. So: all-time top, not today's.
  3. result pages you saved as temp/reddit/<anything>.json from your own browser, when the other two give nothing
It does not disguise itself as a browser. The videos belong to the people who made them: nothing found here is posted by itself. The cloud job
(render_tournament.py chaos) makes memes of them for Doomroast and sends those to your Telegram with the creator's name and link, for you to decide."""
import argparse, base64, gzip, http.cookiejar, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
import common, onscreen, quality_gate, routing, tube_proxy
from common import LOGINS, saved, site, ytdlp
AGENT = f"{sys.platform}:clip-scout:1.1 (finds popular short videos; reads lists, opens single posts, a few requests an hour)"      # the form Reddit asks programs for (platform:name:version, what it does); it never pretends to be a browser
SAVED, LOGIN = ROOT / "temp/reddit", ROOT / "credentials/reddit.json"
PULLPUSH = "https://api.pullpush.io/reddit/search/submission/?"
ONLY = []                                  # the subreddits of the pillar whose turn it is (config/vault_sources.json); empty: those of the niche
REFUSED = {}                               # post -> why its footage was refused, for the report
SEEN = {}                                  # details of the posts already listed, so that no post is asked for twice

def config(): return json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))
def address(sub, period, limit, host="https://reddit.com", ext=".json"): return f"{host}/r/{sub}/top{'/' + ext if ext else ''}?t={period}&limit={limit}"
def fetch(url, headers, jar=None, timeout=30):
    paid = tube_proxy.on() and tube_proxy.key_of([url])                     # only reddit.com itself: a list of fifty posts is some 50 kB when it comes packed
    if paid and tube_proxy.full(): raise OSError(tube_proxy.ENOUGH)
    opener = urllib.request.build_opener(*(tube_proxy.handlers("reddit") if paid else []), *([urllib.request.HTTPCookieProcessor(jar)] if jar is not None else []))
    with opener.open(urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json", "Accept-Encoding": "gzip", **headers}), timeout=timeout) as r: d = r.read()
    if paid: tube_proxy.count(len(d))
    return json.loads(gzip.decompress(d) if d[:2] == b"\x1f\x8b" else d)

def patient(url, jar):
    """One request; on "too many requests" wait as long as Reddit says (60s at most) and try once more."""
    try: return fetch(url, {}, jar)
    except urllib.error.HTTPError as x:
        if x.code != 429: raise
        try: wait = int(x.headers.get("Retry-After") or 10)
        except ValueError: wait = 10
        time.sleep(min(wait, 60)); return fetch(url, {}, jar)

def pullpush(**query):
    """Posts from the Pullpush archive. A slow or busy answer is asked for once more."""
    url = PULLPUSH + urllib.parse.urlencode(query)
    for i in range(2):
        try: return fetch(url, {}, timeout=90)["data"]
        except urllib.error.HTTPError as x:
            if i or x.code not in (429, 500, 502, 503, 504): raise
        except OSError:
            if i: raise
        time.sleep(10)

LISTS, FRESH, OLD = "state/reddit_lists/", 20 * 3600, 14 * 86400              # the last list of each subreddit in the vault; how long it is as good as new, and how long it helps out when the archive says no
WANTED = ("id", "subreddit", "title", "author", "permalink", "url", "created_utc", "score", "upvote_ratio", "num_comments", "num_crossposts", "is_video", "over_18", "removed_by_category", "thumbnail")
def archive(sub):
    """A subreddit's best posts of all time from Pullpush. They hardly change, so the archive, run by volunteers, is asked once a day at most; when it refuses or is slow, the last list is used (GitHub got HTTP 403 on 2027-01-01 and had no posts at all)."""
    import r2; key = f"{LISTS}{sub.lower()}.json"; old = None
    try: old = r2.get_json(key) if r2.ready() else None
    except (r2.R2Error, ValueError): pass
    age = time.time() - old["at"] if isinstance(old, dict) and isinstance(old.get("posts"), list) and isinstance(old.get("at"), (int, float)) else 1e12
    if age < FRESH: return old["posts"]
    try: P = pullpush(subreddit=sub, size=100, sort="desc", sort_type="score")
    except (OSError, ValueError, KeyError) as x:
        if age > OLD: raise
        print(f"r/{sub}: the archive said no ({why(x)}), so its list of {age / 3600:.0f} hours ago is used", flush=True); return old["posts"]
    keep = [{**{k: d[k] for k in WANTED if d.get(k) is not None}, "secure_media": {"reddit_video": v}} for d in P if isinstance(d, dict) and (v := video_of(d)[0])]
    try:
        if keep and r2.ready(): r2.put_json(key, {"at": int(time.time()), "posts": keep})
    except r2.R2Error: pass
    return P

def why(x): return f"HTTP {x.code}" if getattr(x, "code", None) else type(x).__name__

def video_of(d):
    """(Reddit's video details, its https://v.redd.it/<id> address or None)."""
    v = ((d.get("secure_media") or d.get("media") or {}) or {}).get("reddit_video") or {}
    m = re.match(r"https://v\.redd\.it/\w+", v.get("fallback_url") or d.get("url") or "")
    return v, m[0] if m else None

def browser_login():
    """(your Reddit cookies or None, where they came from). Only reddit.com cookies are kept, and none is ever printed or copied to disk."""
    f = LOGINS["reddit.com"]; jar = http.cookiejar.MozillaCookieJar()
    if saved(f):
        try: jar.load(str(f), ignore_discard=True, ignore_expires=True); source = f"credentials/{f.name}"
        except (OSError, http.cookiejar.LoadError): return None, f"credentials/{f.name} is not a Netscape cookie file"   # the error text can hold a cookie, so it is not shown
    elif os.environ.get("GITHUB_ACTIONS"): return None, "no reddit_cookies.txt secret"
    else:
        try:
            from yt_dlp.cookies import extract_cookies_from_browser
            for k in extract_cookies_from_browser("chrome"):
                if site("https://" + k.domain.lstrip(".")) == "reddit.com": jar.set_cookie(k)
        except Exception as x: return None, f"Chrome's cookies could not be read ({type(x).__name__}: {(str(x).splitlines() or ['?'])[0][:120]})"
        source = "Chrome"
    if not len(jar): return None, f"no Reddit cookies found in {source}"
    return jar, f"{source}, {'signed in' if any(k.name == 'reddit_session' for k in jar) else 'NOT signed in'}"

def check(subs):
    """Ask Pullpush for each subreddit's newest posts once and say what came back, and how old it is."""
    for i, s in enumerate(subs):
        if i: time.sleep(5)
        try:
            P = pullpush(subreddit=s, size=25, sort="desc", sort_type="created_utc")
            new = time.strftime("%Y-%m-%d", time.gmtime(max((float(d["created_utc"]) for d in P), default=0)))
            print(f"r/{s}: {len(P)} posts, {sum(bool(d.get('is_video')) for d in P)} Reddit videos, newest from {new}")
        except (OSError, ValueError, KeyError, TypeError) as x: print(f"r/{s}: Pullpush gave no answer ({why(x)})")

def login():
    """Header for Reddit's official app access, or None."""
    if not LOGIN.exists(): return None
    k = json.loads(LOGIN.read_text(encoding="utf-8")); auth = base64.b64encode(f"{k['client_id']}:{k['client_secret']}".encode()).decode()
    req = urllib.request.Request("https://www.reddit.com/api/v1/access_token", urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(), {"Authorization": "Basic " + auth, "User-Agent": AGENT})
    with tube_proxy.opener("reddit")(req, timeout=30) as r: return {"Authorization": "Bearer " + json.loads(r.read())["access_token"]}

def top_comments(pid, head, n=5):
    """The best comments of a post, as ideas for captions. From the official login, or a saved page temp/reddit/comments/<post id>.json."""
    f = SAVED / f"comments/{pid}.json"
    try:
        if head: time.sleep(1.5); d = fetch(f"https://oauth.reddit.com/comments/{pid}?sort=top&limit=10&depth=1", head)
        elif f.exists(): d = json.loads(f.read_text(encoding="utf-8-sig"))
        else: return []
        C = [q["data"] for q in d[1]["data"]["children"] if q.get("kind") == "t1"]
        return [{"body": q["body"][:200], "score": q.get("score", 0)} for q in sorted(C, key=lambda q: -q.get("score", 0)) if q.get("body") not in (None, "[deleted]", "[removed]") and q.get("author") != "AutoModerator"][:n]
    except (OSError, ValueError, KeyError, IndexError): return []

def subreddits(c, category): return ONLY or c["niches"].get(category, {}).get("subreddits") or c["reddit_subreddits"]

def least(c, category): return max(quality_gate.rules()["reddit_score"], c["niches"].get(category, {}).get("min_score") or c["reddit"]["min_score"])      # upvotes a post needs; at least 88% of its votes must be upvotes too (user, 2026-12-31)

def listings(c, head, category="wasted_meme"):
    """Yields (where it came from, a listing in Reddit's shape): the official app login, or else Pullpush's all-time top."""
    subs = subreddits(c, category)
    if head:
        daily = c["reddit"].get("also_daily", [])
        for s, p in [(s, p) for s in subs for p in (["week", "day"] if s in daily else ["week"])]: time.sleep(1.5); yield f"r/{s} {p}", fetch(address(s, p, 30, "https://oauth.reddit.com", ""), head)
        return
    got = own_lists(subs) if len(REFUSALS) < 2 else []; yield from got
    if len(got) == len(subs): return
    failed = 0
    for i, s in enumerate(subs[len(got):]):
        if i: time.sleep(5)
        try: P = archive(s)
        except (OSError, ValueError, KeyError) as x:
            failed += 1; print(f"r/{s}: Pullpush gave no answer ({why(x)})", flush=True)
            if failed >= 3: print("Three in a row, so I stopped asking.", flush=True); return
            continue
        failed = 0; yield f"r/{s} all-time", {"data": {"children": [{"data": d} for d in P]}}

def own_lists(subs):
    """Reddit's lists of this week, on GitHub, with the user's own login and under the program's own name. [(name, listing)], or [] when Reddit says no. Asked directly (measured 2027-01-01: 200 with the login, 403 without it, .rss 404), so no proxy, relay or tunnel is needed."""
    if not os.environ.get("GITHUB_ACTIONS"): return []
    for jar in (browser_login()[0],):
        if jar is None: REFUSALS.append("no login"); print("reddit: its own lists need the login", flush=True); return []
        out = []
        for i, s in enumerate(subs):
            if i: time.sleep(2)
            try: out.append((f"r/{s} week", patient(address(s, "week", 50, "https://www.reddit.com"), jar)))
            except (OSError, ValueError) as x:
                print(f"reddit: its own lists were refused ({why(x)}, {'with' if jar is not None else 'without'} the login)", flush=True); REFUSALS.append(why(x)); break
        if out: print(f"reddit: {len(out)} of its own lists came", flush=True); return out
    return []
REFUSALS = []

def saved_pages():
    for f in sorted(SAVED.glob("*.json")) if SAVED.exists() else []: yield f.name, json.loads(f.read_text(encoding="utf-8-sig"))

def too_small(v):
    """Reddit itself says that the video has less than the lines the gate asks for: the download would be refused, so it takes no place among the posts that are looked at. Unknown sizes pass; the gate measures them."""
    side = min(v.get("width") or 0, v.get("height") or 0); return 0 < side < quality_gate.rules()["meme_lines"]

def posts(category="wasted_meme"):
    """Native Reddit videos that are short and popular, best first."""
    c = config(); r = c["reddit"]; out = {}
    def sources(head):
        yield from listings(c, head, category)
        if not out: yield from saved_pages()
    try:
        try: head = login()
        except (OSError, ValueError, KeyError) as x: head = None; print(f"Reddit's app login was refused ({why(x)}), so I asked Pullpush.")
        wanted = {s.lower() for s in subreddits(c, category)}
        for name, data in sources(head):
            n = 0
            for d in (q["data"] for q in data.get("data", {}).get("children", [])):
                v = ((d.get("secure_media") or d.get("media") or {}) or {}).get("reddit_video") or {}
                if d.get("subreddit", "").lower() not in wanted or not d.get("is_video") or d.get("over_18") or d.get("removed_by_category") or not r["min_seconds"] <= v.get("duration", 0) <= r["max_seconds"] or d.get("score", 0) < least(c, category) or not quality_gate.popular(d) or too_small(v) or routing.off_niche(d.get("title"), "channel_doomroast"): continue
                h = max((time.time() - float(d["created_utc"])) / 3600, 1); s, k = d["score"], d.get("num_comments", 0); n += 1; SEEN[d["id"]] = d
                out[d["id"]] = {"platform": "Reddit", "id": d["id"], "title": d["title"][:140], "url": "https://www.reddit.com" + d["permalink"], "creator": "u/" + d.get("author", "?"), "subreddit": d["subreddit"], "views": s, "likes": s, "comments": k, "shares": d.get("num_crossposts", 0), "duration": v["duration"], "height": v.get("height"), "posted": float(d["created_utc"]), "video": video_of(d)[1], "hours_old": round(h, 1), "views_per_hour": round(s / h, 1), "score": round(s / h * d.get("upvote_ratio", 1) * (1 + 30 * d.get("num_crossposts", 0) / max(s, 1)), 1), "exact": True, "description": "", "cover": d.get("thumbnail"), "niche": category}
            print(f"reddit  {name}: {n} fit", flush=True)
        for q in sorted(out.values(), key=lambda q: -q["score"])[:10]: q["top_comments"] = top_comments(q["id"], head)      # only for the leaders
    except (OSError, ValueError, KeyError) as x: print(f"Reddit could not be read: {x}")
    return sorted(out.values(), key=lambda q: -q["score"])

def get(url, permission, category="wasted_meme"):
    """Download one post that may be used, and write its plan."""
    if not permission or len(permission.strip()) < 8: sys.exit('This is someone else\'s video. Ask them first, then pass --permission "who said yes, and when". Your own videos: --permission "my own video".')
    plan = plan_of(url, category, permission.strip())
    print(f"Saved the video and {plan.name}. Read the caption (it is only a draft), then: python tools/make_clip.py plans/{plan.name}")

def bring(pid, url, post):
    """The video of one post as source/reddit_<id>.mp4: from the shelf in the vault, else from Reddit. SystemExit when it does not work."""
    src = ROOT / f"source/reddit_{pid}.mp4"; src.parent.mkdir(exist_ok=True); import r2, together
    if pid in together.KEPT and src.exists(): return src                    # from the first pass of a batch
    if r2.ready() and r2.exists(f"{SHELF}{pid}.mp4"): return r2.get(f"{SHELF}{pid}.mp4", src)
    how = ("--user-agent", AGENT, "-f", f"bestvideo[height>={(low := quality_gate.rules()['meme_lines'])}][width>={low}]+bestaudio/best[height>={low}][width>={low}]", "--merge-output-format", "mp4", "--write-info-json", "-o", str(src))
    video = video_of(post)[1] if post else None; e = ""
    if video: c, o, e = ytdlp(*how, video + "/DASHPlaylist.mpd", timeout=180, cookies=False)      # the video server first: reddit.com refuses more often. Picture and sound (Reddit's "fallback" link has no sound)
    if video and not src.exists() and "Requested format is not available" not in e: c, o, e = ytdlp(*how, video + "/HLSPlaylist.m3u8", timeout=180, cookies=False)
    if not src.exists() and not tube_proxy.on() and "Requested format is not available" not in e: c, o, e2 = ytdlp(*how, url, timeout=180, cookies=False); e = e2 or e      # a Reddit address: ytdlp adds the Reddit login itself. When the video server already said that no version is big enough, reddit.com has nothing better
    if not src.exists(): sys.exit("The download did not work: " + (e.strip().splitlines() or ["?"])[-1][:300])
    if video and not common.has_sound(src) and video_of(post)[0].get("has_audio") is not False: resound(src, video)
    return src
def resound(src, video):
    """The picture came without its sound: the sound is fetched on its own, from either list of the video server, and joined to it. True when that worked; else the file stays as it was."""
    import subprocess
    for name in ("HLSPlaylist.m3u8", "DASHPlaylist.mpd"):
        part, both = src.with_name(src.stem + "_sound.m4a"), src.with_name(src.stem + "_both.mp4")
        try:
            ytdlp("--user-agent", AGENT, "-f", "bestaudio", "-o", str(part), f"{video}/{name}", timeout=90, cookies=False)
            if part.exists() and common.has_sound(part) and not subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(part), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", str(both)], capture_output=True).returncode and common.has_sound(both): both.replace(src); print("reddit: its sound was missing and was fetched on its own", flush=True); return True
        finally: part.unlink(missing_ok=True); both.unlink(missing_ok=True)
    return False
MUTE = "the clip has no sound of its own"

SHELF, KNOWN = "raw/channel_doomroast/reddit/", "state/reddit_seen.json"    # clean posts that wait for the next days (private, with their credit), and the numbers of all posts that were tried or used
def seen(): import r2; return r2.get_json(KNOWN) or []
def note(ids): import r2; r2.put_json(KNOWN, list(dict.fromkeys([*seen(), *ids]))[-1500:])
def unnote(pid): import r2; r2.put_json(KNOWN, [i for i in seen() if i != pid])
def shelf():
    """[{the entry of posts(), "raw": what Reddit says about the post}] of the posts that wait in the vault, oldest first."""
    import r2; L = [d for _, k in sorted((at, k) for k, _, at in r2.listing(SHELF) if k.endswith(".json")) if isinstance(d := r2.get_json(k), dict) and re.fullmatch(r"\w+", str(d.get("id")))]; return sorted(L, key=lambda d: not d.get("drop"))      # what the user sent with /drop first
def post(pid):
    """What Reddit says about one post, with the user's own login, else the Pullpush archive. None when neither knows it."""
    jar = browser_login()[0]
    try: d = patient(f"https://www.reddit.com/comments/{pid}.json?limit=1", jar)[0]["data"]["children"][0]["data"]
    except (OSError, ValueError, KeyError, IndexError, TypeError): d = next(iter(pullpush(ids=pid)), None)
    return {k: d[k] for k in (*WANTED, "media", "secure_media") if k in d} if d and d.get("id") == pid and d.get("permalink") and d.get("subreddit") else None
def take_off(pid): import r2; [r2.delete(f"{SHELF}{pid}{x}") for x in (".json", ".mp4")]

def stock(most=6, minutes=25):
    """Clean posts for Doomroast into the vault until its shelf is full (tools/stock.py: POSTS). Only the footage gate decides here; the vision model picks the moment and the line on the day it is drawn. Prints numbers only."""
    import collections, outcome, patterns, r2, render_tournament, stock as shelf_
    global ONLY
    room = min(most, shelf_.POSTS - len(shelf_.posts())); end = time.time() + 60 * minutes; got = 0; no = collections.Counter(); tried = []
    if room <= 0: print("reddit: enough posts lie in the vault"); return 0
    import auto_director as brain
    if not brain.awake(): print("reddit: 0 posts stored, " + brain.ASLEEP); return 0
    old = set(seen())
    for p in render_tournament.turns("chaos"):
        ONLY = p.get("subreddits", [])
        with outcome.listen(): L = [q for q in posts() if q["id"] not in old and not patterns.blocked(q.get("creator"), q["id"])]
        ONLY = []
        for q in L[:10]:
            if got >= room or time.time() > end: break
            old.add(q["id"]); why = ""; src = ROOT / f"source/reddit_{q['id']}.mp4"
            try:
                with outcome.listen(): bring(q["id"], q["url"], SEEN.get(q["id"])); why = MUTE if not common.has_sound(src) else quality_gate.clean([src], check_file=True, **quality_gate.ease("reddit"))
                if not why: r2.put(f"{SHELF}{q['id']}.mp4", src); r2.put_json(f"{SHELF}{q['id']}.json", {**q, "judge": p.get("judge"), "raw": SEEN.get(q["id"])}); got += 1
            except (SystemExit, OSError, ValueError, KeyError, RuntimeError) as x: why = outcome.reason(x) or (outcome.NO_VIDEO if isinstance(x, SystemExit) else f"could not be read ({type(x).__name__})")
            finally: [f.unlink(missing_ok=True) for f in (src, src.with_suffix(".info.json"))]
            if why: no[re.sub(r"\s*\(Lap.*|\s*\(-.*", "", why)] += 1
            if why and not re.search(r"blocked|could not be|nobody|too many|did not answer", why): tried.append(q["id"])      # refused for good: not asked again
        if got >= room or time.time() > end: break
    if tried: note(tried)
    print(f"reddit: {got} posts stored" + (f", its own lists: {'refused ' + REFUSALS[0] if REFUSALS else 'yes'}" if os.environ.get("GITHUB_ACTIONS") else "") + "".join(f", {n} {w}" for w, n in no.most_common())); return got

def plan_of(url, category, permission, strict=False, judge=None, again=None, line=None):
    """Downloads one post and writes its plan, for Doomroast only: NEARR and Lumacue take nothing from Reddit (user, 2026-12-31). strict (the cloud job): None for a clip that is poor, dull or off the subject. judge: the pillar's own question for the vision model."""
    # again: lines this post had before; it passed the look at its footage then, and only gets a new line (render_tournament.redo). The finished video goes through every check as always. line: the line it keeps (only the picture is drawn anew)
    import subprocess
    if category == "couples_meme": sys.exit("NEARR takes nothing from Reddit any more.")
    import tg_memes; m = re.search(r"/comments/(\w+)", url) or (None, tg_memes.post_of(url))      # a video from a public Telegram channel lies on the same shelf
    if not m[1]: sys.exit("That is not a Reddit post address.")
    try: post = SEEN.get(m[1]) or next(iter(pullpush(ids=m[1])), None)
    except (OSError, ValueError, KeyError) as x: post = None; print(f"Pullpush gave no details for this post ({why(x)}).")
    if post and post.get("over_18"): sys.exit("That post is marked adults only, so nothing was downloaded.")
    src = bring(m[1], url, post); import together; again_ = m[1] in together.KEPT; together.HOLD is not None and together.KEPT.append(m[1])
    info = src.with_suffix(".info.json"); i = json.loads(info.read_text(encoding="utf-8")) if info.exists() else {}
    if (i.get("age_limit") or 0) >= 18: src.unlink(); info.unlink(missing_ok=True); sys.exit("That post is marked adults only, so I deleted the download.")
    poor = MUTE if not common.has_sound(src) else quality_gate.clean([src], check_file=True, **quality_gate.ease("reddit"))               # size, bit rate, writing on the picture, before anything else is asked; not how sharp it is (user, 2027-01-01)
    if poor and strict: src.unlink(); info.unlink(missing_ok=True); print(f"passed over: {poor}"); REFUSED[m[1]] = poor; return None
    if poor: print(f"Note: {poor}.")
    title, who = (post["title"], "u/" + post.get("author", "?")) if post else (i.get("title", ""), i.get("uploader"))
    if not (again_ and (ROOT / f"work/{src.stem}.json").exists()): subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(src)], cwd=ROOT, capture_output=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout or 0)
    comments = top_comments(m[1], login()); import auto_director, hook_lab, visual_director
    seen = visual_director.judge(src, title, judge or category, title=title, channel="channel_doomroast", looks=1)
    if strict and not (seen and (seen["passed"] or again is not None)): src.unlink(); info.unlink(missing_ok=True); return None      # nobody looked: not taken
    if seen and not seen["passed"]: print(f"Note: little happens on screen ({seen['score']}/100). You may want another clip.")
    heard = ROOT / f"work/{src.stem}.json"; spoken = " ".join(q.get("text", "") for q in json.loads(heard.read_text(encoding="utf-8")).get("segments", [])) if heard.exists() else ""
    pick = line or hook_lab.roast(visual_director.sheet(src), (seen or {}).get("what"), spoken, title, comments, again or ()) or (seen or {}).get("line"); drafts = [{"text": pick}] if pick else []
    if not pick: pick, drafts = auto_director.best_caption(title, comments, None)
    plan = ROOT / f"plans/meme_reddit_{m[1]}.json"
    plan.write_text(json.dumps({"style": "wasted_meme", "niche": category, "judge": judge, "vibe": (seen or {}).get("vibe"), "extras": (seen or {}).get("extras") or {}, "runner_up": hook_lab.SECOND.get(pick), "keep_whole": True, "own_headline": quality_gate.HEADLINE.get(src, False), "caption": onscreen.sentence(pick), "caption_drafts": [q["text"] for q in drafts], "source_title": title, "top_comments": comments, "source_url": url, "credit": who, "permission": permission, "source": f"source/reddit_{m[1]}.mp4", "segments": [{"start": 0, "end": round(dur - .02, 2)}]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return plan

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--links", action="store_true"); ap.add_argument("--stock", action="store_true"); ap.add_argument("--get"); ap.add_argument("--permission"); ap.add_argument("--category", choices=["wasted_meme", "couples_meme"], default="wasted_meme"); ap.add_argument("--show", type=int, default=10); ap.add_argument("--check", nargs="+"); a = ap.parse_args()
    if a.links:
        c = config(); SAVED.mkdir(parents=True, exist_ok=True); print(f"Open each page in your browser, press Ctrl+S, and save it into {SAVED} as a .json file:")
        for s in subreddits(c, a.category): print(f"  {address(s, 'week', 25)}")
    elif a.stock: stock()
    elif a.get: get(a.get, a.permission, a.category)
    elif a.check: check(a.check)
    else:
        P = posts(a.category)
        for i, k in enumerate(P[:a.show], 1): print(f"{i:2d}. {time.strftime('%Y-%m-%d', time.gmtime(k['posted']))}  {k['views']:,} upvotes  {k['comments']:,} comments  {k['duration']}s  r/{k['subreddit']}  {k['creator']}  {k['title'][:80]}  {k['url']}")
        print(f"\n{len(P)} posts fit.")
