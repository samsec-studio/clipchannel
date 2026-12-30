"""Makes one finished Short from start to end, without questions. Clips come only from the streamers' own streams, never from other people's edits.
   python auto_ranker.py [--niche football|streamers|mixed|rotate] [--auto-schedule] [--ci] [--dry-run] [--no-scout] [--url STREAM] [--preview] [--ab] [--who NAME] [--single]
--who, --single  one short clip from that streamer only (used by the hourly trend sniper)
--ab             also render the two opening variants of the best moment (ab_hook_engine.py)
--ci             for a machine without a person: no questions, a report at the end, and every temporary file is removed
--auto-schedule  upload to YouTube and publish at the next free time in config/auto.json (needs credentials/token.json)
--dry-run        choose the moments and stop before downloading any video"""
import argparse, json, os, re, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools")); TEMP = ROOT / "temp"
import ab_hook_engine, branding, look, resilient_scout, vision_critic, notify, outlier_multiplier, auto_director as director, promo, slices, viral_radar as radar, vod_miner, youtube_scheduler as yts
NICHES = ["streamers", "football", "mixed"]

def check(f, plan):
    """A last look before anything is uploaded. Returns a list of problems."""
    bad = []; q = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(f)], capture_output=True, check=True).stdout); d = float(q["format"]["duration"]); v = next((s for s in q["streams"] if s["codec_type"] == "video"), {})
    if (v.get("width"), v.get("height")) != (look.W, look.H): bad.append(f"size is {v.get('width')}x{v.get('height')}")
    if not 10 <= d <= 90: bad.append(f"length is {d:.0f}s")
    if not any(s["codec_type"] == "audio" for s in q["streams"]): bad.append("no sound")
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(f), "-vf", "fps=4,scale=180:-1,blackdetect=d=1:pix_th=0.06,freezedetect=n=0.001:d=3", "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True).stderr.decode("utf-8", "replace"); black = sum(float(x) for x in re.findall(r"black_duration:([\d.]+)", e)); lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", e)
    if black > .1 * d: bad.append(f"{black:.0f}s of black picture")
    if "freeze_start" in e: bad.append("the picture stands still for 3 seconds")
    if not lufs or not -17 < float(lufs[-1]) < -11: bad.append(f"loudness is {lufs[-1] if lufs else 'unknown'} LUFS")
    ass = ROOT / f"work/{plan}.ass"; said = " ".join(re.sub(r"{[^}]*}", "", l.split(",", 9)[-1]) for l in ass.read_text(encoding="utf-8-sig").splitlines() if l.startswith("Dialogue: 2")) if ass.exists() else ""
    if director.blocked(said): bad.append("a blocked word in the captions")
    return bad

def viral_words(niche, scout):
    if scout:
        resilient_scout.run(niche)                                          # helpful, not needed: it never stops the run
    f = TEMP / "viral_all.json"; return {w for p in (json.loads(f.read_text(encoding="utf-8"))[:60] if f.exists() else []) for w in radar.keywords(f"{p['title']} {p['description']}")}

def next_niche(used):
    """Takes turns; a niche that learn_winners.py weighted higher gets more of them."""
    made = {u["made"] for u in used}; w = director.cover_maker.learned().get("niches", {}); alias = {"streamers": "streamer_hype", "football": "football_aura"}
    return max(NICHES, key=lambda n: (w.get(n, w.get(alias.get(n), 1.0)) / (1 + sum(m.endswith("_" + n) for m in made)), -NICHES.index(n)))

def make(a):
    h = yts.history(); used = h.setdefault("used", []); cfg = json.loads((ROOT / "config/auto.json").read_text(encoding="utf-8")); follow = outlier_multiplier.pending(h) if a.niche == "rotate" and not a.url else None
    niche = follow["niche"] if follow and follow["niche"] in NICHES else a.niche if a.niche != "rotate" else next_niche(used); print(f"niche: {niche}" + (" (follow-up to a breakout)" if follow else ""))
    words = viral_words(niche, not a.no_scout) | set(follow["words"] if follow else ()); S = radar.streams()
    if follow and follow.get("who"): S = [s for s in S if s["who"] == follow["who"]] or S
    if a.who: S = [s for s in S if s["who"] == a.who] or S
    if a.url: vid = re.search(r"(?:v=|youtu\.be/|live/)([\w-]{11})", a.url)[1]; S = [s for s in S if s["id"] == vid] or [{"id": vid, "who": "Speed", "full": "IShowSpeed", "title": "", "posted": time.time() - 86400 * 30}]
    else: S = [s for s in S if s["posted"] > time.time() - cfg["newest_days"] * 86400]
    if not S: raise RuntimeError("No streams could be read. YouTube may be blocking this machine: refresh the YT_COOKIES_TXT secret.")
    want = 5; step = cfg["streams_to_check"]; ms = []
    who = list(dict.fromkeys(s["who"] for s in S)); groups = [[s for s in S if s["who"] == w] for w in who] if niche != "mixed" else [S]            # one streamer per Top 5 keeps a clear theme; mixed may combine them
    for g in groups[len(used) % len(groups):] + groups[:len(used) % len(groups)]:
        for i in range(0, min(len(g), step * 2), step):
            ms = director.moments(g[i:i + step], niche, used, words, want + 2)
            if len(ms) >= want: break
        if len(ms) >= want: break
    if not ms:
        if niche == "football" and a.ci: print("Not enough football moments in the newest streams, making a streamers Top 5 this time."); a.niche = "streamers"; a.no_scout = True; return make(a)
        raise RuntimeError("No new moments found in the newest streams.")
    for m in [] if os.environ.get("GITHUB_ACTIONS") else ms: print(f"  {m['score']:5.1f}  {m['who']} {radar.hms(m['start'])}  {m['text'][:110]}")
    if a.dry_run: return None
    files = slices.fetch_all([(m["url"], m["start"], m["end"] + (30 if a.single or director.OPEN.search(m["text"]) else 8)) for m in ms], vod_miner.yt); name = f"auto_{datetime.now():%Y%m%d_%H%M}_{niche}"; out = f"output/{name}.mp4"; r = director.plan(ms, files, niche, out, promo.badge(niche), 1 if a.single else want)
    if not r: raise RuntimeError("No complete story in the downloaded parts.")
    plan, used_ms, meta = r; plan["fps"] = cfg.get("fps", 60); (ROOT / "plans").mkdir(exist_ok=True); p = ROOT / f"plans/{name}.json"; p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8"); (ROOT / "output").mkdir(exist_ok=True)
    subprocess.run([sys.executable, "tools/make_clip.py", str(p), *(["--mode", "ranking"] if "hook_title" in plan else []), *(["--preview"] if a.preview else [])], cwd=ROOT, check=True, stdout=subprocess.DEVNULL if os.environ.get("GITHUB_ACTIONS") else None)
    if a.ab and plan.get("viral_score", 100) >= ab_hook_engine.THRESHOLD:
        for q, _ in ab_hook_engine.variants(plan, name): subprocess.run([sys.executable, "tools/make_clip.py", str(q), *(["--preview"] if a.preview else [])], cwd=ROOT, check=True)
    f = ROOT / out; critic = vision_critic.gate(p, f, ["--mode", "ranking"] if "hook_title" in plan else []); bad = check(f, name) + critic["problems"]
    if a.single:
        import visual_director
        eye = visual_director.judge(f, meta["title"], "stream", title=meta["title"])
        if eye and not eye["passed"]: bad.append(f"the vision gate: {eye['score']}/100 {eye['why']}"); (ROOT / f"output/{name}.txt").write_text(f"{meta['title']}\n\n{meta['description']}\n\nTags: {', '.join(meta['tags'])}\n", encoding="utf-8")
    if not a.keep:
        for x, _ in files: Path(x).unlink(missing_ok=True)
    if bad: raise RuntimeError("The finished video did not pass the check, so it was not uploaded: " + "; ".join(bad))
    h = yts.history(); h.setdefault("used", []).extend({"video": m["video"], "start": m["start"], "end": m["end"], "made": name} for m in used_ms)
    if a.ci and notify.ready(): notify.video(f, meta["title"])
    for q in h.get("followups", []): q["done"] = q["done"] or bool(follow and q["video_id"] == follow["video_id"])
    yts.save(h); v = None
    if a.auto_schedule:
        if yts.TOKEN.exists(): v = yts.upload(f, meta["title"], meta["description"], meta["tags"], "next", niche, True, {"file": name, "who": director.names(used_ms)})
        elif a.ci: print("No YouTube login here, so the video was only saved.")
        else: raise RuntimeError("No credentials/token.json: run 'python youtube_scheduler.py login' first.")
    return {"file": out, "title": meta["title"], "niche": niche, "uploaded": v and f"https://youtu.be/{v['youtube_id']}", "public": v and v["publish_at"]}

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--niche", choices=[*NICHES, "rotate"], default="rotate"); ap.add_argument("--url")
    ap.add_argument("--who")
    for q in ("ci", "auto-schedule", "dry-run", "no-scout", "preview", "keep", "ab", "single"): ap.add_argument("--" + q, action="store_true")
    a = ap.parse_args(); TEMP.mkdir(exist_ok=True)
    if sys.stdout is None: sys.stdout = sys.stderr = open(TEMP / "auto_log.txt", "a", encoding="utf-8", buffering=1)          # started by the Windows timer, without a window
    else: sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    t = time.time(); code = 0; r = None; TEMP.mkdir(exist_ok=True)
    try:
        if a.auto_schedule and yts.TOKEN.exists():
            try: yts.comments()                                            # for videos that went public since the last run
            except RuntimeError as x: print(f"Comments: {x}")
        r = make(a)
    except (RuntimeError, SystemExit, subprocess.CalledProcessError, OSError) as x: code = 1; r = {"problem": str(x)[:600]}
    if r and os.environ.get("GITHUB_ACTIONS"): r = {k: v for k, v in r.items() if k not in ("uploaded", "title")}          # public build logs
    print(json.dumps(r, ensure_ascii=False, indent=1) if r else "Dry run: nothing downloaded."); print(f"{time.time() - t:.0f}s")
    if os.environ.get("GITHUB_STEP_SUMMARY") and r: Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(f"- **{k}**: {v}" for k, v in r.items()), encoding="utf-8")
    if a.ci and os.environ.get("GITHUB_ACTIONS"):                          # the rented machine only; on your own PC nothing else is deleted
        for d in ("temp", "work"): shutil.rmtree(ROOT / d, ignore_errors=True)
    sys.exit(code)
if __name__ == "__main__": main()
