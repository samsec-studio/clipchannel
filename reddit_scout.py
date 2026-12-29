"""Finds popular short videos on Reddit. Reads post details only (titles, scores, lengths).
   python reddit_scout.py                 the list
   python reddit_scout.py --links         the pages to save from your own browser if Reddit refuses the program
   python reddit_scout.py --get URL --permission "u/name said yes on 30 Dec"      one post you may use -> download + wasted_meme plan
   python reddit_scout.py --check Unexpected funnyvideos                            does Reddit answer right now?
Three ways to get the lists, tried in this order:
  1. credentials/reddit.json {"client_id": "...", "client_secret": "..."} (Reddit's official app login)
  2. result pages you saved as temp/reddit/<anything>.json from your own browser
  3. reddit.com/.../.json, openly naming this program, with your own Reddit login when there is one: credentials/reddit_cookies.txt
     (Netscape format), or else what this program can read from Chrome on this PC. Refused (403) = it stops asking.
It does not disguise itself as a browser, and nothing found here is downloaded or posted by itself: the videos belong to the people who made them."""
import argparse, base64, http.cookiejar, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
from common import LOGINS, saved, site, ytdlp
AGENT = "windows:clip-scout:1.0 (personal research, post details only)"
SAVED, LOGIN = ROOT / "temp/reddit", ROOT / "credentials/reddit.json"

def config(): return json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))
def address(sub, period, limit, host="https://reddit.com", ext=".json"): return f"{host}/r/{sub}/top{'/' + ext if ext else ''}?t={period}&limit={limit}"
def fetch(url, headers, jar=None):
    opener = urllib.request.build_opener(*([urllib.request.HTTPCookieProcessor(jar)] if jar is not None else []))
    with opener.open(urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json", **headers}), timeout=30) as r: return json.loads(r.read())

def patient(url, jar):
    """One request; on "too many requests" wait as long as Reddit says (60s at most) and try once more."""
    try: return fetch(url, {}, jar)
    except urllib.error.HTTPError as x:
        if x.code != 429: raise
        try: wait = int(x.headers.get("Retry-After") or 10)
        except ValueError: wait = 10
        time.sleep(min(wait, 60)); return fetch(url, {}, jar)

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
    """Ask for each subreddit once and say what came back."""
    jar, source = browser_login(); print(f"Login: {source}")
    for i, s in enumerate(subs):
        if i: time.sleep(1.5)
        try:
            C = [q["data"] for q in patient(address(s, "week", 25), jar)["data"]["children"]]
            print(f"r/{s}: clean JSON, {len(C)} posts, {sum(bool(d.get('is_video')) for d in C)} Reddit videos")
        except urllib.error.HTTPError as x: print(f"r/{s}: refused, HTTP {x.code}")
        except (OSError, ValueError, KeyError, TypeError) as x: print(f"r/{s}: no clean JSON ({type(x).__name__})")

def login():
    """Header for Reddit's official app access, or None."""
    if not LOGIN.exists(): return None
    k = json.loads(LOGIN.read_text(encoding="utf-8")); auth = base64.b64encode(f"{k['client_id']}:{k['client_secret']}".encode()).decode()
    req = urllib.request.Request("https://www.reddit.com/api/v1/access_token", urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(), {"Authorization": "Basic " + auth, "User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=30) as r: return {"Authorization": "Bearer " + json.loads(r.read())["access_token"]}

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

def subreddits(c, category): return c["niches"].get(category, {}).get("subreddits") or c["reddit_subreddits"]

def listings(c, head, category="wasted_meme"):
    """Yields (where it came from, Reddit listing)."""
    subs, daily = subreddits(c, category), c["reddit"].get("also_daily", []); wanted = [(s, p) for s in subs for p in (["week", "day"] if s in daily else ["week"])]
    saved = sorted(SAVED.glob("*.json")) if SAVED.exists() else []
    if head:
        for s, p in wanted: time.sleep(1.5); yield f"r/{s} {p}", fetch(address(s, p, 30, "https://oauth.reddit.com", ""), head)
    elif saved:
        for f in saved: yield f.name, json.loads(f.read_text(encoding="utf-8-sig"))
    else:
        jar, source = browser_login(); print(f"Reddit login: {source}", flush=True)
        for i, (s, p) in enumerate(wanted):
            if i: time.sleep(1.5)
            try: yield f"r/{s} {p}", patient(address(s, p, 25), jar)
            except urllib.error.HTTPError as x:
                print(f"Reddit refused the request (HTTP {x.code}), so I stopped asking. Use --links, or add credentials/reddit_cookies.txt or reddit.json.", flush=True); return
            except OSError as x: print(f"r/{s}: no answer ({x})")

def posts(category="wasted_meme"):
    """Native Reddit videos that are short and popular, best first."""
    c = config(); r = c["reddit"]; out = {}
    try:
        head = login()
        wanted = {s.lower() for s in subreddits(c, category)}
        for name, data in listings(c, head, category):
            n = 0
            for d in (q["data"] for q in data.get("data", {}).get("children", [])):
                v = ((d.get("secure_media") or d.get("media") or {}) or {}).get("reddit_video") or {}
                if d.get("subreddit", "").lower() not in wanted or not d.get("is_video") or d.get("over_18") or not r["min_seconds"] <= v.get("duration", 0) <= r["max_seconds"] or d.get("score", 0) < r["min_score"]: continue
                h = max((time.time() - d["created_utc"]) / 3600, 1); s, k = d["score"], d.get("num_comments", 0); n += 1
                out[d["id"]] = {"platform": "Reddit", "id": d["id"], "title": d["title"][:140], "url": "https://www.reddit.com" + d["permalink"], "creator": "u/" + d.get("author", "?"), "subreddit": d["subreddit"], "views": s, "likes": s, "comments": k, "duration": v["duration"], "height": v.get("height"), "posted": d["created_utc"], "hours_old": round(h, 1), "views_per_hour": round(s / h, 1), "score": round(s / h * (1 + k / max(s, 1) * 5), 1), "exact": True, "description": "", "cover": d.get("thumbnail"), "niche": "wasted_meme"}
            print(f"reddit  {name}: {n} fit", flush=True)
        for q in sorted(out.values(), key=lambda q: -q["score"])[:10]: q["top_comments"] = top_comments(q["id"], head)      # only for the leaders
    except (OSError, ValueError, KeyError) as x: print(f"Reddit could not be read: {x}")
    return sorted(out.values(), key=lambda q: -q["score"])

def get(url, permission, category="wasted_meme"):
    """Download one post that may be used, and write its plan."""
    import caption_linter, subprocess
    if not permission or len(permission.strip()) < 8: sys.exit('This is someone else\'s video. Ask them first, then pass --permission "who said yes, and when". Your own videos: --permission "my own video".')
    m = re.search(r"/comments/(\w+)", url)
    if not m: sys.exit("That is not a Reddit post address.")
    src = ROOT / f"source/reddit_{m[1]}.mp4"; src.parent.mkdir(exist_ok=True)
    c, o, e = ytdlp("-f", "bestvideo[height>=1080]+bestaudio/best[height>=1080]", "--merge-output-format", "mp4", "--write-info-json", "-o", str(src), url, timeout=180, cookies=False)      # a Reddit address: ytdlp adds the Reddit login itself
    if not src.exists(): sys.exit("The download did not work: " + (e.strip().splitlines() or ["?"])[-1][:300])
    info = src.with_suffix(".info.json"); i = json.loads(info.read_text(encoding="utf-8")) if info.exists() else {}
    subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(src)], cwd=ROOT, capture_output=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout or 0)
    comments = top_comments(m[1], login()); pick, drafts = caption_linter.best(i.get("title", ""), comments, "couples" if category == "couples_meme" else None)
    plan = ROOT / f"plans/meme_reddit_{m[1]}.json"; plan.write_text(json.dumps({"style": "wasted_meme", "niche": category, "keep_whole": True, "caption": pick, "caption_drafts": [q["text"] for q in drafts], "source_title": i.get("title", ""), "top_comments": comments, "source_url": url, "credit": i.get("uploader"), "permission": permission.strip(), "source": f"source/reddit_{m[1]}.mp4", "segments": [{"start": 0, "end": round(dur - .02, 2)}]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Saved {src.name} ({dur:.0f}s) and {plan.name}. Read the caption (it is only a draft), then: python tools/make_clip.py plans/{plan.name}")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--links", action="store_true"); ap.add_argument("--get"); ap.add_argument("--permission"); ap.add_argument("--category", choices=["wasted_meme", "couples_meme"], default="wasted_meme"); ap.add_argument("--show", type=int, default=10); ap.add_argument("--check", nargs="+"); a = ap.parse_args()
    if a.links:
        c = config(); SAVED.mkdir(parents=True, exist_ok=True); print(f"Open each page in your browser, press Ctrl+S, and save it into {SAVED} as a .json file:")
        for s in subreddits(c, a.category): print(f"  {address(s, 'week', 25)}")
    elif a.get: get(a.get, a.permission, a.category)
    elif a.check: check(a.check)
    else:
        P = posts(a.category)
        for i, k in enumerate(P[:a.show], 1): print(f"{i:2d}. {k['views_per_hour']:,.0f} upvotes/h  {k['views']:,} upvotes  {k['comments']:,} comments  {k['duration']}s  r/{k['subreddit']}  {k['creator']}  {k['title'][:80]}  {k['url']}")
        print(f"\n{len(P)} posts fit.")
