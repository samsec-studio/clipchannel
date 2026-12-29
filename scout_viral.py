"""Research: which streamer moments are going viral right now? Reads public numbers only and never downloads a video.
   python scout_viral.py [--topic "ishowspeed funny moments"] [--limit 30] [--show 10] [--only youtube|tiktok] [--niche football|streamers|mixed|wasted_meme|couples_meme]
Sources are in config/sources.json. Results: temp/viral_pool.json (the best) and temp/viral_all.json (everything, for viral_radar.py).
YouTube is searched for videos from this week under 4 minutes. Nothing here is reposted: viral_radar.py finds the same moment in the original stream."""
import argparse, concurrent.futures as cf, json, re, sys, threading, time
from pathlib import Path
from urllib.parse import quote_plus
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools"))
from common import ytdlp
STOP = set("ishowspeed speed kai cenat plaqueboymax streamer shorts short fyp foryou viral funny moments clips clip the a an to of in on and is he his with this that for".split())
words = lambda s: {w for w in re.sub(r"[^a-z0-9 ]", " ", s.lower()).split() if w not in STOP and len(w) > 2}
WEEK = "&sp=EgYIAxABGAE%3D"                            # YouTube's own filters: this week + video + under 4 minutes ("this week" alone returns almost nothing)

def ask(args, wait, cookies=True):
    c, o, e = ytdlp("--skip-download", "--ignore-errors", "--no-warnings", "--socket-timeout", "20", "--dump-json", *args, timeout=wait, cookies=cookies); got = []
    for l in o.splitlines():
        try: got.append(json.loads(l))
        except ValueError: pass
    return got, e.strip().splitlines()[-1][:230] if e.strip() and not got else ""

GATE = threading.Semaphore(2)                              # TikTok answers "too many requests" when asked faster
def pull(job):
    kind, name, src, limit, chrome, _ = job; base = ["--flat-playlist", "--playlist-end", limit]
    if kind == "youtube":
        y = [*base, "--extractor-args", "youtubetab:approximate_date", src]; got, err = ask(y, 60)
        if not got: time.sleep(3); got, err = ask(y, 60, cookies=False)      # a stale cookie file can be the reason
        return kind, name, got, err
    base += ["--extractor-retries", "1", "--retries", "1"] + (["--cookies-from-browser", "chrome"] if chrome else [])
    with GATE:
        got, err = ask([*base, src], 40, cookies=False)
        if not got and "does not have" not in err: time.sleep(4); got, err = ask([*base, src], 40, cookies=False)      # TikTok often stalls once
    return kind, name, got, err

def row(d, exact):
    n, v, l = d.get("duration") or 0, d.get("view_count") or 0, d.get("like_count"); ts = d.get("timestamp")
    if not v or not ts: return None
    h = max(1, (time.time() - ts) / 3600); shares = d.get("repost_count") or 0; url = d.get("webpage_url") or d.get("url") or ""
    return {"platform": "TikTok" if "tiktok" in url else "YouTube", "id": d.get("id"), "title": " ".join((d.get("title") or "").split())[:140], "url": url, "creator": d.get("uploader") or d.get("channel"), "views": v, "likes": l, "duration": n, "posted": ts, "hours_old": round(h, 1),
            "views_per_hour": round(v / h, 1), "shares": shares, "score": round(v / h * (1 + (l or 0) / v * 10 + shares / v * 30), 1), "exact": exact, "description": (d.get("description") or "")[:300], "cover": next((t["url"] for t in d.get("thumbnails") or [] if t.get("url")), d.get("thumbnail"))}

def fits(n, name, r):
    """Accounts like Overtime post every sport: in the football niche keep only football."""
    t = f"{r['title']} {r['description']}"
    if any(re.search(q, t) for q in n.get("_ours", [])): return True
    if n.get("never_with_words") and re.search(n["never_with_words"], t, re.I): return False
    return not n.get("only_with_words") or name in n.get("always_ok", []) or bool(re.search(n["only_with_words"], t, re.I))

HEALTH = {}                                                 # what each source gave in the last run, for resilient_scout.py
def scout(topic=None, limit=30, only=None, show=15, niche="mixed"):
    c = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8")); t0 = time.time(); lo, hi = c["duration_limits"]["min_seconds"], c["duration_limits"]["max_seconds"]; jobs = []; pool = {}; N = {k: {**v, "_ours": [q["words"] for q in c.get("original_streams", [])]} for k, v in c["niches"].items() if niche == k or niche == "mixed" and k not in ("wasted_meme", "couples_meme")}
    if only != "tiktok": jobs += [("youtube", q, "https://www.youtube.com/results?search_query=" + quote_plus(q) + v.get("youtube_filter", WEEK), min(limit, 25), False, k) for k, v in N.items() for q in ([topic + " #shorts"] if topic else v["youtube_queries"])]
    if only != "youtube" and not topic: jobs += [("tiktok", n, f"https://www.tiktok.com/@{n}", limit, c.get("use_chrome_cookies"), k) for k, v in N.items() for n in dict.fromkeys(re.sub(r".*@", "", p).strip("/ ") for p in v["tiktok_profiles"])]
    with cf.ThreadPoolExecutor(6) as ex:
        for job, (kind, name, got, err) in zip(jobs, ex.map(pull, jobs)):
            HEALTH[f"{kind} {name}"] = {"ok": bool(got), "items": len(got), **({} if got else {"error": err})}
            rows = [r for r in (row(d, kind == "tiktok") for d in got) if r and N[job[5]].get("min_seconds", lo) <= r["duration"] <= N[job[5]].get("max_seconds", hi) and (kind == "tiktok" or r["hours_old"] < 24 * N[job[5]].get("max_age_days", 9)) and r["views"] >= N[job[5]].get("min_views", 0) and fits(N[job[5]], name, r)]; print(f"{job[5]:10s}{kind:8s}{name}: {len(got)} videos, {len(rows)} fit" + (f"  PROBLEM: {err}" if err else ""), flush=True)
            for r in rows: pool.setdefault(r["id"], {**r, "niche": job[5]})
        check = sorted((r for r in pool.values() if r["platform"] == "YouTube"), key=lambda q: -q["score"])[:8]               # the list only says "3 days ago": get exact time and likes for the leaders
        for r, (got, _) in zip(check, ex.map(lambda r: ask(["--no-playlist", "https://www.youtube.com/watch?v=" + r["id"]], 45), check)):
            if got and (n := row(got[0], True)): r.update(n)
    if niche in ("wasted_meme", "couples_meme") and not topic and only is None:
        import reddit_scout
        for r in reddit_scout.posts(niche): pool[r["id"]] = {**r, "niche": niche}
    pool = sorted(pool.values(), key=lambda q: -q["score"]); keep = []
    for x in pool:                                                      # the same moment is often posted many times
        w = words(x["title"]); dup = next((k for k, kw in keep if abs(k["duration"] - x["duration"]) <= 1.5 and w and kw and len(w & kw) >= .5 * min(len(w), len(kw))), None)
        if dup: dup["also_posted"] = dup.get("also_posted", 0) + 1
        else: keep.append((x, w))
    keep = [k for k, _ in keep]; n = c.get("keep", 15); top = keep[:n]   # TikTok numbers are far bigger, so always keep the best 5 of each site as well
    for p in ("TikTok", "YouTube", "Reddit"): top += [k for k in [x for x in keep if x["platform"] == p][:5] if k not in top]
    (ROOT / "temp").mkdir(exist_ok=True); (ROOT / "temp/viral_all.json").write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8"); import trend_radar; (ROOT / "temp/viral_pool.json").write_text(json.dumps(trend_radar.keep_urgent(top), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(pool)} different videos of {lo}-{hi}s, {len(top)} saved ({time.time() - t0:.0f}s). '~' = date is approximate:")
    for i, k in enumerate(top, 1):
        if i <= show or i > n: print(f"{i:2d}. {'' if k['exact'] else '~'}{k['views_per_hour']:,.0f}/h  {k['views']:,} views  {k['likes'] if k['likes'] is not None else '?'} likes  {k['duration']:.0f}s  {k['hours_old'] / 24:.1f} days  {k['niche']}  {k['platform']}  {k['creator']}  {k['title'][:80]}  {k['url']}")
    return top

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(); ap.add_argument("--topic"); ap.add_argument("--limit", type=int, default=30); ap.add_argument("--show", type=int, default=15); ap.add_argument("--only", choices=["youtube", "tiktok"]); ap.add_argument("--niche", choices=["football", "streamers", "mixed", "wasted_meme", "couples_meme"], default="mixed"); a = ap.parse_args(); scout(a.topic, a.limit, a.only, a.show, a.niche)
