"""Six different moments are rendered and measured; only the best two go on.
   python render_tournament.py render --niche streamers --slot 0     one candidate -> output/tournament/streamers_0.mp4 + .json
   python render_tournament.py pick --keep 2                          ranks every .json there and delivers the winners
   python render_tournament.py all --niche streamers                  all six one after another on this PC (slow)
   python render_tournament.py all --niche football --review          the same, but the winners only go to Telegram: never posted, never queued
   python render_tournament.py chaos --keep 2                         Reddit fails, chaos and instant karma for Doomroast, to Telegram with Approve and Reject; the creator's name and link stand in every caption
The score is about picture and sound: the quality check, sharpness, movement, cuts on the beat, loudness. It cannot tell which moment is funnier."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, outcome, outlier_multiplier, vault_scheduler, youtube_scheduler as yts
DIR, COUNT, CI = ROOT / "output/tournament", 6, bool(os.environ.get("GITHUB_ACTIONS"))

def motion(f):
    """How much the amount of movement changes over the clip (0 = the same all the way)."""
    import numpy as np
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-an", "-vf", "fps=8,scale=90:160,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    F = np.frombuffer(b[:len(b) // 14400 * 14400], np.uint8).reshape(-1, 14400).astype(np.int16)
    return float(np.abs(np.diff(F, axis=0)).mean(1).std()) if len(F) > 2 else 0.0

def beat_sync(cuts, beats):
    """Share of cuts within 0.1 s of a beat, or None when there is nothing to compare."""
    return sum(min(abs(c - b) for b in beats) <= .1 for c in cuts) / len(cuts) if cuts and beats else None

def score(report, moved, sync, sharp_warn):
    value = lambda name: next((c["value"] for c in report["checks"] if c["check"] == name), None)
    sharp = float(value("sharpness (Laplacian)") or 0); lufs = str(value("loudness") or "-20").split()[0]; lufs = float(lufs) if lufs != "None" else -20
    return round(report["score"] + 10 * min(sharp / (2 * sharp_warn), 1) + 10 * min(moved / 8, 1) + 10 * (sync or 0) - 5 * min(abs(lufs + 14), 4), 1)

def skip(name, why):
    """Leaves the reason beside the candidates, so that pick() can send it."""
    DIR.mkdir(parents=True, exist_ok=True); (DIR / f"{name}.status").write_text(why, encoding="utf-8"); print(f"{name}: SKIPPED, {why}"); outcome.note(f"{name}: {why}")

def render(niche, slot):
    import auto_director as director, branding, promo, qa_check, slices, viral_radar as radar, vod_miner
    DIR.mkdir(parents=True, exist_ok=True); cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); h = yts.history(); name = f"{niche}_{slot}"
    for old in DIR.glob(f"{name}.*"): old.unlink()                      # this slot's last result
    heard = None
    try:                                                              # a stream YouTube will not hand over is a skip, not a broken build
      with outcome.listen() as heard:
        S = [s for s in radar.streams() if s["posted"] > time.time() - cfg["newest_days"] * 86400]; follow = outlier_multiplier.pending(h)
        if follow and follow["niche"] == niche and follow.get("who"): S = [s for s in S if s["who"] == follow["who"]] or S
        ms = director.moments(S[:cfg["streams_to_check"] * 2], niche, h.get("used", []), set(follow["words"] if follow else ()), COUNT)      # every slot sees the same list
      if slot >= len(ms): skip(name, outcome.reason(heard.text()) or f"only {len(ms)} new moments in the newest streams"); return
      with outcome.listen() as heard:
        m = ms[slot]; extra = 45                                   # room for the last line, and for the outcome of a scam or a giveaway
        files = slices.fetch_all([(m["url"], max(0, m["start"] - 15), m["end"] + extra)], vod_miner.yt, easy=niche != "football"); out = DIR / f"{name}.mp4"
        r = director.plan([m], files, niche, str(out), promo.badge(niche), 1)
    except director.Unresolved as x: skip(name, str(x)); return
    except (SystemExit, RuntimeError, OSError, subprocess.CalledProcessError) as x: skip(name, outcome.reason(f"{x}\n{heard.text() if heard else ''}") or f"the stream was not available ({type(x).__name__})"); return
    if not r: skip(name, "no complete story in this moment"); return
    import quality_gate
    dull = quality_gate.creator([f for f, _ in files], {f: (max(0.0, m["start"] - o), m["end"] - o + 4) for f, o in files})
    if dull: skip(name, dull); return
    plan, used, meta = r; plan["fps"] = cfg.get("fps", 60); p = ROOT / f"plans/auto_tournament_{name}.json"; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    c = subprocess.run([sys.executable, "tools/make_clip.py", str(p), "--no-qa"], cwd=ROOT, capture_output=CI)
    for f, _ in files: Path(f).unlink(missing_ok=True)
    if c.returncode or not out.exists(): skip(name, "the render failed"); sys.exit(f"{name}: the render failed (exit {c.returncode})")
    import vision_critic
    seen = vision_critic.gate(p, out); report = qa_check.check(out, quiet=True); side = ROOT / f"work/{out.stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}
    import vault
    moved, sync = motion(out), beat_sync(q.get("cuts"), q.get("beats"))
    import visual_director                                             # the finished clip, as a viewer gets it
    eye = visual_director.judge(out, words_in(plan), "stream", title=meta["title"])
    if eye: print(f"{name}: seen {eye['score']}/100, the middle of {eye['scores']}" + (f" ({eye['why']})" if eye["why"] else ""))
    why = [] if eye and eye["passed"] else [visual_director.verdict(eye) if eye else "no vision model answered, so nobody could look at it"]
    why += qa_check.failed(report)
    why += seen["problems"][:2]
    if yts.length(out) > yts.MAX_SECONDS + .05: why.append(f"longer than {yts.MAX_SECONDS} seconds")
    good = report["passed"] and seen["passed"] and yts.length(out) <= yts.MAX_SECONDS + .5 and bool(eye and eye["passed"]); channel = os.environ.get("CHANNEL") or "channel_doomroast"; import hook_lab
    words = hook_lab.add(out, {"title": meta["title"], "channel": channel, "kind": niche}) if good else {}      # here, because the job that picks the winner has no picture tools
    out.with_suffix(".json").write_text(json.dumps({"name": name, "words": {k: words[k] for k in ("youtube_title", "instagram", "tiktok", "comment", "series") if words.get(k)}, "niche": niche, "score": score(report, moved, sync, qa_check.SHARP_WARN), "passed": good, "why": why, "vision": eye["score"] if eye else None, "beat_sync": sync, "motion": round(moved, 2),
        "moment": {"video": m["video"], "start": m["start"], "end": m["end"]}, "who": director.names(used), "title": meta["title"], "description": meta["description"], "tags": meta["tags"], "features": vault.features(out, {"kind": niche}, plan)}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: rendered and measured")

def words_in(plan):
    """What is said in the parts a plan uses, for the vision judge."""
    out = []
    for s in plan["segments"]:
        f = ROOT / f"work/{Path(s.get('source') or plan.get('source', '')).stem}.json"; off = s.get("offset", 0)
        if f.exists(): out += [w["w"] for g in json.loads(f.read_text(encoding="utf-8"))["segments"] for w in g["words"] if s["start"] - off <= w["s"] <= s["end"] - off + 3]
    return " ".join(out)

def rank(rows):
    """Passing the quality check comes first, then the score."""
    return sorted(rows, key=lambda r: (r["passed"], r["score"]), reverse=True)

def nothing(rows, niche=""):
    """No winner: tell the owner what happened to every candidate."""
    import instagram_publisher as insta
    skipped = [f.read_text(encoding="utf-8") for f in sorted(DIR.glob(f"{niche}*.status"))] if DIR.exists() else []; channel = os.environ.get("CHANNEL") or (insta.channel_for(niche or rows[0]["niche"]) if niche or rows else "")
    reasons = [" + ".join(r.get("why") or ["failed the check"]) for r in rows] + skipped
    text = outcome.report(insta.channels().get(channel, {}).get("handle", "Tournament"), reasons, max(0, COUNT - len(reasons))); print(f"no winner among {len(reasons)} candidates" if CI else text)
    if notify.ready(): notify.message(text)

def pick(keep, niche="", review=False):
    """niche: only that channel's candidates (on this PC both can lie in the folder). review: to Telegram only, not queued and not posted.
    On GitHub a winner is held for your tap instead of queued, except when the run was started with "upload" ticked."""
    import instagram_publisher as insta
    rows = rank([json.loads(f.read_text(encoding="utf-8")) for f in DIR.glob(f"{niche}*.json")]) if DIR.exists() else []
    if not any(r["passed"] for r in rows): nothing(rows, niche)
    if not rows: print("SKIPPED: no candidates to choose from today."); return
    for i, r in enumerate(rows): print(f"{i + 1}. {r['name']}: score {r['score']}" + ("" if r["passed"] else " (failed the check)") + ("  <- winner" if i < keep and r["passed"] else ""))
    h = yts.history(); win = ROOT / "output/winners"; win.mkdir(parents=True, exist_ok=True)
    won = [r for r in rows[:keep] if r["passed"]]
    for r in won:
        f = win / winner_name(r); shutil.copyfile(DIR / f"{r['name']}.mp4", f)
        f.with_suffix(".txt").write_text(f"{r['title']}\n\n{r['description']}\n\nTags: {', '.join(r['tags'])}\n", encoding="utf-8")
        h.setdefault("used", []).append({**r["moment"], "made": f"auto_{time.strftime('%Y%m%d_%H%M')}_{r['niche']}"}); yts.save(h)
        held = None if review or os.environ.get("UPLOAD") == "true" else notify.hold(f, f"{r['moment']['video']}_{int(r['moment']['start'])}", {**r.get("words", {}), "title": r["title"], "description": r["description"], "tags": r["tags"], "niche": r["niche"], "features": r.get("features") or {}, "channel": os.environ.get("CHANNEL") or insta.channel_for(r["niche"])})      # waits for "Approve & Schedule All"
        if notify.ready(): print("  sent to Telegram" if notify.video(f, notify.note(f, os.environ.get("CHANNEL") or insta.channel_for(r["niche"]), r["title"], r["moment"].get("who") or r["moment"].get("full")), approve=held and f"one:{held}", skip=held) else "  not sent")
        if not review and not held: vault_scheduler.add(f, False, r["niche"], r["title"], r["description"], r["tags"]); h = yts.history()
    if review: return
    if os.environ.get("UPLOAD") == "true" and won: reel(won[0], win / winner_name(won[0]))
    vault_scheduler.run(upload=os.environ.get("UPLOAD") == "true")

def winner_name(r):
    """Different for every moment. streamers_0.mp4 came back every run, and the upload queue never sends the same name twice."""
    return f"{r['niche']}_{hashlib.sha256(f'{r["moment"]["video"]}_{int(r["moment"]["start"])}'.encode()).hexdigest()[:10]}.mp4"

def reel(best, video):
    """The best winner of the run also goes to the channel's Instagram. It is public at once, so one a run, not all."""
    import instagram_publisher as insta
    channel = insta.channel_for(best["niche"])
    if not insta.account(channel): print("No Instagram login for this channel, so nothing went there."); return
    try: got = insta.post_once(video, f"{best['title']}\n\n{best['description']}", channel, f"{best['moment']['video']}_{int(best['moment']['start'])}", yts); print("Posted on Instagram." if got == "posted" else "Already on Instagram.")
    except (RuntimeError, OSError, KeyError, ValueError, subprocess.CalledProcessError) as x:
        why = str(x) if isinstance(x, RuntimeError) else type(x).__name__; print(f"Instagram: not posted ({why})"); notify.message(f"Instagram did not post ({channel}): {why[:300]}")

LANES = {"chaos": ("wasted_meme", "@doomroast.clips", "Doomroast")}      # what to look for, whose account, its name in the log

def turns(lane, day=None):
    """The Reddit pillars of the lane's account (config/vault_sources.json), today's first: another one leads every day."""
    import fetch_vault
    P = [p for p in fetch_vault.pillars("channel_doomroast") if p["engine"] == "reddit"]; day = int(time.time() // 86400) if day is None else day
    return [P[(day + i) % len(P)] for i in range(len(P))] or [{}]

REDO = "state/reddit_redo.json"
def redo():
    """Posts that get a new line and come to Telegram once more: [{"id", "url", "title", "creator", "subreddit", "redo": [the lines they had]}]. Each is taken once. "line": it keeps this line and only the picture is drawn anew."""
    import r2
    try: L = [q for q in r2.get_json(REDO) or [] if isinstance(q, dict) and q.get("url") and q.get("redo")]; L and r2.put_json(REDO, []); return L
    except (r2.R2Error, ValueError): return []

def reddit(keep, lane="chaos"):
    """Popular Reddit posts sent to Telegram with the creator's name and link: chaos for Doomroast in the meme look. NEARR takes nothing from Reddit since 2026-12-31.
    They are other people's videos: each carries its creator and link, and is posted only after the owner's tap on Approve. Public logs get no titles, names or links."""
    import patterns, qa_check, reddit_scout
    import auto_director, hook_lab, visual_director       # loaded before the output is muted: they set up the real one
    if not auto_director.awake(): print("0 clips made: " + auto_director.ASLEEP); return
    kind, handle, name = LANES[lane]; used_file = ROOT / f"state/{lane}_used.json"; used = json.loads(used_file.read_text(encoding="utf-8")) if used_file.exists() else []
    import r2; on = r2.ready()
    try: posts = [q for q in reddit_scout.shelf() if not patterns.blocked(q.get("creator"), q["id"])] if on else []      # what harvest_vault.yml put aside comes first, also a post that was refused before the footage rules changed: it passed today's rules, and it leaves the shelf after one look
    except r2.R2Error: posts, on = [], False
    more = redo() if on else []; posts = [*more, *(q for q in posts if q["id"] not in {m["id"] for m in more})]; keep += len(more)      # those come on top of what was asked for
    before = len(used); waited = {q["id"] for q in posts}; known = set(reddit_scout.seen()) if on else set(used); reddit_scout.SEEN.update({q["id"]: q["raw"] for q in posts if q.get("raw")}); heard = None
    for p in turns(lane) if len(posts) < 8 * keep else ():                                                      # the pillar whose turn it is first, then the others fill up
        reddit_scout.ONLY = p.get("subreddits", [])
        with outcome.listen() as heard: posts += [{**q, "judge": p.get("judge")} for q in reddit_scout.posts(kind) if q["id"] not in known and not patterns.blocked(q.get("creator"), q["id"]) and all(q["id"] != o["id"] for o in posts)][:8]
        if len(posts) >= 8 * keep: break
    reddit_scout.ONLY = []
    print(f"{len(posts)} posts to look at"); made = 0; tried = [] if posts else [heard and outcome.reason(heard.text()) or f"no {name} post that was not used before"]
    import refused; unseen = []
    def blind():
        """The free AI answers of the day are used up: this post was not looked at, so it is not used up either (2027-01-01: fifteen posts were lost that way)."""
        if re.search(r"nobody could|no vision model", tried[-1]): unseen.append(post["id"]); return True
    def no(why): tried.append(why); refused.note("channel_doomroast", post["id"], post.get("title"), why, "meme", source=post.get("subreddit"))
    import together; ready = {}; line_up = posts[:10 + 5 * keep]
    def planned(post):
        with outcome.listen(): return reddit_scout.plan_of(post["url"], kind, "not asked: creator credited in the caption", strict=True, judge=post.get("judge"), again=post.get("redo"), line=post.get("line"))
    for at, post in enumerate(line_up):
        if made >= keep: break
        if post["id"] not in ready:                                        # the next few are looked at in one request
            group = line_up[at:at + min(together.SIZE, 3 * (keep - made) + 1)]; ready = dict(zip((q["id"] for q in group), together.first([lambda q=q: planned(q) for q in group])))
        if post["id"] in waited:                                           # used once, whatever comes of it
            try: reddit_scout.note([post["id"]])
            except r2.R2Error: pass
        try:
            plan = together.value(ready[post["id"]], lambda: planned(post))
            used.append(post["id"])
            if not plan:
                eye = ROOT / f"state/vision/reddit_{post['id']}.json"; no(visual_director.verdict(json.loads(eye.read_text(encoding="utf-8"))) if eye.exists() else reddit_scout.REFUSED[post["id"]] if post["id"] in reddit_scout.REFUSED else "nobody could look at it"); print("passed over: " + tried[-1])
                if blind(): break
                continue
            subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(plan), "--no-qa"], cwd=ROOT, check=True, capture_output=CI)
            video = ROOT / f"output/{plan.stem}.mp4"
            if bad := qa_check.failed(qa_check.check(video, quiet=True)): no(bad[0]); print("passed over: " + tried[-1]); continue
            who = visual_director.cleared(video)
            if not who["passed"]:
                no(who["why"]); print("passed over: " + tried[-1])
                if blind(): break
                continue
        except (SystemExit, subprocess.CalledProcessError, OSError, ValueError, KeyError, RuntimeError) as x:
            if isinstance(x, SystemExit) and "Requested format is not available" in str(x): used.append(post["id"])      # it will never be bigger: not one of tomorrow's places again
            no(outcome.reason(x) or (outcome.NO_VIDEO if isinstance(x, SystemExit) else outcome.crash(x))); print("passed over: " + tried[-1] + (outcome.network(x) if isinstance(x, SystemExit) else "")); continue
        caption = json.loads(plan.read_text(encoding="utf-8"))["caption"]
        found = post.get("found"); place = post["creator"] if found else f"{post['creator']} (r/{post['subreddit']})"; credit = f"{'found on' if found else 'credit:'} {place}\n{post['url']}"      # a Telegram channel only passes videos on, so it is not called their maker
        import golden, vault; done = json.loads(plan.read_text(encoding="utf-8")); g = golden.score(video, done)      # against the owner's 10/10 benchmark (user, 2026-12-31)
        if not g["passed"]:
            no(g["why"]); print("passed over: " + (tried[-1] if not CI else "under the benchmark"))
            if blind(): break
            continue
        import watch
        if bad := [w for w in watch.problems(watch.look(video, done)) if "nothing happens" not in w]: no(bad[0]); print("passed over: " + tried[-1]); continue      # a meme stays as long as its maker made it
        vid = hashlib.sha256((f"reddit_{post['id']}" + (f"_{len(post['redo'])}" if post.get("redo") else "")).encode()).hexdigest()[:16]      # a new line is a new clip with its own buttons
        src = [Path(s) if Path(s).is_absolute() else ROOT / s for s in {str(q.get("source") or done.get("source") or "") for q in [done, *done.get("segments", [])]} if s]; import quality_gate; facts = quality_gate.facts([f for f in src if f.is_file()]) if any(f.is_file() for f in src) else {}
        meta = {"id": vid, "channel": "channel_doomroast", "kind": kind, "title": caption, "caption": f"{caption}\n\n{credit}\n\n#funny #fails #fyp", "credit": f"{place}\n{post['url']}", "source_title": post.get("title") or "", "vibe": done.get("vibe"), "footage": {**(facts or {}), "from": post.get("title"), "channel": post["creator"], "query": post["creator"].split()[0] if found else f"r/{post['subreddit']}", "video": post["id"]}}
        meta["receipt"] = vault.receipt(video, done, {**meta, "credit": post["creator"]})
        try:                                                               # into the vault, with Approve and Reject like every other clip (user, 2027-01-01): a tap puts it into the three queues, its credit stands in every caption
            if not on: raise r2.R2Error("no vault")
            with outcome.listen(): sent = vault.deliver(video, meta, vault.features(video, meta, done))
        except (r2.R2Error, RuntimeError, OSError, subprocess.CalledProcessError, KeyError, ValueError) as x: no(f"could not be put into the vault ({type(x).__name__})"); print("passed over: " + tried[-1]); continue
        hook_lab.told(caption); made += 1; print("sent to Telegram" if sent else "made, but not sent")
    if unseen:
        print("the free AI answers of today are used up: what nobody saw waits for the next run"); used = [i for i in used if i not in unseen]
        try: [reddit_scout.unnote(i) for i in unseen]
        except r2.R2Error: print("the vault did not answer, so a post nobody saw stays marked")
    left = [m for m in more if m["id"] in unseen or m["id"] not in used]     # to be drawn again and not reached, or not seen
    try: left and r2.put_json(REDO, left)
    except r2.R2Error: print("the vault did not answer, so the list of posts to draw again is lost")
    used_file.parent.mkdir(exist_ok=True); used_file.write_text(json.dumps(used[-500:]), encoding="utf-8")
    try:
        if on: reddit_scout.note(used[before:]); [reddit_scout.take_off(i) for i in waited & set(used[before:])]      # the harvester must not bring them again
    except r2.R2Error: print("the vault did not answer, so the used posts are only noted here")
    print(f"{made} {name} clips made")
    if not made: outcome.note("; ".join(dict.fromkeys(tried))[:300])
    if not made and notify.ready(): notify.message(outcome.report(f"{handle} (Reddit)", tried))

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("do", choices=["render", "pick", "all", *LANES]); ap.add_argument("--niche", default="streamers"); ap.add_argument("--slot", type=int, default=0); ap.add_argument("--keep", type=int, default=2); ap.add_argument("--review", action="store_true"); a = ap.parse_args()
    import vault; day = vault.ramp("channel_doomroast"); a.keep = min(a.keep or (day + 1) // 2, day)      # never more than Doomroast may post on this day; 0: half of it from Reddit, 1 in the warm-up, then 4
    if a.do == "render": render(a.niche, a.slot)
    elif a.do == "pick": pick(a.keep, review=a.review)
    elif a.do in LANES: reddit(a.keep, a.do)
    else:
        for k in range(COUNT): subprocess.run([sys.executable, __file__, "render", "--niche", a.niche, "--slot", str(k)], cwd=ROOT)
        pick(a.keep, a.niche, a.review)
