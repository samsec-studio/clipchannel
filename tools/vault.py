"""Packages for the daily render. This PC finds and downloads the footage (YouTube refuses GitHub's machines), GitHub only draws and checks.
   python tools/vault.py status            what is waiting, how many a day each account makes, how full the vault is
   python tools/vault.py pack PLAN.json    puts one finished plan with its footage in the vault (fetch_vault.py does this by itself)
   python tools/vault.py plan              GitHub: picks today's packages and prints their ids
   python tools/vault.py tally             GitHub: after the drawing, tells the owner which account got nothing (PACKAGES in the environment)
   python tools/vault.py render KEY        GitHub: draws one package, checks it, stores the clip and sends it to Telegram with an approve button
Nothing here posts. A clip goes to the publisher's queue only after your tap (tools/approvals.py). Public logs get ids only: no titles, no links."""
import hashlib, io, json, os, re, subprocess, sys, tarfile, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, outcome, r2
CI = bool(os.environ.get("GITHUB_ACTIONS"))
CHANNELS = ("channel_doomroast", "channel_lumacue", "channel_nearr")       # the experimental action channel is never in here
KEEP_DAYS, KEEP_ARCS = 14, 90                                              # packages and clips nobody used are removed after this many days; arcs of footage (tools/stock.py) stay longer, they are the buffer
MANIFEST = ROOT / "assets/audio/audio_manifest.json"
VIDEO, SOUND = {".mp4", ".mkv", ".mov", ".webm"}, {".mp3", ".ogg", ".wav", ".m4a"}

# ---------------------------------------------------------------- how many
def handle(channel):
    """@name of an account, for messages."""
    return json.loads((ROOT / "config/channels.json").read_text(encoding="utf-8")).get(channel, {}).get("handle", channel)

def times(channel, day=None):
    """The posting times of an account on a day ("2027-01-05", Nigerian time), the same as slotsOf in the Worker: two in the warm-up, then its own list (user, 2027-01-01: seven for Doomroast, five for the others). Without a day: the list after the warm-up."""
    import tomllib
    V = tomllib.loads((ROOT / "cloudflare/drip-publisher/wrangler.toml").read_text(encoding="utf-8"))["vars"]; warm = day is not None and (not V.get("FULL_FROM") or day < V["FULL_FROM"])
    return [s.strip() for s in (V["WARM_SLOTS"] if warm else V.get("SLOTS_" + channel.replace("channel_", "").upper()) or V["SLOTS"]).split(",")]

def ramp(channel, when=None):
    """Posts a day of an account on each platform, on the day of this moment in Nigeria."""
    return len(times(channel, f"{(when or datetime.now(timezone.utc)) + timedelta(hours=1):%Y-%m-%d}"))

def keep(channel, now=None):
    """Clips a day. KEEP may ask for fewer, never for more than the warm-up allows on this day."""
    said = os.environ.get("KEEP", "").strip()
    most = ramp(channel, now); return max(1, min(most, int(said))) if said.isdigit() else most

# ---------------------------------------------------------------- on this PC: plan and footage -> one package
def number(channel, plan): return hashlib.sha256(f"{channel}|{plan.get('source_url') or json.dumps(plan.get('segments'), sort_keys=True)}|{Path(plan['out']).stem}".encode()).hexdigest()[:16]

def cut_down(plan, d, vid):
    """Only the seconds a drama edit uses, still in full size: about a tenth of what was downloaded."""
    import kdrama
    from common import encoder
    plan = json.loads(json.dumps(plan)); path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q; before = .4
    for i, q in enumerate([*plan["setup"], *plan["shots"], *plan.get("spares", [])]):
        need = q.get("hold", 9) if i < len(plan["setup"]) else min(q.get("hold", 9), (kdrama.CUT_MAX + kdrama.TAIL) * kdrama.POWER_PACE + .3); a = max(0.0, q["t"] - before); f = d / f"{vid}_s{i:02d}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-i", str(path(q["source"])), "-t", f"{q['t'] - a + need + .15:.3f}", "-an", *encoder(1920, 1080, 16), str(f)], check=True)
        q.update(source=str(f), t=round(q["t"] - a, 3), hold=round(need, 3))
    return plan

def wide_down(plan, d, vid):
    """The shots of a widescreen edit as small files in full size, and the crowd of the same video as sound alone."""
    plan = json.loads(json.dumps(plan)); path = lambda q: Path(q) if Path(q).is_absolute() else ROOT / q; L = [b - a for a, b in zip(plan["cuts"], plan["cuts"][1:])]; total = plan["cuts"][-1] - plan["cuts"][0]
    for i, (q, n) in enumerate(zip(plan["shots"], L)):
        f = d / f"{vid}_s{i:02d}.mp4"; hold = min(q["hold"], n + .25); subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{q['t']:.3f}", "-t", f"{hold:.3f}", "-i", str(path(q["source"])), "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "13", "-pix_fmt", "yuv420p", str(f)], check=True); q.update(source=str(f), t=0.0, hold=round(hold, 3))
    if bed := plan.get("bed"):
        a = max(0.0, bed["hit"] - total); f = d / f"{vid}_b.m4a"; subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{2 * total:.3f}", "-i", str(path(bed["source"])), "-vn", "-c:a", "aac", "-b:a", "192k", str(f)], check=True); plan["bed"] = {"source": str(f), "hit": round(bed["hit"] - a, 3)}
    return plan

def media(plan):
    """Every footage and sound file a plan names: {text in the plan: file}."""
    out = {}
    def walk(v):
        if isinstance(v, dict): [walk(x) for x in v.values()]
        elif isinstance(v, list): [walk(x) for x in v]
        elif isinstance(v, str) and Path(v).suffix.lower() in VIDEO | SOUND:
            f = Path(v) if Path(v).is_absolute() else ROOT / v
            if f.is_file(): out[v] = f
    walk({k: v for k, v in plan.items() if k != "out"}); return out

def swap(v, names):
    if isinstance(v, dict): return {k: swap(x, names) for k, x in v.items()}
    if isinstance(v, list): return [swap(x, names) for x in v]
    return names.get(v, v) if isinstance(v, str) else v

def note_of(key): return key.replace("raw/", "notes/", 1).replace(".tar", ".json")      # what a package feels like, so that a song can look for footage (vibe_matcher.py --track)

def retune(plan_file, note):
    """A song that was chosen first (vibe_matcher.py --track): the waiting edit is cut to it instead of its old one."""
    s = (note or {}).get("song"); plan = json.loads(Path(plan_file).read_text(encoding="utf-8"))
    if not s or plan.get("style") != "kdrama_velocity" or not re.fullmatch(r"assets/audio/(?:harvested/\w+|trending)/[\w.-]+\.mp3", s["key"]) or not re.fullmatch(r"audio-library/[\w/.-]+\.mp3", s["file"]) or ".." in s["key"] + s["file"]: return False
    import kdrama
    f = ROOT / s["key"]; f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists(): r2.get(s["file"], f)
    D = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"tracks": {}}; D["tracks"][s["key"]] = s["track"]; MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    plan["music"] = s["key"]; plan["shots"] = kdrama.timed(plan["shots"], s["key"]); Path(plan_file).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8"); print("cut to a song that was chosen first"); return True

def pack(plan_file, channel, caption, kind, title="", credit=""):
    """One package in the vault. Returns its key, or None when the vault is full."""
    if channel not in CHANNELS: raise SystemExit("Only the three app channels have a vault.")
    import branding, routing, story_arc, vibe_matcher
    plan = routing.route({**json.loads(Path(plan_file).read_text(encoding="utf-8")), "channel": channel}); wrong = branding.wrong_channel({**plan, "channel": channel})
    if wrong: raise SystemExit(wrong)
    if plan.get("music") in (None, "off", "auto"):                         # the song is chosen here, where the library is, and travels with the footage
        plan["music"] = vibe_matcher.match(story_arc.music(plan.get("story_arc_type")) or plan.get("world") or plan.get("scene") or plan.get("preset") or kind, plan.get("vibe"), plan.get("climax_time") and plan.get("segments") and max(0.0, plan["climax_time"] - plan["segments"][0].get("start", 0)))
        if not plan["music"]: raise SystemExit(vibe_matcher.NO_SONG)
    import quality_gate                                                    # the last look before anything is uploaded (user, 2026-12-31)
    spans = {}; easy = quality_gate.ease(quality_gate.relaxed(plan))
    for q in plan.get("segments", []):
        if q.get("source") and "start" in q: f = Path(q["source"]) if Path(q["source"]).is_absolute() else ROOT / q["source"]; a, b = q["start"] - q.get("offset", 0), q["end"] - q.get("offset", 0); o = spans.get(f, (a, b)); spans[f] = (min(o[0], a), max(o[1], b))
    vid = number(channel, plan); tracks = json.loads(MANIFEST.read_text(encoding="utf-8"))["tracks"] if MANIFEST.exists() else {}
    with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:
        d = Path(d); raw = [f for f in media(plan).values() if f.suffix.lower() in VIDEO]; poor = next((w for w in (quality_gate.local(f, **easy) for f in raw) if w), "")
        if poor: raise SystemExit("not good enough for the vault: " + poor)
        plan = cut_down(plan, d, vid) if plan.get("style") == "kdrama_velocity" else wide_down(plan, d, vid) if plan.get("style") == routing.WIDE else plan; files, names, songs = {}, {}, {}
        dirty = quality_gate.clean([f for f in media(plan).values() if f.suffix.lower() in VIDEO], marks=not (plan.get("own_channel") or kind == "streamers"), spans=spans, **easy)      # only what the edit uses
        if dirty: raise SystemExit("not clean enough for the vault: " + dirty)
        dull = quality_gate.creator(raw, spans) if plan.get("own_channel") or kind == "streamers" else ""
        if dull: raise SystemExit("not good enough for the vault: " + dull)
        receipt = {**(quality_gate.facts(raw) or {}), "from": plan.get("source_title") or title, "url": plan.get("source_url") or "", "channel": plan.get("source_channel") or credit, "query": plan.get("source_query") or "", "video": plan.get("source_video") or ""}
        for said, f in media(plan).items():
            if f.suffix.lower() in SOUND and f.parent != d: k = f.relative_to(ROOT).as_posix(); names[said] = k; files[k] = f; songs.update({k: tracks[k]} if k in tracks else {})
            else:
                k = f"temp/vault/{vid}/{f.name}"; names[said] = k; files[k] = f; words = ROOT / f"work/{f.stem}.json"
                if words.exists(): files[f"work/{f.stem}.json"] = words
        if not any(PurePosixPath(k).suffix in VIDEO for k in files): raise SystemExit("The footage of this plan is gone: fetch it again.")
        plan = swap(plan, names); plan["out"] = f"output/vault/{vid}.mp4"; meta = {"id": vid, "channel": channel, "kind": kind, "title": title, "caption": caption, "credit": credit, "tracks": songs, "footage": receipt, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        tar = d / "package.tar"
        with tarfile.open(tar, "w") as z:
            for name, v in (("plan.json", plan), ("meta.json", meta)): b = json.dumps(v, ensure_ascii=False).encode(); q = tarfile.TarInfo(name); q.size = len(b); z.addfile(q, io.BytesIO(b))
            for k, f in files.items(): q = tarfile.TarInfo(k); q.size = f.stat().st_size; z.addfile(q, open(f, "rb"))
        if r2.used() + tar.stat().st_size > r2.ROOM: print("The vault is almost at its limit, so nothing was added."); return None
        key = f"raw/{channel}/{vid}.tar"; r2.put(key, tar); quick = plan.get("style") == "kdrama_velocity"
        r2.put_json(note_of(key), {"id": vid, "channel": channel, "kind": plan.get("world") or channel.split("_")[-1] if quick else plan.get("scene") or plan.get("preset") or kind, "vibe": plan.get("vibe"), "energy": (.8 if (plan.get("world") or channel).endswith("lumacue") else .45) if quick else .5, "key": key, "note": note_of(key), "retune": quick}); print(f"in the vault: {tar.stat().st_size / 1e6:.0f} MB"); return key

# ---------------------------------------------------------------- on GitHub
SAFE = re.compile(r"temp/vault/[0-9a-f]{16}/[\w.-]+|work/[\w-]+\.json|assets/audio/(?:trending|harvested/\w+|music_tension)/[\w.-]+")

def unpack(tar):
    """Writes only the files a package may hold, to the places they may go. Returns (plan file, details)."""
    with tarfile.open(tar) as z:
        got = {n: json.loads(z.extractfile(n).read()) for n in ("plan.json", "meta.json")}; vid = got["meta.json"]["id"]
        if not re.fullmatch(r"[0-9a-f]{16}", vid) or got["meta.json"]["channel"] not in CHANNELS: raise ValueError("not a package of this vault")
        for m in z.getmembers():
            if m.name in got: continue
            if not m.isfile() or not SAFE.fullmatch(m.name) or ".." in m.name: raise ValueError("a file in the package has a place it may not go to")
            f = ROOT / m.name; f.parent.mkdir(parents=True, exist_ok=True); src = z.extractfile(m)
            with open(f, "wb") as out:
                while b := src.read(1 << 20): out.write(b)
    if got["meta.json"].get("tracks"):
        D = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"tracks": {}}; D["tracks"].update(got["meta.json"]["tracks"]); MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    plan = {**got["plan.json"], "out": f"output/vault/{vid}.mp4"}; p = ROOT / f"plans/auto_vault_{vid}.json"; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8"); return p, got["meta.json"]

def problems(plan_file, video, meta):
    """Why this clip may not go out: the same checks as every other clip, and for a talking clip the 82-point look at the finished video. The critic comes first, because it may draw the video again."""
    import critic_loop, qa_check, routing
    if json.loads(Path(plan_file).read_text(encoding="utf-8")).get("style") == routing.WIDE: import landscape; return landscape.problems(video)
    seen = critic_loop.polish(plan_file, video)                            # looks at the finished video, corrects it once if it can, keeps the better one
    why = seen["problems"][:2] + qa_check.failed(qa_check.check(video, quiet=True))
    import youtube_scheduler as yts
    if yts.length(video) > yts.MAX_SECONDS + .05: why.append(f"longer than {yts.MAX_SECONDS} seconds")
    if meta["kind"] == "streamers":
        import render_tournament, visual_director
        plan = json.loads(Path(plan_file).read_text(encoding="utf-8")); eye = visual_director.judge(video, render_tournament.words_in(plan), "stream", title=meta["title"], easy=routing.picked(plan), told=critic_loop.MONTAGE + "One event means here: one creator and one thread. " if plan.get("montage") else "")
        if not eye or not eye["passed"]: why.append(visual_director.verdict(eye) if eye else "no vision model answered, so nobody could look at it")
    return why

def features(video, meta, plan):
    """What was chosen for this clip, for the weekly brain."""
    side = ROOT / f"work/{Path(video).stem}.qa.json"; q = json.loads(side.read_text(encoding="utf-8")) if side.exists() else {}; first = next((c for c in sorted(q.get("cuts") or []) if c > .2), None); import youtube_scheduler as yts
    import golden, routing, weights
    g = golden.said(video); f = meta.get("footage") or {}; song = Path(plan["music"]).stem if plan.get("music", "auto") not in ("auto", "off", None) else ""; line = "" if plan.get("style") == routing.WIDE or plan.get("own_headline") else plan.get("hook_banner") or plan.get("header") or plan.get("caption") or plan.get("title") or ""
    more = {"preset": look_of(plan), "source_channel": plan.get("source_channel") or f.get("channel"), "search_query": plan.get("source_query") or f.get("query"), "audio_track": song, "hook": str(line)[:120], "hook_pattern": weights.hook(line), "vision_score": g.get("score"), "benchmark": g.get("benchmark"), "clone_of": plan.get("clone_of"), "remaster_of": meta.get("remaster")}      # for tools/analytics_loop.py
    return {"kind": meta["kind"], "length": round(yts.length(video), 1), **({"first_cut": first} if first else {}), **({"song": song} if song else {}), **{k: v for k, v in more.items() if v}}

def look_of(plan):
    """The one name of a plan's look."""
    import routing
    return plan["style"] if plan.get("style") in (routing.WIDE, "kdrama_velocity", "wasted_meme") else plan.get("preset") or plan.get("style") or ""

def deliver(video, meta, about=None):
    """The clip in Instagram's shape goes to clips/ and to Telegram with its button. It is not in the queue yet."""
    import cover_maker, hook_lab, instagram_publisher as insta, mixer
    import weights
    meta = hook_lab.add(video, meta); about = {**(meta.get("more") or {}), **dict(about or {})}; words = meta; meta = {**meta, "caption": hook_lab.tagged(meta["caption"], meta.get("hashtags"))}
    if not about.get("hook") and meta.get("instagram"): about.update(hook=meta["instagram"].split("\n")[0][:120], hook_pattern=weights.hook(meta["instagram"]))      # a wide edit has no words on it: its line stands under the video
    rest = meta["caption"].split("\n\n", 1)[1:]; meta = {**meta, "caption": mixer.with_credit("\n\n".join([meta["instagram"], *(meta[k] for k in ("debate", "wave", "cta") if meta.get(k)), *rest]), video)}   # the song's credit goes with it
    with tempfile.TemporaryDirectory() as d:
        cover = cover_maker.lock(video); vid = meta["id"]; r2.put(f"clips/{vid}.mp4", insta.ready_copy(video, d))
    record = {**{k: meta[k] for k in ("id", "channel", "kind", "title", "caption", "credit")}, **{k: meta[k] for k in ("youtube_title", "tiktok", "comment", "series", "search", "receipt") if meta.get(k)}, "thumb_offset": cover, **({"trend": True} if vid in first() else {}), "features": about or {}, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}; r2.put_json(f"clips/{vid}.json", record)
    import golden, patterns, remaster
    if meta.get("package"): remaster.keep(meta["package"], words, about.get("hook") or meta["title"])      # its footage stays, for a remaster of a winner
    f = meta.get("footage") or {}; patterns.remember(vid, {"channel": meta["channel"], "source": f.get("channel"), "query": f.get("query"), "video": f.get("video"), "title": f.get("from"), "line": meta.get("title"), "look": meta.get("kind"), "length": about.get("length") if isinstance(about, dict) else None, "golden": {k: v for k, v in golden.said(video).items() if k in ("score", *golden.MARKS)}})      # so that a tap on Reject knows what to blame
    sent = notify.ready() and notify.video(video, notify.note(video, meta["channel"], about.get("hook") or meta["title"], " - ".join(dict.fromkeys(x for x in (str(f.get("channel") or "").strip(), str(f.get("from") or "").strip()) if x and x != meta["title"])) or str(meta.get("credit") or "").split("\n")[0]), approve=f"drip:{vid}", skip=vid)
    if not sent: r2.put_json(f"clips/{vid}.json", {**record, "unseen": True})      # you never saw it, so "Approve & Schedule All" leaves it out
    return sent

class Stop(Exception): pass
def again(meta, sent):
    """Notes what became of a remaster. Other clips: nothing."""
    if not (meta or {}).get("remaster"): return
    import remaster
    try: remaster.result(meta, sent)
    except (r2.R2Error, ValueError, KeyError) as x: print(f"the remaster could not be noted ({type(x).__name__})")

def render(key):
    if not re.fullmatch(r"raw/channel_[a-z]+/[0-9a-f]{16}\.tar", key): sys.exit("not a package")
    (ROOT / "temp").mkdir(exist_ok=True); tar = r2.get(key, ROOT / "temp/package.tar"); meta = None
    try:
        with outcome.listen(): plan, meta = unpack(tar)
        try:
            import sound_harvester
            sound_harvester.pull(songs=False); need = json.loads(plan.read_text(encoding="utf-8")).get("music")
            if not need or not (ROOT / need).is_file(): raise ValueError("no song")
            if json.loads(plan.read_text(encoding="utf-8")).get("style") == "kdrama_velocity": retune(plan, r2.get_json(note_of(key)))
            if meta.get("remaster"):
                import remaster
                if no := remaster.freshen(plan, meta): why = [no]; r2.delete(key); raise Stop
        except (r2.R2Error, OSError, ValueError, KeyError) as x:                 # no video without its song: the package stays for the next run
            why = [f"its song or its sound effects could not be loaded ({type(x).__name__}), so nothing was drawn"]; raise Stop
        with outcome.listen(): subprocess.run([sys.executable, str(ROOT / "tools/make_clip.py"), str(plan), "--no-qa"], cwd=ROOT, check=True, capture_output=CI)
        video = ROOT / f"output/vault/{meta['id']}.mp4"; import reference_learner; reference_learner.sync()      # the owner's 10/10 clips, for the last look
        with outcome.listen(): why = problems(plan, video, meta)
        if not why:
            used = json.loads(plan.read_text(encoding="utf-8")); sent = deliver(video, {**meta, "source_title": used.get("source_title") or (meta.get("footage") or {}).get("from") or "", "package": str(tar), "vibe": used.get("vibe"), "receipt": receipt(video, used, meta)}, features(video, meta, used)); r2.delete(key); again(meta, bool(sent)); print("made, and " + ("sent to Telegram" if sent else "NOT sent to Telegram")); return 0 if sent else 1
        if any("no vision model answered" in w or "got no answer" in w for w in why): raise Stop      # nobody looked at it: it stays for another day
        import refused; refused.note(meta["channel"], meta["id"], meta.get("title"), "; ".join(why), "finished", package=key, footage=(meta.get("footage") or {}).get("from"))
        r2.delete(key)                                                     # it would fail in the same way tomorrow
    except Stop: pass
    except (subprocess.CalledProcessError, ValueError, KeyError, OSError, tarfile.TarError) as x: why = [f"could not be made ({type(x).__name__})"]
    finally: tar.unlink(missing_ok=True)
    again(meta, False); print("SKIPPED: " + "; ".join(why))
    if notify.ready(): notify.message(f"{meta['channel'] if meta else 'The vault'}: one clip was made but not kept.\n" + "\n".join(f"• {w}" for w in why))
    return 0

def waiting(channel):
    """The packages of an account. Its single shots (raw/<channel>/shots/, tools/shot_slicer.py) are footage, not packages."""
    return [q for q in r2.listing(f"raw/{channel}/") if q[0].endswith(".tar")]

FIRST, HELD = "state/first.json", 4                                       # clips of a trend (tools/drops.py); hours for which a package that is being drawn belongs to that run alone
def first(now=None):
    """{id: {"at", "drawing"}} of the last two weeks."""
    now = now or datetime.now(timezone.utc); return {k: v for k, v in (r2.get_json(FIRST) or {}).items() if datetime.fromisoformat(v["at"]) > now - timedelta(days=14)}
def put_first(keys, drawing):
    """These packages are drawn before all others. drawing: this very run draws them, so the daily batch leaves them alone meanwhile."""
    r2.put_json(FIRST, {**first(), **{Path(k).stem: {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "drawing": drawing} for k in keys}})

def today():
    """The packages for one run: those of a trend, then the oldest first, at most keep() for each account."""
    out = []; T = first(); busy = {k for k, v in T.items() if v.get("drawing") and datetime.fromisoformat(v["at"]) > datetime.now(timezone.utc) - timedelta(hours=HELD)}
    for c in CHANNELS: out += [{"key": k, "channel": c} for k, _, _ in sorted((q for q in waiting(c) if Path(q[0]).stem not in busy), key=lambda q: (Path(q[0]).stem not in T, q[2]))[:keep(c)]]
    return out

def prune(now=None):
    """Old footage, and finished clips that nobody approved. A clip that is still in the queue stays."""
    import stock
    now = now or datetime.now(timezone.utc); old, older = (now - timedelta(days=d) for d in (KEEP_DAYS, KEEP_ARCS)); waiting = {k.rsplit("_", 1)[-1][:16] for q in ("queue/", "tiktok/", "youtube/") for k, _, _ in r2.listing(q)}; n = 0
    for k, _, at in r2.listing("raw/") + r2.listing("clips/") + r2.listing("review/"):
        if at < (older if stock.ARC.fullmatch(k) else old) and Path(k).stem not in waiting: r2.delete(k); n += 1
    for k, _, at in r2.listing("taps/") + r2.listing("inbox/") + r2.listing("state/proxy/"):
        if at < now - timedelta(days=60): r2.delete(k)                    # what was tapped: longer than any clip or queue lives
    raw = {k for k, _, _ in r2.listing("raw/")}
    for k, _, _ in r2.listing("notes/"):
        if k.replace("notes/", "raw/", 1).replace(".json", ".tar") not in raw: r2.delete(k)
    return n

def receipt(video, plan, meta):
    """What a clip was made of, for the owner."""
    import mixer, quality_gate
    f = meta.get("footage") or {}; v = quality_gate.stream(video); song = next((t.get("title") or "" for t in (meta.get("tracks") or {}).values()), "") or ("the clip's own sound" if plan.get("style") == "wasted_meme" else Path(str(plan.get("music"))).stem); look = look_of(plan); look += " (NO MERCY layout)" if plan.get("layout") == "no_mercy" or look == "kdrama_velocity" else " (football_aura)" if look == "cinema_landscape_90" else ""
    import golden; g = golden.said(video)
    return "\n".join(["RECEIPT", f"source: {(f.get('from') or meta.get('title') or '?')[:90]}", f"from: {str(f.get('channel') or meta.get('credit') or '?')[:50]}" + (f", search: {f['query'][:50]}" if f.get("query") else ""), f"raw stream: {f.get('width', '?')}x{f.get('height', '?')}, {f.get('kbps', '?')} kbps, {f.get('fps') or '?'} fps", f"sharpness: {f.get('sharpness', '?')} (120 or more passes)", f"story arc: {g.get('story', '?')}/10, payoff: {g.get('payoff', '?')}/10", f"against your 10/10 clips: {g.get('score', '?')}/10 (8.5 or more passes)", f"video: {v['width']}x{v['height']} at {v['fps']:.0f} fps, {v['kbps']} kbps", f"preset: {look}", f"song: {song[:90]}"])

def tally(rows):
    """After the drawing: an account whose packages all failed, or that had none, is told to the owner. Nothing simpler is ever drawn instead."""
    for c in CHANNELS:
        mine = [Path(q["key"]).stem for q in rows if q.get("channel") == c]
        if any(r2.exists(f"clips/{v}.json") for v in mine): continue
        print(f"{c}: 0 clips passed")
        if not mine and os.environ.get("HARVEST") == "success": continue      # the harvest has told the owner why
        if notify.ready(): notify.message(outcome.report(handle(c), [f"{len(mine)} packages from the vault were drawn or tried, none passed every check"] if mine else ["the vault holds no footage for it (it is filled from Telegram, and by fetch_vault.py on the PC)"]))
    return 0

def github(rows):
    """Hands the list to the next job."""
    f = os.environ.get("GITHUB_OUTPUT")
    if f: open(f, "a", encoding="utf-8").write(f"packages={json.dumps(rows)}\nany={'true' if rows else 'false'}\n")

def main(a):
    if a[:1] == ["render"] and len(a) == 2: return render(a[1])
    if a == ["plan"]:
        if not r2.ready(): github([]); print("::notice::The vault is not set up yet (CLOUDFLARE_SETUP.md), so there is nothing to draw from it."); return 0
        import auto_director as brain, remaster
        if not brain.awake(): github([]); print("::warning::" + brain.ASLEEP); return 0
        prune(); remaster.prune(); first = remaster.release(); rows = first + [q for c in CHANNELS for q in [q for q in today() if q["channel"] == c and q["key"] not in {r["key"] for r in first}][:keep(c) - sum(r["channel"] == c for r in first)]]; github(rows); print(f"{len(rows)} packages today")
        return 0
    if a == ["tally"]: return tally(json.loads(os.environ.get("PACKAGES") or "[]"))
    if a == ["status"]:
        for c in CHANNELS: print(f"  {c:<18} {len(waiting(c))} to draw, {len(r2.listing(f'queue/{c}/'))} approved and waiting, {len(r2.listing(f'posted/{c}/'))} posted; {keep(c)} a day")
        print(f"  {sum(k.endswith('.mp4') for k, _, _ in r2.listing('clips/'))} finished clips kept. {r2.used() / 1e9:.2f} of {r2.ROOM / 1e9:.0f} GB used."); return 0
    if a[:1] == ["pack"] and len(a) == 2:
        import fetch_vault
        return 0 if fetch_vault.send(a[1]) else 1
    sys.exit(__doc__)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try: sys.exit(main(sys.argv[1:]))
    except r2.R2Error as x: sys.exit(f"The vault did not answer: {x}")
