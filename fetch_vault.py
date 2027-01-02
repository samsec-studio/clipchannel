"""Fills the vault from this PC, where YouTube answers: finds the moments, downloads only the seconds needed, checks them and stores them for GitHub's daily render.
   python fetch_vault.py                         shows what each account still needs; downloads nothing
   python fetch_vault.py --yes                   fills every account for one day
   python fetch_vault.py --yes --days 3          for three days (the vault stays under 200 GB)
   python fetch_vault.py --yes --only lumacue    one account: doomroast, lumacue or nearr
   python fetch_vault.py --yes --stream URL URL      up to 12 places of each of these streams for Doomroast, the most replayed first, --most 10 stops after ten packages (only when the user asks: YouTube refuses GitHub)
   python fetch_vault.py --yes --force           again on the same day
   python fetch_vault.py --yes --youtube         GitHub, through the proxy (tools/tube_proxy.py): the streams and search lanes of "youtube_cloud" in the config
   python fetch_vault.py --yes --force --library       GitHub, every day: asks YouTube nothing; Telegram's scene packs and the shots in the vault only
Once a day is enough: after footage was stored, the date (WAT) is written to logs/last_fetch_date.txt and later runs stop at once.
tools/fetch_task.ps1 lets Windows start it by itself, unseen, when you log in or unlock the PC; it then writes to logs/fetch_vault.log.
What each account is made of (its "pillars") is in config/vault_sources.json. They take turns, so no account shows the same kind of clip every day;
the Reddit pillars are made on GitHub. Whole scenes are 14 to 58 seconds long, as long as their story needs (tools/scenes.py).
Nothing is posted from here. The footage belongs to other people, who can mute, block or strike a post."""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; LOGS = ROOT / "logs"; DONE, TRIED, BUSY = LOGS / "last_fetch_date.txt", LOGS / "last_try.txt", LOGS / "fetch.lock"
UNSEEN = sys.stdout is None                                                # started by Windows with pythonw.exe: there is no window to write to
WAIT = 2 * 3600                                                            # after a run that found nothing, unlocking the PC does not start the search again for this long

def today(): return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 3600))      # WAT = UTC + 1, all year

def not_now():
    """Why this run is not needed, or "". Looked at before anything heavy is loaded."""
    if DONE.exists() and DONE.read_text(encoding="utf-8").strip() == today(): return "Footage was already stored today. To fetch again: --force"
    if UNSEEN and TRIED.exists() and 0 <= time.time() - TRIED.stat().st_mtime < WAIT: return "tried a short time ago"
    return ""

if __name__ == "__main__" and "--yes" in sys.argv and "--force" not in sys.argv and "--stream" not in sys.argv and not_now():
    if not UNSEEN: print(not_now())
    sys.exit(0)

import argparse, http.client, json, os, re, socket, subprocess
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
if UNSEEN and __name__ == "__main__":
    LOGS.mkdir(exist_ok=True); sys.stdout = sys.stderr = open(LOGS / "fetch_vault.log", "w", encoding="utf-8", errors="replace", buffering=1)      # only the last run
    class Hidden(subprocess.Popen):                                        # FFmpeg and yt-dlp would each open a black window
        def __init__(s, *a, creationflags=0, **k): super().__init__(*a, creationflags=creationflags | getattr(subprocess, "CREATE_NO_WINDOW", 0), **k)
    subprocess.Popen = Hidden
import outcome, quality_gate, r2, together, tube_proxy, vault, weights
SLOW = (RuntimeError, OSError, subprocess.SubprocessError, http.client.HTTPException, ValueError, KeyError, SystemExit)
TAGS = {"channel_lumacue": "#kdrama #kdramaedit #edit #fyp", "channel_nearr": "#kdrama #couple #kdramaedit #fyp", "football": "#football #footballedits #aura #fyp", "sport": "#sports #aura #edit #fyp",
        "movie_action": "#movie #moviescenes #action #fyp", "skit": "#funny #comedy #skit #fyp", "romance": "#romance #love #lovestory #fyp", "cinema": "#cinema #moviescenes #aura #fyp", "anime": "#anime #animeedit #fyp"}

LIBRARY = False                                                            # --library: YouTube is not asked at all (it refuses GitHub's machines)
def shared(name): return name.startswith("library_used") and r2.ready()   # this PC and GitHub empty the same shelf
def memory(name):
    if shared(name): return r2.get_json(f"state/{name}.json") or []
    f = ROOT / f"state/{name}.json"; return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
def remember(name, vid):
    if shared(name): return r2.put_json(f"state/{name}.json", [*memory(name), vid][-400:])
    f = ROOT / f"state/{name}.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps([*memory(name), vid][-400:]), encoding="utf-8")

def words(plan):
    """(what kind of clip, title, caption for Instagram, whose footage) of a finished plan."""
    if plan.get("style") == "kdrama_velocity":
        t = plan.get("title") or "Wait for it"; who = plan.get("credit", ""); TAG = TAGS.get(plan.get("world_kind"), TAGS[plan["channel"]]); return "kdrama", t, "\n\n".join(x for x in (t.capitalize(), f"Footage collected by {who}" if who else "", TAG) if x), who
    if plan.get("style") == "cinema_landscape_90": t = plan.get("title") or "AURA"; who = plan.get("credit", ""); return "football_aura", t, "\n\n".join(x for x in (f"{t.title()} 🥶 Turn your phone 📱", f"Footage collected by {who}" if who else "", TAGS[plan.get("scene") or "football"]) if x), who
    if plan.get("scene"):
        t = plan.get("title") or "Wait for it"; who = plan.get("credit", ""); return "streamers" if plan["scene"] == "skit" else "scene", t, "\n\n".join(x for x in (t[:1].upper() + t[1:], f"Footage collected by {who}" if who else "", TAGS[plan["scene"]]) if x), who
    return "streamers", plan.get("title", ""), plan.get("description") or plan.get("title", ""), ""

def held(plan_file, video, post):
    """A finished edit joins the "Approve & Schedule All" batch. Its id, or None where that is not possible (on this PC)."""
    import notify
    plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); kind, title, caption, _ = words(plan)
    return notify.hold(video, post, {"title": title, "description": caption.split("\n\n", 1)[-1], "tags": [t.strip("#") for t in caption.split() if t.startswith("#")], "niche": kind, "channel": plan["channel"], "features": vault.features(video, {"kind": kind}, plan)})

SENT = []                                                                  # the packages this program stored
def send(plan_file):
    plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); kind, title, caption, credit = words(plan); key = vault.pack(plan_file, plan["channel"], caption, kind, title, credit); SENT.extend([key] if key else []); return key

def fed(most=4):
    """The newest videos of the football channels listed in config/vault_sources.json, from their public feeds. Only the most replayed stretch of one is ever used."""
    import re, urllib.request
    out = []
    for c in sources().get("football_youtube_channels", []):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://www.youtube.com/feeds/videos.xml?channel_id={c['channel_id'] if isinstance(c, dict) else c}", headers={"User-Agent": "clip-engine"}), timeout=30) as r: out += [{"id": v} for v in dict.fromkeys(re.findall(r"<yt:videoId>([\w-]{11})</yt:videoId>", r.read().decode("utf-8", "replace")))][:most]
        except OSError: continue
    return out

def sources(): f = ROOT / "config/vault_sources.json"; return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

def music(count=3):
    """A few new songs a day, new sound effects, their vibes, and all of it copied to the vault."""
    try: subprocess.run([sys.executable, str(ROOT / "sound_harvester.py"), "--count", str(count)], cwd=ROOT, timeout=2400)
    except (OSError, subprocess.TimeoutExpired) as x: print(f"  music: {type(x).__name__}")

def connected():
    try: socket.create_connection(("www.youtube.com", 443), 8).close(); return True
    except OSError: return False

def online(wait=1800):
    """Waits for the internet to come back, half an hour at most."""
    if tube_proxy.full(): print("  " + tube_proxy.ENOUGH, flush=True); return False
    end = time.time() + wait; told = False
    while not connected():
        if time.time() > end: return False
        if not told: print("  no internet: waiting for it to come back", flush=True); told = True
        time.sleep(20)
    return True

WHY = []                                                                   # why candidates were passed over, for the message when an account gets nothing
def no(why, channel, id_, title, stage):
    """A refusal for good, with its reason, into the private vault (tools/refused.py)."""
    import refused as diary
    if for_good(str(why)): diary.note(channel, id_, title, why, stage)
def skipped(why): WHY.append(str(why)[:140]); print("  skipped: " + str(why), flush=True)

def tried(make):
    """(plan, why not) of one video. A try that failed while the internet was gone is made again when it is back."""
    for _ in range(2):
        if not online(): return None, "could not be used: no internet"
        try: p, why = make()
        except quality_gate.TooPoor as x: return None, str(x)
        except SLOW as x: p, why = None, outcome.reason(x) or f"could not be used ({type(x).__name__}: {str(x)[:90]})"
        if p or connected(): break
    return p, why

def tag(plan_file, v):
    """Notes in the plan who put the footage up and which search found it, for the receipt and for what a tap on Reject teaches (tools/patterns.py)."""
    p = Path(plan_file); d = json.loads(p.read_text(encoding="utf-8")); d.update(source_channel=v.get("channel") or v.get("uploader") or d.get("credit") or "", source_query=v.get("query") or "", source_video=v.get("id") or ""); p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8"); return plan_file

def maker(v): return v.get("channel") or v.get("uploader")
def refused(v):
    """Your Reject taps: a video, or an uploader, that is not asked again."""
    import patterns
    why = patterns.blocked(v.get("channel") or v.get("uploader"), v.get("id"))
    if why: skipped(why)
    return why

def for_good(why):
    """Whether a video will be refused for the same reason next time (a logo, a low score), so that it is not downloaded again."""
    return not re.search(r"did not describe|not a bot|too many requests|data limit|proxy|could not be|no vision model|nobody|got no answer|it broke", why, re.I)

def pillars(channel): return [p for p in sources().get("pillars", {}).get(channel, []) if not p.get("off")]

def drama(channel, n, p=None):
    """Fast two-act K-drama edits. p: the pillar, which can bring its own shows, sounds and kind of edit ("world": lumacue is power and revenge, nearr is romance). Yields plan files."""
    import kdrama
    cfg = json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; made = 0; tries = 0; name = f"kdrama_used_{channel}"; p = p or {}; c = cfg["channels"][channel]; world = p.get("world", channel); most = sources().get("tries", 5) * 2
    cfg["channels"][channel] = {**c, **{k: p[k] for k in ("queries", "match", "moods") if k in p}, **({"shows": []} if "queries" in p else {}), **{k: [*c[k], *p[f"extra_{k}"]] for k in ("queries", "match") if f"extra_{k}" in p}}
    import patterns
    cfg["channels"][channel]["queries"] = patterns.fresh(cfg["channels"][channel]["queries"])
    for v in () if LIBRARY else weights.order(kdrama.found(cfg, channel), maker, text=lambda v: v.get("title")):
        if made >= n: return
        if v["id"] in memory(name) or refused(v): continue
        if tries >= most: break                                            # the next pillar gets its chance, after a look into the shot library
        tries += 1; q, why = tried(lambda: kdrama.plan(f"https://www.youtube.com/watch?v={v['id']}", cfg, channel, world=world))
        if not q and for_good(why): remember(name, v["id"])
        if not q: skipped(why); no(why, f"channel_{channel}", v["id"], v.get("title"), "drama"); continue
        remember(name, v["id"]); made += 1; yield tag(q, v)
    later = []                                                             # arcs nobody could look at just now: they stay for another day
    while made < n and world == channel and len(later) < 3:                                                        # YouTube gave nothing: an edit from single shots that wait in the vault
        q, why, pack = kdrama.from_library(cfg, channel, world, [*memory(f"library_used_{channel}"), *later])
        if pack and (q or for_good(why)): remember(f"library_used_{channel}", pack)
        elif pack: later.append(pack)
        if not q: print("  the shot library: " + why, flush=True)
        if pack and not q: no(why, f"channel_{channel}", pack, kdrama.LAST.get("title"), "shots")
        if not pack: return
        if q: made += 1; yield q

def shelve(channel):
    """The clean single shots of the packs and match clips this run downloaded go into the vault as well (tools/shot_slicer.py)."""
    import kdrama, shot_slicer
    while kdrama.FETCHED:
        p = kdrama.FETCHED.pop(0); files = [f for f in p["files"] if Path(f).exists()]
        try: files and shot_slicer.store(files, channel, p["vid"], p["title"], p["credit"], p["url"], p.get("kind", "kdrama"))
        except (*SLOW, r2.R2Error) as x: print(f"  single shots: {type(x).__name__}", flush=True)

def scene(channel, n, p):
    """Whole scenes of one pillar. Yields plan files."""
    import scenes
    made = tries = 0; name = f"scene_used_{channel}"
    import patterns
    for v in () if LIBRARY else weights.order(scenes.found({**p, "queries": patterns.fresh(p.get("queries"))}), maker, text=lambda v: v.get("title")):
        if made >= n or tries >= sources().get("tries", 5): break
        if v["id"] in memory(name) or refused(v): continue
        tries += 1; q, why = tried(lambda: scenes.plan(f"https://www.youtube.com/watch?v={v['id']}", p, channel))
        if q or for_good(why): remember(name, v["id"])
        if not q: skipped(why); no(why, channel, v["id"], v.get("title"), "scene"); continue
        made += 1; yield tag(q, v)
    if made < n and p.get("kind") == "movie_action": yield from packs(channel, n - made, p)

def packs(channel, n, p):
    """Film scenes with their own sound out of the stretches that telethon_harvester.py stored (raw/<channel>/packs/), the strongest first."""
    import scenes
    used = memory(f"library_used_packs_{channel}"); L = sorted((at, k) for k, _, at in r2.listing(f"raw/{channel}/packs/") if re.fullmatch(rf"raw/{channel}/packs/[\w-]{{4,40}}\.json", k) and Path(k).stem not in used)
    for k, info in weights.order(sorted([(k, r2.get_json(k) or {}) for _, k in L[:80]], key=lambda q: -(q[1].get("rate") or 0)), lambda q: q[1].get("from"), text=lambda q: q[1].get("title"))[:8]:
        vid = Path(k).stem; f = ROOT / f"temp/slices/pack_{vid}.mp4"; f.parent.mkdir(parents=True, exist_ok=True)
        r2.get(k[:-5] + ".mp4", f); info.get("facts") and quality_gate.note_source(f, info["facts"])
        try: q, why = scenes.plan_file(f, {**info, "id": vid}, p, channel)
        except SLOW as x: q, why = None, f"could not be used ({type(x).__name__})"
        finally: f.unlink(missing_ok=True)
        if q or for_good(why): remember(f"library_used_packs_{channel}", vid)      # when nobody could look, the scene stays for another day
        if not q: skipped(why); no(why, channel, vid, info.get("title"), "pack"); continue
        yield tag(q, {"channel": info.get("from"), "query": info.get("query"), "id": vid}); n -= 1
        if n <= 0: return

NOT_FOOTBALL = r"\bufc\b|\bmma\b|boxing|\bf1\b|formula|\bnba\b|basketball|pereira|mcgregor|khabib|jon jones|topuria|verstappen|hamilton|leclerc|senna|norris"
def aura(n, p=None):
    """One athlete as the full widescreen edit: football, or what the pillar names."""
    import auto_director as director; other = "queries" in (p or {})        # the pillar of the other sports has its own searches
    cfg = {**json.loads((ROOT / "config/sources.json").read_text(encoding="utf-8"))["football_aura"], **{k: v for k, v in (p or {}).items() if k in ("queries", "match", "never", "judge", "seconds", "max_seconds")}}; made = 0; import patterns; cfg["queries"] = patterns.fresh(cfg["queries"]); found, _ = ([], "") if LIBRARY else director.aura_found(cfg)
    for v in ([] if LIBRARY or "queries" in (p or {}) else fed()) + weights.order(found, maker, text=lambda v: v.get("title"))[:sources().get("tries", 5) * 2]:
        if made >= n: return
        if v["id"] in memory("football_aura_used") or refused(v): continue
        p, why = tried(lambda: director.aura_plan(f"https://www.youtube.com/watch?v={v['id']}", cfg))
        if p or for_good(why): remember("football_aura_used", v["id"])
        if not p: skipped(why); no(why, "channel_lumacue", v["id"], v.get("title"), "sport"); continue
        made += 1; yield tag(p, v)
    import landscape, shot_slicer
    for pack in shot_slicer.library("channel_lumacue", "sport") if made < n else ():      # YouTube gave nothing: single shots of one athlete that wait in the vault
        if pack["id"] in memory("library_used_sport") or bool(re.search(cfg["match"] if other else NOT_FOOTBALL, pack.get("title") or "", re.I)) != other: continue      # any footballer, not only the names of the searches
        p, why = tried(lambda: landscape.moment(files=shot_slicer.bring(pack), title=pack.get("title") or "", credit=pack.get("credit") or ""))
        if p or for_good(why): remember("library_used_sport", pack["id"])
        if not p: skipped(why); no(why, "channel_lumacue", pack["id"], pack.get("title"), "sport"); continue
        yield tag(p, {"channel": pack.get("from") or pack.get("credit"), "query": pack.get("query"), "id": pack["id"]}); return

STREAMS = {}
def good_stream(m):
    """Why a stream is not sharp or popular enough (tools/quality_gate.py), or "". Asked once for each stream."""
    import fastslice, quality_gate
    if m["video"] not in STREAMS:
        try: info = fastslice.info(m["url"]); STREAMS[m["video"]] = quality_gate.source(info, easy=True) or quality_gate.proof(info)
        except SLOW as x: return outcome.reason(x) or "YouTube did not describe it"
    return STREAMS[m["video"]]

def streamers(n):
    """The best single moments of the streamers' newest streams (no stream graphics over the picture, no mere talk: quality_gate.creator), chosen in the same way as in the tournament."""
    if LIBRARY: return
    import auto_director as director, promo, slices, time, viral_radar as radar, vod_miner, youtube_scheduler as yts
    cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); made = 0; h = yts.history()
    S = [s for s in radar.streams() if s["posted"] > time.time() - cfg["newest_days"] * 86400]; nth = {}
    for s in S: nth[s["who"]] = nth.get(s["who"], -1) + 1; s["nth"] = nth[s["who"]]
    S.sort(key=lambda s: s["nth"])                                         # everybody's newest first, so that one busy creator does not fill the list
    for m in weights.order(director.moments(S[:max(6, cfg["streams_to_check"] * 2)], "streamers", h.get("used", []), (), 3 * n), lambda m: m.get("who"), text=lambda m: f"{m.get('who')} {m.get('stream')}"):
        if made >= n: return
        vid = f"{m['video']}_{int(m['start'])}"
        if not online(): return
        weak = good_stream(m)
        if weak: skipped(weak); continue
        p = cut(m)
        if p: made += 1; yield p

def cut(m, after=45, files=None):
    """The plan of one moment of a stream, its footage downloaded and looked at, or None. files: [(file, offset)] that lie here already (Twitch clips)."""
    import auto_director as director, promo, slices, vod_miner, youtube_scheduler as yts
    vid = f"{m['video']}_{int(m['start'])}"; cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8"))
    a, b = max(0, m["start"] - 15), m["end"] + after
    import story_arc; a, b = min(a, max(0, m["start"] - story_arc.BACK)), m["end"] + (story_arc.ON if tube_proxy.on() else max(after, story_arc.ON))      # 60 to 90 s round the moment (user, 2027-01-01): what led up to it, the peak and the whole reaction; the file is deleted as soon as the cut is stored
    try: files = files or slices.fetch_all([(m["url"], a, b)], vod_miner.yt, easy=True); r = director.plan([m], files, "streamers", f"output/vault/{vid}.mp4", promo.badge("streamers"), 1)
    except (*SLOW, director.Unresolved) as x:
        skipped(outcome.reason(x) or str(x)[:120])
        if isinstance(x, director.Unresolved): no(str(x), "channel_doomroast", vid, m.get("who"), "stream")
        return None
    if not r: skipped("no complete story in this moment"); return None
    dull = quality_gate.creator([f for f, _ in files], {f: (max(0.0, m["start"] - o), m["end"] - o + 4) for f, o in files})
    if dull: skipped(dull); no(dull, "channel_doomroast", vid, m.get("who"), "stream"); return None
    plan, _, meta = r; plan["fps"] = cfg.get("fps", 60); plan.update(source_channel=m.get("who") or "", source_video=vid); plan.update(title=meta["title"], description=f"{meta['title']}\n\n{meta['description']}")
    p = ROOT / f"plans/auto_vaultplan_{vid}.json"; p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    h = yts.history(); h.setdefault("used", []).append({"video": m["video"], "start": m["start"], "end": m["end"], "made": f"vault_{vid}"}); yts.save(h); return p

MINED = ROOT / "state/stream_peaks.json"                                     # the places of a stream that were refused for good, so that a second run goes on with the others
def tired(why):
    """Has YouTube had enough of this machine? Then every further question makes it last longer: stop, and start again by hand after an hour or more."""
    if tube_proxy.ENOUGH in str(why): return True
    if not re.search(r"not a bot|too many requests", str(why), re.I): return False
    print("YouTube wants a pause: stopped here. The same command goes on later.", flush=True); return True

def by_words(M):
    """The places of a stream in the order they are worth fetching: what the captions promise first. Only the order; every check stays as it is. Without an answer they stay as they were."""
    import auto_director as director, routing
    if len(M) < 3: return M
    got = director.llm("Moments of IRL livestreams, in the words of the automatic captions (they make mistakes). An account wants: " + routing.NICHE["channel_doomroast"] + ".\nFor each one say from 0 to 10 how likely its picture shows something that HAPPENS (a prank, a chase, a fall, a fight, a shock, a stunt, a joke with a punchline) and not only talk, walking, music or greetings.\n\n"
                       + "\n".join(f"{i} {' '.join(str(m.get('text') or '').split())[:420]}" for i, m in enumerate(M)) + "\n\nReply as JSON: {\"rates\": {\"0\": 5}}"); R = got.get("rates") if isinstance(got, dict) else None
    def rate(i):
        try: return float(R[str(i)])
        except (TypeError, KeyError, ValueError): return 0.0
    return [M[i] for i in sorted(range(len(M)), key=lambda i: -rate(i))] if isinstance(R, dict) else M

def streams(urls, yes, most=99, share=1.0, only=None, who=None):
    """who: (name, full name) of the streamer where the user said it, else the channel is asked. only: the places ("video_second") that are wanted, no others. Up to twelve places of each stream that was picked by hand (user, 2027-01-01), through the same story, graphics and quality checks as every other clip. Packages stored."""
    import fastslice, vod_miner, youtube_scheduler as yts
    kept = 0; L = []; seen = json.loads(MINED.read_text(encoding="utf-8")) if MINED.exists() else {}; parts = ROOT / "temp/slices"
    for url in urls:
        if not online(): break
        try: M, how = vod_miner.stream(url, used=yts.history().get("used", []))
        except SLOW as x:
            skipped(outcome.reason(x) or str(x)[:140])
            if tired(WHY[-1]): return 1
            continue
        for m in M if who else (): m["who"], m["full"] = who
        M = [m for m in M if f"{m['video']}_{int(m['start'])}" not in seen and (only is None or f"{m['video']}_{int(m['start'])}" in only)]; print(f"{vod_miner.video_id(url)}: {len(M)} places, chosen by: {how}", flush=True)
        for m in M: print(f"  {vod_miner.hms(m['start'])}-{vod_miner.hms(m['end'])}  {m['score']:.2f}", flush=True)
        if M: L.append(M)
    def one(m):
        """(the plan or None, what was said against it, is this the end)."""
        vid = f"{m['video']}_{int(m['start'])}"; print(f"{vid}:", flush=True); before = len(WHY)
        if tube_proxy.full(share, 10e6) or not online(): return None, [], True
        if m["video"] not in STREAMS:                                      # picked by the user: no proof of popularity is asked, only a sharp picture
            try: STREAMS[m["video"]] = quality_gate.source(fastslice.info(m["url"]), easy=True)
            except SLOW as x: skipped(outcome.reason(x) or "YouTube did not describe it"); return None, [], tired(WHY[-1])
        if STREAMS[m["video"]]: skipped(STREAMS[m["video"]]); return None, [], False
        p = None
        try:
            p = cut(m, 28); mark = quality_gate.corners({ROOT / q["source"] for q in json.loads(p.read_text(encoding="utf-8"))["segments"]}) if p else False      # no logo in any corner (user, 2027-01-01)
            if mark is None: skipped("nobody could look for a logo"); return None, [], False
            if mark: skipped("a logo or name in a corner of the picture"); p = None
        except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160]); p = None
        except Exception as x: skipped(outcome.where(x)); p = None          # one clip that breaks something never ends the harvest
        new = WHY[before:]; return p, new, bool(new and tired(new[-1]))
    wait = by_words([M[i] for i in range(vod_miner.PEAKS) for M in L if i < len(M)]) if yes else []      # the strongest of every stream first, those that promise the most before the others
    while wait and kept < most:
        now_, wait = wait[:together.SIZE], wait[together.SIZE:]; had = set(parts.glob("*")) if parts.exists() else set(); enough = False
        for m, r in zip(now_, together.first([lambda m=m: one(m) for m in now_])):      # the vision model is asked about all of them in one request
            if kept >= most: break
            p, new, enough = together.value(r, lambda: one(m)); vid = f"{m['video']}_{int(m['start'])}"
            try:
                if p and send(p): kept += 1; print(f"  stored ({kept})", flush=True)
            except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
            except Exception as x: skipped(outcome.where(x))
            if enough: break
            if new and connected() and for_good(new[-1]): seen[vid] = new[-1]; MINED.write_text(json.dumps(seen, indent=1), encoding="utf-8")
        for f in (set(parts.glob("*")) if parts.exists() else set()) - had:
            try: f.unlink(missing_ok=True)
            except OSError: pass
        if enough: break
    global TAKEN, PLACES
    TAKEN, PLACES = kept, sum(map(len, L)); print(f"{kept} packages added." if yes else "Run again with --yes to fetch them."); return 0

TAKEN = PLACES = 0                                                         # of the last call of streams(): packages stored, places that were still to be looked at
DIARY = re.compile(r"^(?:history|stream_peaks|stream_taken|pillar_turns|music_used|characters|landscape_used|football_aura_used|kdrama_used_\w+|scene_used_\w+)\.json$")
def diary(save=False):
    """What GitHub's YouTube job remembers from one run to the next (which places, videos and songs were used) lies in the private vault, because the machine is thrown away."""
    D = ROOT / "state"; D.mkdir(exist_ok=True)
    if save: r2.put_json("state/youtube_diary.json", {f.name: json.loads(f.read_text(encoding="utf-8")) for f in D.glob("*.json") if DIARY.match(f.name)}); return
    for n, v in (r2.get_json("state/youtube_diary.json") or {}).items():
        if DIARY.match(n): (D / n).write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")

AGAIN = "state/stream_redo.json"                                              # in the vault: places ("video_second") that are fetched and cut once more, for example because their clip was only a fragment
def redo():
    """The places on that list, before all others. Each stays there until it was stored or refused for good. How many are left."""
    want = set(r2.get_json(AGAIN) or [])
    if not want: print("youtube: nothing to make again"); return 0
    import youtube_scheduler as yts
    name = lambda u: f"{u['video']}_{int(u['start'])}"; h = yts.history(); h["used"] = [u for u in h.get("used", []) if name(u) not in want]; yts.save(h)
    if MINED.exists(): MINED.write_text(json.dumps({k: v for k, v in json.loads(MINED.read_text(encoding="utf-8")).items() if k not in want}, indent=1), encoding="utf-8")
    WHY.clear()
    try: streams([f"https://www.youtube.com/watch?v={v}" for v in sorted({w[:11] for w in want})], True, only=want)
    except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
    except Exception as x: skipped(outcome.where(x))
    stored_ = {name(u) for u in yts.history().get("used", [])}; no_ = json.loads(MINED.read_text(encoding="utf-8")) if MINED.exists() else {}; left = sorted(w for w in want if w not in stored_ and w not in no_); r2.put_json(AGAIN, left); diary(save=True)
    print(f"youtube: {len(want)} places to make again, {TAKEN} stored, {len(left)} left" + told()); return len(left)

def youtube(again=False):
    """The cloud's own YouTube harvest (user, 2027-01-01): short slices of the long streams the user picked, for Doomroast, and the search lanes of "lanes" in the config (none since the same day: Lumacue and NEARR live on Telegram, Mega and Google Drive, which cost nothing). Lines that start with "youtube:" hold numbers only."""
    if not tube_proxy.on(): print("youtube: the free tunnel does not stand, so nothing is asked"); return 0
    import auto_director as director
    if not director.awake(): print("youtube: " + director.ASLEEP); return 0
    cfg = sources()["youtube_cloud"]; diary(); redo()
    if again: return 0
    book = ROOT / "state/stream_taken.json"; taken = json.loads(book.read_text(encoding="utf-8")) if book.exists() else {}; total = 0
    for g in cfg["streams"]:
        mine = taken.setdefault(g["name"], {"stored": 0, "done": False}); left = min(cfg["a_run"], g["most"] - mine["stored"])
        if mine["done"] or left <= 0: print(f"youtube: {g['name']}: finished, {mine['stored']} stored"); continue
        rest = sum(not (taken.get(q["name"]) or {}).get("done") for q in cfg["streams"][cfg["streams"].index(g):]); share = min(1.0, (tube_proxy.spent() + tube_proxy.left() / max(1, rest)) / max(1, tube_proxy.limit()))      # every stream gets its part of what is left today
        if tube_proxy.full(1.0, 40e6): print(f"youtube: {g['name']}: waits for the next day"); continue      # its details alone cost a good 10 MB
        global TAKEN, PLACES
        TAKEN = PLACES = 0; WHY.clear(); bad = 1
        try: bad = streams(g["urls"], True, left, share)
        except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
        except Exception as x: skipped(outcome.where(x))
        mine["stored"] += TAKEN; total += TAKEN; mine["done"] = not bad and PLACES == 0 and not WHY; book.write_text(json.dumps(taken), encoding="utf-8"); diary(save=True)
        print(f"youtube: {g['name']}: {PLACES} places, {TAKEN} stored now, {mine['stored']} of {g['most']} in all" + told())
    for c in cfg["lanes"]:
        need = max(0, vault.keep(c) * 2 - len(vault.waiting(c))); kept = 0; WHY.clear()
        if need and not tube_proxy.full():
            try:
                for p in jobs(c, need):
                    try:
                        if send(p): kept += 1; stored(p)
                    except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
                    except Exception as x: skipped(outcome.where(x))
                    if tube_proxy.full(): break
                shelve(c)
            except (*SLOW, r2.R2Error) as x: skipped(f"stopped early: {type(x).__name__}")
            except Exception as x: skipped(outcome.where(x))
            diary(save=True)
        total += kept; print(f"youtube: {c.removeprefix('channel_')}: {need} needed, {kept} stored" + told())
    print(f"youtube: {total} stored, {tube_proxy.report()}"); return 0
CLIPPED = "state/twitch_seen.json"                                           # in the vault: clips that were stored or refused for good
def clips():
    """The most watched clips of the last 24 hours, then of this week, of the streamers in "twitch_clips" (config), and the Twitch clips that the public Telegram channels named there posted last (LivestreamFail is a copy of r/LivestreamFail): [moment], the most watched of every streamer first. Details only. Twitch answers GitHub directly, without a login and without the paid proxy (user, 2027-01-01)."""
    import common, html, urllib.request
    cfg = sources()["twitch_clips"]; by = {}; short, long = cfg.get("seconds", [14, 62]); seen = set(r2.get_json(CLIPPED) or [])
    def add(d, who="", full=""):
        vid = "t" + str(d.get("id") or "").zfill(10); who = who or d.get("channel") or ""; url = str(d.get("webpage_url") or d.get("url") or "")
        if not re.fullmatch(r"t\d{10}", vid) or not who or vid in seen or not re.match(r"https://(?:www\.twitch\.tv/\w+/clip|clips\.twitch\.tv)/[\w-]+$", url) or not short <= (d.get("duration") or 0) <= long or (d.get("age_limit") or 0) >= 18 or quality_gate.proof(d): return
        if any(m["video"] == vid for L in by.values() for m in L): return
        by.setdefault(who.lower(), []).append({"video": vid, "who": who, "full": full or who, "stream": str(d.get("title") or "")[:140], "posted": d.get("timestamp") or 0, "url": url, "start": 0, "end": float(d["duration"]), "score": quality_gate.views_a_day(d), "text": str(d.get("title") or "")[:140], "why": "clip"})
    def ask(*a):
        out = common.ytdlp("--no-warnings", *a, timeout=90, cookies=False)[1]
        return [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    for s in cfg["streamers"]:
        if s.get("off") or not re.fullmatch(r"\w{2,25}", s["login"]): continue
        for span in ("24hr", "7d"):
            for d in ask("--flat-playlist", "--playlist-end", "20", "-j", f"https://www.twitch.tv/{s['login']}/clips?filter=clips&range={span}"): add(d, s["name"], s.get("full") or s["name"])
    links = []
    for n in cfg.get("telegram", []):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://t.me/s/{n}", headers={"User-Agent": "clip-engine"}), timeout=30) as r: links += re.findall(r"https://(?:www\.twitch\.tv/\w+/clip|clips\.twitch\.tv)/[\w-]+", html.unescape(r.read(4_000_000).decode("utf-8", "replace")))
        except OSError: continue
    for u in list(dict.fromkeys(links))[-12:]:
        for d in ask("-j", u): add(d)
    L = [sorted(v, key=lambda m: -m["score"]) for v in by.values()]; L.sort(key=lambda v: -v[0]["score"]); return [v[i] for i in range(20) for v in L if i < len(v)]

LEFT = []
def one_clip(url, name=None):
    """The moment of one Twitch clip the user sent (tools/drops.py): no views are asked of it, every other check stays."""
    import common
    _, o, _ = common.ytdlp("-J", "--no-warnings", url, timeout=90, cookies=False); d = json.loads(o); who = d.get("channel") or d.get("uploader") or d.get("creator") or "?"; t = str(d.get("title") or "")[:140]
    return {"video": "t" + str(d["id"]).zfill(10), "who": (name or (who,))[0], "full": (name or (who,))[-1], "stream": t, "posted": d.get("timestamp") or 0, "url": url, "start": 0, "end": float(d["duration"]), "score": 1, "text": t, "why": "sent by the user"}
def twitch(sent=None):
    """Whole Twitch clips for Doomroast through the same story, graphics, logo and quality checks as every stream moment, at their own 1080 lines. Lines that start with "twitch:" hold numbers only."""
    import common, slices, time
    import auto_director as director
    if not director.awake(): print("twitch: " + director.ASLEEP); return 0
    cfg = sources()["twitch_clips"]; c = "channel_doomroast"; have = len(vault.waiting(c)); room = len(sent) if sent else min(cfg["a_run"], cfg["most"] - have); parts = ROOT / "temp/slices"; parts.mkdir(parents=True, exist_ok=True)
    if room <= 0: print(f"twitch: {have} packages wait already, enough"); return 0
    M = sent or clips(); kept = looked = 0; each = {}; seen = r2.get_json(CLIPPED) or []; end = time.time() + 60 * float(os.environ.get("TWITCH_MINUTES") or 60); WHY.clear(); print(f"twitch: {len(M)} clips of {len({m['who'] for m in M})} streamers fit")
    file = lambda m: parts / f"{m['video']}_0_{int(m['end'])}.mp4"
    def one(m):
        """(the plan or None, what was said against it)."""
        before = len(WHY); f = file(m); p = None
        try:
            f.exists() or common.ytdlp("--no-warnings", "-f", "1080/720", "-o", str(f), m["url"], timeout=180, cookies=False)      # by name: the upright copies Twitch makes itself are cropped
            if not f.exists(): skipped("the video could not be downloaded"); return None, []
            slices.words(f); p = cut(m, files=[(f, 0.0)]); mark = quality_gate.corners([f]) if p else False
            if mark is None: skipped("nobody could look for a logo"); return None, []
            if mark: skipped("a logo or name in a corner of the picture"); p = None
        except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160]); p = None
        except Exception as x: skipped(outcome.where(x)); p = None          # one clip that breaks something never ends the harvest
        return p, WHY[before:]
    while M and kept < room and looked < cfg["looks"] and time.time() < end:
        now_ = []
        while M and len(now_) < min(together.SIZE, cfg["looks"] - looked):
            m = M.pop(0)
            if each.get(m["who"], 0) + sum(q["who"] == m["who"] for q in now_) < cfg["each"] and not refused({"channel": m["who"], "id": m["video"]}): now_.append(m)
            elif each.get(m["who"], 0) < cfg["each"] and not refused({"channel": m["who"], "id": m["video"]}): LEFT.append(m)      # its turn comes with the next group
        M, LEFT[:] = [*LEFT, *M], []
        if not now_: break
        for m, r in zip(now_, together.first([lambda m=m: one(m) for m in now_])):      # the vision model is asked about all of them in one request
            try:
                if kept >= room or time.time() > end: continue
                looked += 1; p, new = together.value(r, lambda: one(m))
                if p and send(p): kept += 1; each[m["who"]] = each.get(m["who"], 0) + 1; seen.append(m["video"])
                if new and for_good(new[-1]) and m["video"] not in seen: seen.append(m["video"])
            except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
            except Exception as x: skipped(outcome.where(x))
            finally: file(m).unlink(missing_ok=True)
        r2.put_json(CLIPPED, seen[-3000:])
    global TAKEN
    TAKEN = kept; print(f"twitch: {looked} looked at, {kept} stored" + told()); return 0
def told():
    """Why things were passed over, as general words that may stand in a public log."""
    n = {}
    for w in WHY: k = outcome.public(w); n[k] = n.get(k, 0) + 1
    return "".join(f"; {v}x {k}" for k, v in sorted(n.items(), key=lambda q: -q[1])[:6])

def make(channel, p, n):
    """Up to n plans of one pillar."""
    kind = p["engine"]; short = channel.removeprefix("channel_")
    if kind == "streamers": yield from streamers(n)
    elif kind == "scene": yield from scene(channel, n, p)
    elif kind == "velocity": yield from drama(short, n, p)
    elif kind == "football": yield from aura(n, p)

def in_turn(channel):
    """The account's pillars for this PC, the one used longest ago first."""
    f = ROOT / "state/pillar_turns.json"; last = (json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).get(channel, {})
    return sorted((p for p in pillars(channel) if p["engine"] != "reddit"), key=lambda p: last.get(p["name"], 0))

def took(channel, name):
    f = ROOT / "state/pillar_turns.json"; D = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    D.setdefault(channel, {})[name] = time.time(); f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(D, indent=1), encoding="utf-8")

ENGINES = {"kdrama_velocity": "velocity", "cinema_landscape_90": "football", "action_cinema": "scene", "cinematic_drama": "scene", "streamer_hype": "streamers"}
def twin(channel, slot):
    """The pillar that makes a winner's kind of video, or None."""
    P = [p for p in pillars(channel) if p["engine"] == ENGINES.get(slot.get("preset")) and (slot.get("preset") != "action_cinema" or p.get("kind") == "movie_action")]
    return next((p for p in P if slot.get("search_query") in p.get("queries", [])), P[0] if P else None)

def clones(channel, n):
    """Plans for the open clone slots of winners (tools/analytics_loop.py): the same source, song, look and kind of line with other scenes. A slot is used up only by a video that really is that recipe; at least one video in five stays a new test."""
    share = weights.rules().get("clones", {}).get("share", .8); room = max(1, int(n * share)) if n else 0
    for slot in [s for s in weights.slots(channel) for _ in range(s["left"])][:room]:
        p = twin(channel, slot)
        if not p: continue
        print("  one more like a winner", flush=True); weights.at(channel, slot); weights.change(slot["id"], tries=1); q = next(make(channel, p, 1), None); weights.at(channel)
        if q is None: continue
        d = json.loads(Path(q).read_text(encoding="utf-8"))
        if weights.same(slot, d): d["clone_of"] = slot["id"]; Path(q).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        yield q

def stored(plan_file):
    """A clone lies in the vault: its slot has one less to do."""
    number_ = json.loads(Path(plan_file).read_text(encoding="utf-8")).get("clone_of")
    if number_: weights.change(number_, left=-1)

def jobs(channel, n):
    """n plans: first the clones of winners, then one from each pillar in turn. A pillar that finds nothing makes room for the next one."""
    got = 0; weights.at(channel)
    for q in clones(channel, n): got += 1; yield q
    P = in_turn(channel)
    while P and got < n:
        for p in list(P):
            if got >= n: return
            print(f"  looking for: {p['name']}", flush=True); q = next(make(channel, p, 1), None)
            if q is None: P.remove(p); continue
            took(channel, p["name"]); got += 1; yield q

def alone():
    """The open lock file, or None while another run is busy. Windows lets go of it when the program ends, however it ends."""
    LOGS.mkdir(exist_ok=True); f = open(BUSY, "a+")
    if os.name != "nt": return f
    import msvcrt
    try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); return f
    except OSError: f.close(); return None

def telegram():
    """Public Telegram channels with scene packs; does nothing without its three keys, and only when the last look is long ago (telethon_harvester.REST), for this PC and GitHub together."""
    import telethon_harvester
    try: telethon_harvester.run()
    except (*SLOW, r2.R2Error) as x: print(f"  telegram: {type(x).__name__}", flush=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); ap.add_argument("--redo", action="store_true", help="with --youtube: only the places of state/stream_redo.json"); ap.add_argument("--days", type=int, default=1); ap.add_argument("--only", choices=["doomroast", "lumacue", "nearr"]); ap.add_argument("--force", action="store_true", help="also when it already ran today"); ap.add_argument("--library", action="store_true", help="only Telegram and what lies in the vault; YouTube is not asked"); ap.add_argument("--youtube", action="store_true", help="GitHub only: the harvest through the proxy"); ap.add_argument("--twitch", action="store_true", help="GitHub only: the week's most watched Twitch clips for Doomroast, without the proxy"); ap.add_argument("--stream", nargs="+", metavar="URL", help="up to 12 places of each of these streams, for Doomroast"); ap.add_argument("--most", type=int, default=99, help="with --stream: stop after so many packages"); a = ap.parse_args()
    global LIBRARY
    LIBRARY = a.library
    if os.environ.get("GITHUB_ACTIONS"): import visual_director; visual_director.LOOKS = 1      # looking for footage asks once; the finished video is looked at three times (user, 2027-01-01)
    if not r2.ready(): sys.exit("The vault is not set up yet. Missing in .env: " + ", ".join(r2.missing()) + "\nThe steps are in CLOUDFLARE_SETUP.md.")
    if a.youtube:
        if not a.yes: sys.exit("Add --yes: this one downloads.")
        return youtube(a.redo)
    if a.twitch:
        if not a.yes: sys.exit("Add --yes: this one downloads.")
        return twitch()
    if a.stream:
        lock = alone()
        if not lock: print("Another fetch is running already."); return 0
        return streams(a.stream, a.yes, a.most)
    import auto_director as brain
    if a.yes and not brain.awake(): print("0 packages added."); print(brain.ASLEEP); return 0
    if a.yes:
        lock = alone()                                                     # held until this program ends
        if not lock: print("Another fetch is running already."); return 0
        TRIED.write_text(today(), encoding="utf-8")
    if a.yes and LIBRARY: import reference_learner; reference_learner.sync(); telegram()                                       # first, so that today's packs become today's clips
    if a.yes and not LIBRARY:
        import reference_learner
        reference_learner.sync()
        try: reference_learner.work(links=True)                            # links you sent to the bot with /learn
        except (*SLOW, r2.R2Error) as x: print(f"  references: {type(x).__name__}")
        music()
    kept = short = 0
    for c in vault.CHANNELS:
        if a.only and c != f"channel_{a.only}": continue
        have = len(vault.waiting(c)); need = max(0, vault.keep(c) * max(1, min(7, a.days)) - have); print(f"{c}: {have} waiting, {need} needed", flush=True)
        if not a.yes: continue
        short += need
        if need: online()                                                  # the search itself needs it too
        before = kept; WHY.clear(); parts = ROOT / "temp/slices"; had = set(parts.glob("*")) if parts.exists() else set()
        for p in jobs(c, need) if need else ():
            try:
                if send(p): kept += 1; stored(p)
            except (*SLOW, r2.R2Error) as x: skipped(str(x)[:160])
        shelve(c)
        for f in set(parts.glob("*")) - had:                               # only what this run downloaded; the vault has its own copy
            try: f.unlink(missing_ok=True)
            except OSError: pass                                           # another program is using it: it stays
        if need and kept == before:
            print("  nothing good enough was found this time"); import notify
            if not have and notify.ready(): notify.message(outcome.report(vault.handle(c), WHY))      # no simpler video instead: the owner hears of it
    if a.yes and not LIBRARY: telegram()
    if a.yes and not a.only and not LIBRARY and online():
        import landscape; weights.at("channel_lumacue")
        try: landscape.prepare()                                           # Saturday's widescreen edit, when none is waiting
        except (*SLOW, r2.R2Error) as x: print(f"  weekly masterpiece: {type(x).__name__}")
    if a.yes and not a.only and (kept or not short): DONE.write_text(today(), encoding="utf-8")      # something was stored, or nothing was needed
    print(f"{kept} packages added." if a.yes else "Run again with --yes to fetch them."); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try: sys.exit(main())
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
