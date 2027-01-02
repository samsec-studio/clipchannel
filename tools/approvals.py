"""Approve from your phone. A clip from the vault goes into the publisher's queue in R2; Cloudflare posts it in the next free slot. Then the older way: A held clip waits, encrypted, in the repository's cloud-drop release; notify.hold() puts it there.
One clip goes out three times (user, 2026-12-31): TikTok in its slot, Instagram two hours later (both the Worker), YouTube four hours after TikTok (youtube_lane below: it waits in youtube/ until TikTok has the clip, then it is uploaded with that very time).
Since 2027-01-01 the Worker answers every tap at once (cloudflare/drip-publisher/src/taps.js) and puts a vault clip into the queues itself. What needs Python it leaves in inbox/ in the vault, and poll() reads that first: notes for the harvester, /learn, clips held in the release. Only while the Worker does not listen (TAPS = "off") are the taps read from Telegram here, as before (telegram_approvals.yml, every 15 minutes at best).
It also posts on Instagram when that login is set up, and on TikTok through Zernio (tiktok_publisher.py). Nothing is uploaded unless the repository variable UPLOAD is true.
"/studio" answers with a button that opens the Mini App (the Worker clip-drip, /studio). "/learn doomroast" (or lumacue, nearr) and then a forwarded 10/10 video or a link: tools/reference_learner.py learns its pace, length and framing.
While PREVIEW_ONLY is on (it is, until the repository variable says "false"; user, 2026-12-31) a tap on Approve only notes that the clip was good: nothing is uploaded, scheduled or queued.
Reject writes the source, the search and the reason into the list of tools/patterns.py, which the harvesters read; the reason buttons under a rejected clip make it exact.
Build logs are public: nothing here prints a title, a link or a name."""
import json, os, re, subprocess, sys, tarfile, tempfile, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import batch, hook_lab, instagram_publisher as insta, notify, patterns, r2, series, tiktok_publisher as tiktok, youtube_scheduler as yts
KEEP_DAYS = 14                                             # a clip nobody approved is removed after this
SHORT = {"channel_doomroast": "doomroast", "channel_lumacue": "lumacue", "channel_nearr": "nearr"}

def api(method, **body):
    url = f"https://api.telegram.org/bot{notify.setting('TELEGRAM_BOT_TOKEN')}/{method}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=60) as r: return json.loads(r.read()).get("result")
    except Exception as x: print(f"Telegram: {method} did not work ({type(x).__name__})"); return None      # the address holds the token

def fetch(vid, folder):
    notify.gh("download", notify.RELEASE, "--pattern", f"pending_{vid}.enc", "--dir", str(folder))
    notify.crypt(folder / f"pending_{vid}.enc", folder / "clip.tar", decrypt=True)
    with tarfile.open(folder / "clip.tar") as t:                                              # only these two names are ever read
        (folder / "video.mp4").write_bytes(t.extractfile("video.mp4").read()); meta = json.loads(t.extractfile("meta.json").read())
    return folder / "video.mp4", meta

def tapped(vid): return (r2.get_json(f"taps/{vid}.json") or {}) if r2.ready() else {}      # what the Worker or queue() noted about this clip: {"at", "done"} or {"at", "no"}

def remove(name):
    try: notify.gh("delete-asset", notify.RELEASE, name, "--yes")
    except (subprocess.CalledProcessError, OSError): print("a waiting clip could not be removed")

def approve(vid, message):
    """What happened: "queued", or why not (the button then stays, to be tapped again). In preview it is never called, and every publisher refuses on its own as well."""
    chat = message["chat"]["id"]
    def say(text): api("sendMessage", chat_id=chat, text=text, reply_to_message_id=message["message_id"])
    if os.environ.get("UPLOAD") != "true": say("Got your approval, but uploading is switched off. Set the repository variable UPLOAD to true, then tap again."); return "uploading is off"
    if not yts.TOKEN.exists(): say("No YouTube login for @nearr.couples yet (secrets YT_CLIENT_SECRETS and YT_TOKEN_NEARR). Add them, then tap again."); return "no login"
    done = any(v.get("file") == vid for v in yts.history()["videos"]); drips = r2.ready(); ig = drips or bool(insta.account("channel_nearr"))           # never the same clip twice
    if not done or (ig and not any(p["file"] == vid for p in yts.history().get("instagram", []))):
        with tempfile.TemporaryDirectory() as d:
            try:
                video, meta = fetch(vid, Path(d))
                if meta.get("channel", "channel_nearr") != "channel_nearr": raise RuntimeError("this clip belongs to another account")
                tag = series.tag(vid, "channel_nearr", meta.get("series"))
                if not done and not drips: yts.upload(video, series.title(meta.get("youtube_title") or meta["title"], tag), hook_lab.with_search(series.under(meta["description"], tag), meta.get("search"), 4800), ["couples", "shorts"], at="next", niche="couples_meme", comment=meta.get("comment"), extra={"file": vid, "channel": "channel_nearr"}, features=meta.get("features")); done = True
                if drips:                                                   # the vault is set up: Instagram gets it in the next free slot, not all at once
                    r2.put(f"clips/{vid}.mp4", insta.ready_copy(video, d)); queue(vid, "channel_nearr", hook_lab.caption(meta), None, {**(meta.get("features") or {}), "kind": "couples"}, meta.get("comment"), meta.get("series"), meta.get("tiktok"), meta.get("search"), held_youtube(meta, "couples_meme", ["couples", "shorts"])); done = True
                elif ig: insta.post_once(video, series.under(hook_lab.caption(meta), tag), "channel_nearr", vid, yts, comment=meta.get("comment"))
            except (subprocess.CalledProcessError, RuntimeError, OSError, KeyError, AttributeError, ValueError, tarfile.TarError) as x:
                why = f": {str(x)[:200]}" if isinstance(x, RuntimeError) else " (it may have expired)"
                say(("YouTube is queued, but Instagram did not post" + why + ". Tap again to retry Instagram.") if done else ("This one could not be queued" + why + ".")); return f"failed ({type(x).__name__})"
    where = "TikTok first, Instagram 2 hours later, YouTube 4 hours after TikTok." if drips and tiktok.ready("channel_nearr") else "Instagram in the next free slot, YouTube 2 hours later: post TikTok by hand." if drips else "YouTube queued, Instagram posted: post TikTok by hand." if ig else "YouTube only: post TikTok and Instagram by hand."
    api("editMessageCaption", chat_id=chat, message_id=message["message_id"], caption=(f"✅ Approved & Queued for Publishing\n{where}\n\n" + message.get("caption", ""))[:1024])
    remove(f"pending_{vid}.enc"); return "queued"

AFTER_TIKTOK, AFTER_INSTAGRAM = 240, 120                    # minutes until YouTube; Instagram's own two hours: AFTER_TIKTOK in the Worker (src/index.js)
NICHE = {"channel_doomroast": "streamer_hype", "channel_lumacue": "cinematic_drama", "channel_nearr": "couples_meme"}
def for_youtube(clip):
    """What YouTube needs of a clip from the vault."""
    if clip.get("youtube"): return clip["youtube"]                 # a clip of notify.hold
    sport = clip.get("kind") in ("football_aura", "sport_aura", "cinema_landscape_90"); return {"title": clip.get("youtube_title") or clip.get("title") or "", "description": clip["caption"], "tags": ["shorts"], "niche": "football_aura" if sport else NICHE.get(clip["channel"], "mixed")}

def queue_youtube(vid, channel, yt, features, comment, tag, search, stamp):
    """The clip in YouTube's own waiting line (youtube/), when that account has a login. Never twice."""
    if not yt or not login(channel) or os.environ.get("UPLOAD") != "true" or any(v.get("file") == vid for v in yts.history()["videos"]) or any(k.endswith(f"_{vid}.json") for k, _, _ in r2.listing(f"youtube/{channel}/")): return
    r2.put_json(f"youtube/{channel}/{stamp:%Y%m%dT%H%M%S}_{vid}.json", {"id": vid, "channel": channel, "title": series.title(yt["title"], tag), "description": hook_lab.with_search(series.under(yt["description"], tag), search, 4800), "tags": [*yt.get("tags", []), *(search or [])][:15], "niche": yt.get("niche") or "mixed", "comment": comment, "features": features or {}, "search": search or [], "approved": f"{stamp:%Y-%m-%dT%H:%M:%SZ}"})

def youtube_time(vid, channel, now):
    """(when, TikTok's slot) of a waiting YouTube clip, or None while TikTok still has it before it."""
    slot = lambda q: q.get("launch") or q.get("slot"); at = lambda q, m: max(datetime.fromisoformat(q["posted"].replace("Z", "+00:00")) + timedelta(minutes=m), now + timedelta(minutes=20))
    if q := r2.get_json(f"published/tiktok/{channel}/{vid}.json"): return at(q, AFTER_TIKTOK), slot(q)
    if q := r2.get_json(f"posted/{channel}/{vid}.json"): return at(q, AFTER_INSTAGRAM), slot(q)      # TikTok did not take it: two hours after Instagram
    if any(k.endswith(f"_{vid}.json") for lane in ("tiktok", "queue") for k, _, _ in r2.listing(f"{lane}/{channel}/")): return None
    return datetime.fromisoformat(yts.next_slot(yts.history(), now).replace("Z", "+00:00")), None      # neither of them took it

def youtube_room(channel, when):
    """The time, moved to the same hour of a later day while the account has its posts for that day already (vault.ramp: 2 a day in the warm-up, then 7 for Doomroast and 5 for the others)."""
    import vault
    day = lambda t: f"{t + timedelta(hours=1):%Y-%m-%d}"; taken = [day(datetime.fromisoformat(q["posted"].replace("Z", "+00:00"))) for q in (r2.get_json(k) for k, _, t in r2.listing(f"published/youtube/{channel}/") if t > datetime.now(timezone.utc) - timedelta(days=30)) if q and q.get("posted")]
    while taken.count(day(when)) >= vault.ramp(channel, when): when += timedelta(days=1)
    return when

def youtube_lane(now=None):
    """Uploads the clips whose time is known; YouTube itself makes them public then. Returns how many."""
    if os.environ.get("UPLOAD") != "true" or notify.preview_only() or not r2.ready(): return 0
    now = now or datetime.now(timezone.utc); done = 0
    for key, _, _ in sorted(r2.listing("youtube/")):
        q = r2.get_json(key); channel = q["channel"]; vid = q["id"]
        if q.get("sending") or q.get("tries", 0) >= 6:                      # a run that died in the middle, or refused six times: it may be up already, so nobody tries again
            r2.put_json(f"failed/youtube/{channel}/{vid}.json", q); r2.delete(key); print("youtube: one clip was given up: look at the channel first"); continue
        when = youtube_time(vid, channel, now)
        if not when or not login(channel): continue
        before = yts.TOKEN; yts.TOKEN = login(channel); r2.put_json(key, {**q, "sending": True})
        try:
            with tempfile.TemporaryDirectory() as d: yts.upload(r2.get(f"clips/{vid}.mp4", Path(d) / "video.mp4"), q["title"], q["description"], q["tags"], at=f"{youtube_room(channel, when[0]):%Y-%m-%dT%H:%M:%S}+00:00", niche=q["niche"], comment=q.get("comment"), extra={"file": vid, "channel": channel, "search": q.get("search"), **({"launch": when[1]} if when[1] else {})}, features=q.get("features"))
        except (RuntimeError, OSError) as x:
            if re.search(r"quota|uploadLimit|rateLimit|dailyLimit|\bsaid 429\b", str(x), re.I): r2.put_json(key, q); print("youtube: the day's limit is reached, it waits for tomorrow")      # not one of its six tries
            elif re.search(r"\bsaid 4\d\d\b", str(x)): r2.put_json(key, {**q, "tries": q.get("tries", 0) + 1}); print("youtube: refused, it stays in line")      # a full quota or a login: nothing was uploaded
            else: print(f"youtube: stopped in the middle ({type(x).__name__})")
            continue
        finally: yts.TOKEN = before
        r2.delete(key); done += 1
        if not any(k.endswith(f"_{vid}.json") for lane in ("tiktok", "queue") for k, _, _ in r2.listing(f"{lane}/{channel}/")): r2.delete(f"clips/{vid}.mp4"); r2.delete(f"clips/{vid}.json")
    if done: print(f"youtube: {done} uploaded, public four hours after TikTok")
    return done

def queue_tiktok(vid, channel, caption, cover, features, stamp):
    """The same clip in TikTok's own queue (tiktok/), when that account is set up at Zernio. Never twice."""
    if not tiktok.ready(channel) or r2.exists(f"published/tiktok/{channel}/{vid}.json") or any(k.endswith(f"_{vid}.json") for k, _, _ in r2.listing(f"tiktok/{channel}/")): return
    r2.put_json(f"tiktok/{channel}/{stamp:%Y%m%dT%H%M%S}_{vid}.json", {"id": vid, "channel": channel, "caption": caption[:tiktok.MOST_LETTERS], "thumb_offset": int(cover or 0), "features": features or {}, "approved": f"{stamp:%Y-%m-%dT%H:%M:%SZ}"})

def queue(vid, channel, caption, cover, features=None, comment=None, part=None, tik=None, search=None, yt=None):
    """Puts a finished clip (clips/<id>.mp4 in the vault) at the end of its account's queue, for TikTok, Instagram and, with yt, YouTube. Never twice. tik: the first line written for TikTok; search: what people type to find it (hook_lab.search)."""
    if notify.preview_only(): return "in preview: nothing is queued"
    if r2.exists(f"posted/{channel}/{vid}.json"): return "already posted"
    if any(k.endswith(f"_{vid}.json") for k, _, _ in r2.listing(f"queue/{channel}/")): return "already in the queue"
    if tapped(vid).get("done"): return "already scheduled"       # also one that failed later: it is never tried again by itself
    tag = series.tag(vid, channel, part); now = datetime.now(timezone.utc)      # here and not earlier: only a clip that really goes out gets a number
    queue_youtube(vid, channel, yt, features, comment, tag, search, now); queue_tiktok(vid, channel, hook_lab.with_search(series.under(tiktok.words(tik, caption), tag), search, tiktok.MOST_LETTERS), cover, features, now)      # before Instagram's: when the vault fails between the two, the next tap adds what is missing
    caption = series.under(caption, tag); r2.put_json(f"queue/{channel}/{now:%Y%m%dT%H%M%S}_{vid}.json", {"id": vid, "channel": channel, "caption": caption[:2200], "thumb_offset": int(cover or 0), "features": features or {}, **({"comment": comment[:300]} if comment else {}), "approved": f"{now:%Y-%m-%dT%H:%M:%SZ}"}); r2.put_json(f"taps/{vid}.json", {"at": f"{now:%Y-%m-%dT%H:%M:%S}", "done": True}); return "queued"

def drip(vid, message):
    """A tap under a clip from the vault."""
    chat = message["chat"]["id"]; say = lambda text: api("sendMessage", chat_id=chat, text=text, reply_to_message_id=message["message_id"])
    try:
        clip = r2.get_json(f"clips/{vid}.json")
        if not clip: say("This clip is not in the vault any more (clips are kept 14 days)."); return "gone"
        if clip["channel"] not in insta.channels(): say("This clip belongs to no app channel, so it is never posted."); return "not allowed"
        got = queue(vid, clip["channel"], clip["caption"], clip["thumb_offset"], clip.get("features"), clip.get("comment"), clip.get("series"), clip.get("tiktok"), clip.get("search"), for_youtube(clip))
    except (r2.R2Error, KeyError, ValueError) as x: say("The vault did not answer. Tap again in a few minutes."); return f"failed ({type(x).__name__})"
    if got == "queued": api("editMessageCaption", chat_id=chat, message_id=message["message_id"], caption=(f"✅ In the queue: {'TikTok in the next free slot, Instagram 2 hours later' if tiktok.ready(clip['channel']) else 'Instagram in the next free slot'}{', YouTube 4 hours after TikTok' if login(clip['channel']) and os.environ.get('UPLOAD') == 'true' else ''}.\n\n" + message.get("caption", "").replace("FOR REVIEW, not posted", "approved"))[:1024])
    else: say(f"This one is {got}.")
    return got

def login(channel):
    """The YouTube login file of exactly this account, or None. A clip never goes out through another account's login."""
    own = yts.ROOT / f"credentials/token_{SHORT[channel]}.json"
    return own if own.exists() else yts.TOKEN if channel == "channel_nearr" and yts.TOKEN.exists() else None

def one(vid, message):
    """A tap under a single held clip of any account: the same as in the batch, at the next free time."""
    chat = message["chat"]["id"]; say = lambda text: api("sendMessage", chat_id=chat, text=text[:4000], reply_to_message_id=message["message_id"])
    if os.environ.get("UPLOAD") != "true": say("Got your approval, but uploading is switched off. Set the repository variable UPLOAD to true, then tap again."); return "uploading is off"
    if vid not in batch.pending_vids(): say("This one was already handled, or it has expired."); return "gone"
    got = schedule_one(vid, yts.next_slot(yts.history()), 0)
    if " @ " not in got: say(got); return "not scheduled"
    api("editMessageCaption", chat_id=chat, message_id=message["message_id"], caption=(f"✅ Approved: {got}\n\n" + message.get("caption", "").replace("FOR REVIEW, not posted", "approved"))[:1024]); return "queued"

def held_youtube(meta, niche, tags): return {"title": meta.get("youtube_title") or meta.get("title", ""), "description": meta.get("description", ""), "tags": tags, "niche": niche}

def schedule_one(vid, when, index):
    """Schedule one pending clip to its channel's YouTube + Instagram + TikTok at the UTC time <when>.
    Reads the clip's own meta: meta['channel'] (default channel_nearr) and meta['niche'] (default couples_meme).
    Returns a short status string. Never raises."""
    with tempfile.TemporaryDirectory() as d:
        try: video, meta = fetch(vid, Path(d))
        except (subprocess.CalledProcessError, RuntimeError, OSError, KeyError, tarfile.TarError) as x:
            return f"skipped (could not read, {type(x).__name__})"
        channel = meta.get("channel", "channel_nearr")
        if channel not in SHORT: return "not scheduled (this clip belongs to no app channel)"
        niche = meta.get("niche", "couples_meme"); tags = meta.get("tags") or [niche.split("_")[0], "shorts"]
        caption = hook_lab.caption(meta)
        done, bad = [], []; tag = series.tag(vid, channel, meta.get("series")) if login(channel) or r2.ready() or insta.account(channel) else ""
        if any(v.get("file") == vid for v in yts.history()["videos"]): pass
        elif not login(channel): bad.append("no YouTube login")
        elif r2.ready(): done.append("YouTube 4 hours after TikTok")                # it waits in youtube/ (queue below)
        else:
            before = yts.TOKEN; yts.TOKEN = login(channel)
            try: yts.upload(video, series.title(meta.get("youtube_title") or meta.get("title", ""), tag), hook_lab.with_search(series.under(meta.get("description", ""), tag), meta.get("search"), 4800), tags, at=when, niche=niche, comment=meta.get("comment"), extra={"file": vid, "channel": channel}, features=meta.get("features")); done.append("YouTube")
            except RuntimeError as x: return f"{channel}: YouTube failed ({str(x)[:80]}), it stays in the batch"
            finally: yts.TOKEN = before
        if (r2.ready() or insta.account(channel)) and not any(p.get("file") == vid for p in yts.history().get("instagram", [])):
            try:
                if r2.ready(): r2.put(f"clips/{vid}.mp4", insta.ready_copy(video, d)); queue(vid, channel, caption, None, {**(meta.get("features") or {}), "kind": niche}, meta.get("comment"), meta.get("series"), meta.get("tiktok"), meta.get("search"), held_youtube(meta, niche, tags)); done.append("TikTok in the next free slot, Instagram 2 hours later" if tiktok.ready(channel) else "Instagram in the next free slot")
                else: insta.post_once(video, series.under(caption, tag), channel, vid, yts, comment=meta.get("comment")); done.append("Instagram")
            except (subprocess.CalledProcessError, RuntimeError, OSError, KeyError, ValueError) as x: bad.append(f"Instagram failed ({type(x).__name__})")
        if tiktok.fallback() and tiktok.key_for(channel) and vid not in yts.history().get("tiktok", []):
            st = tiktok.schedule(video, f"{(meta.get('tiktok') or meta.get('title', caption))[:110]} {meta.get('music_tag', '')}".strip()[:150], channel, when)
            if st == "scheduled": h = yts.history(); h.setdefault("tiktok", []).append(vid); yts.save(h); done.append("TikTok")
            else: bad.append(f"TikTok {st}")
        said = f"{channel}: " + ", ".join(done + bad)
        if not done: return said + ". Nothing was scheduled, so it stays in the batch"
        remove(f"pending_{vid}.enc"); return f"{said} @ {'its next slots' if r2.ready() else when}"

def approve_all(message, quiet=False):
    """quiet: the Worker has scheduled the vault clips and said so; only held clips of the release are left. Schedule every pending clip that was not skipped, each at the next staggered WAT slot."""
    chat = message["chat"]["id"]
    def say(t): api("sendMessage", chat_id=chat, text=t[:4000], reply_to_message_id=message["message_id"])
    if os.environ.get("UPLOAD") != "true":
        say("Got it, but uploading is off. Set the repository variable UPLOAD to true, then tap again."); return "uploading is off"
    skipped = batch.read_skips(); vids, vault = [[v for v in found if v not in skipped] for found in (batch.pending_vids(), batch.vault_vids())]
    if quiet: vault = []
    if not vids and not vault:
        if quiet: return "nothing held in the release"
        say("Nothing to schedule (every clip was skipped or already handled)."); return "nothing to do"
    lines = []
    for i, vid in enumerate(vids):
        lines.append(schedule_one(vid, batch.slot_for(i), i))
    for vid in vault:                                      # already in the vault with a cover: only the queue of Instagram and TikTok
        try:
            clip = r2.get_json(f"clips/{vid}.json")
            if clip and clip.get("unseen"): continue
            got = queue(vid, clip["channel"], clip["caption"], clip["thumb_offset"], clip.get("features"), clip.get("comment"), clip.get("series"), clip.get("tiktok"), clip.get("search"), for_youtube(clip)) if clip and clip["channel"] in SHORT else "not in the vault any more"
            lines.append(f"{clip['channel'] if clip else 'vault clip'}: Instagram, {got}")
        except (r2.R2Error, KeyError, ValueError) as x: lines.append(f"vault clip: failed ({type(x).__name__}), it stays in the batch")
    say("✅ Batch scheduled:\n" + "\n".join(f"  • {l}" for l in lines) + "\n(Post anything missing here by hand.)")
    if quiet: return "batch scheduled"
    try: api("editMessageReplyMarkup", chat_id=chat, message_id=message["message_id"], reply_markup={"inline_keyboard": []})
    except Exception: pass                                 # noqa: BLE001
    return "batch scheduled"

def note(vid, **what):
    """The tap goes into the list the harvesters read. The entry, or None when the vault did not answer."""
    try: return patterns.tell(vid, **what)
    except (r2.R2Error, KeyError, ValueError) as x: print(f"the tap could not be written down ({type(x).__name__})"); return None

def plain(message):
    """The caption without what an earlier tap wrote on top."""
    return re.sub(r"\A(?:[✅❌⏳][^\n]*\n)+\n", "", message.get("caption", ""))

def like(vid, message):
    """Approve while nothing may be posted (PREVIEW_ONLY), or under a clip that is never posted: its source gets a good mark."""
    got = note(vid, liked=True); why = "Preview mode: nothing is posted." if notify.preview_only() else "This kind of clip is never posted by the engine."
    api("editMessageCaption", chat_id=message["chat"]["id"], message_id=message["message_id"], caption=(f"✅ Approved. {why}" + (" I look for more like it." if got else " (The vault did not answer, so it could not be noted.)") + "\n\n" + plain(message))[:1024],
        reply_markup={"inline_keyboard": [[{"text": "❌ Reject after all", "callback_data": f"reject:{vid}"}]]}); return "liked"

def unqueue(vid):
    """A rejected clip leaves every lane again, as stop() in the Worker. Whether it was in one."""
    if not r2.ready(): return False
    try:
        L = [k for lane in ("tiktok/", "youtube/", "queue/") for k, _, _ in r2.listing(lane) if k.endswith(f"_{vid}.json")]
        for k in L: r2.delete(k)
        r2.put_json(f"taps/{vid}.json", {"at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%S}", "no": True}); return bool(L)
    except r2.R2Error: print("the queues did not answer"); return False

def reject(vid, message, reason=None):
    """Reject: out of the batch, and its source, search and reason are noted. Then the buttons ask for the reason."""
    batch.add_skip(vid); out = unqueue(vid); got = note(vid, reason=reason); R = patterns.rules()["reasons"]; said = R[got["reason"]]["label"] if got else ""
    L = [{"text": q["label"], "callback_data": f"why:{vid}:{k}"} for k, q in R.items() if k != "unsaid"]
    head = "❌ Rejected" + (f": {said}." if reason and got else f". My guess: {said}. Tap the real reason below." if got and got["reason"] != "unsaid" else ". Tap the reason below." if got else ", but the vault did not answer. Tap a reason to try again.") + (" It is out of the queue." if out else "")
    api("editMessageCaption", chat_id=message["chat"]["id"], message_id=message["message_id"], caption=(f"{head}\n\n" + plain(message))[:1024], reply_markup={"inline_keyboard": [] if reason and got else [L[i:i + 2] for i in range(0, len(L), 2)]})
    return "rejected" + (" with a reason" if reason else "")

LEARN = re.compile(r"/learn(?:@\w+)?(?:\s+(doomroast|lumacue|nearr))?(?:\s+(https://\S+))?\s*", re.I); OPEN_FOR = 1800      # after "/learn <account>", videos and links of the next half hour are references

def lesson(m):
    """A message from your own chat. True when it had to do with /learn."""
    import reference_learner as learner
    chat = m["chat"]["id"]; said = (m.get("text") or m.get("caption") or "").strip(); say = lambda t: api("sendMessage", chat_id=chat, text=t, reply_to_message_id=m["message_id"])
    clip = lambda q: q.get("video") or (q.get("document") if str((q.get("document") or {}).get("mime_type", "")).startswith("video/") else None); film = clip(m); hit = LEARN.fullmatch(said); link = hit[2] if hit else said if learner.SITES.fullmatch(said) else None
    if not hit and not film and not link: return False
    if not r2.ready():
        if hit: say("Learning needs the R2 vault: add the three R2 secrets on GitHub first (CLOUDFLARE_SETUP.md).")
        return bool(hit)
    if hit and not hit[1]: say("Which account? Send /learn doomroast, /learn lumacue or /learn nearr, then forward your 10/10 videos."); return True
    if hit:
        channel = f"channel_{hit[1].lower()}"; film = film or clip(m.get("reply_to_message") or {})
        r2.put_json("state/learn.json", {"channel": channel, "until": m["date"] + OPEN_FOR})
        if not film and not link: say(f"🎓 Ready to learn for {hit[1].lower()}. Forward your 10/10 videos now (up to 20 MB each), or send TikTok, Instagram or YouTube links. This stays open for 30 minutes."); return True
    else:
        now = r2.get_json("state/learn.json") or {}
        if m["date"] > now.get("until", 0): return False                   # an ordinary message
        channel = now["channel"]
    if film and film.get("file_size", 0) > learner.TELEGRAM: say("Bots may only download 20 MB. Send its link, or put the file in references/ on your PC and run tools/reference_learner.py."); return True
    learner.ask(channel, m, file_id=film["file_id"] if film else None, link=None if film else link)
    say("Got it. I will measure it and tell you what I learned." if film else "Got it. Your PC reads the link at its next daily fetch, and I will tell you what I learned."); return True

def studio(m):
    """The button that opens the Mini App. Its address is a secret of the repository (STUDIO_URL), because the code is public."""
    url = notify.setting("STUDIO_URL"); say = lambda t, **more: api("sendMessage", chat_id=m["chat"]["id"], text=t, reply_to_message_id=m["message_id"], **more)
    if not re.fullmatch(r"https://[\w.-]+/studio", url): say("The dashboard has no address yet: add the secret STUDIO_URL on GitHub."); return
    say("📊 ClipChannel Studio: views, footage and the queue of all nine accounts.", reply_markup={"inline_keyboard": [[{"text": "Open Studio", "web_app": {"url": url}}]]})

def github(waiting):
    """Tells the next job whether there is a video to learn from."""
    f = os.environ.get("GITHUB_OUTPUT")
    if f: open(f, "a", encoding="utf-8").write(f"learn={'true' if waiting else 'false'}\n")

def prune():
    try: assets = json.loads(notify.gh("view", notify.RELEASE, "--json", "assets"))["assets"]
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError): return
    old = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
    for a in assets:
        if a["name"].startswith("pending_") and datetime.fromisoformat(a["createdAt"].replace("Z", "+00:00")) < old: remove(a["name"])

def first_comments():
    """The waiting questions go under the YouTube videos that are public by now, each through its own account."""
    if os.environ.get("UPLOAD") != "true" or notify.preview_only(): return
    for channel in dict.fromkeys(v.get("channel", "channel_nearr") for v in yts.history()["videos"] if v.get("comment_state") == "waiting"):
        if channel not in SHORT or not login(channel): continue
        before = yts.TOKEN; yts.TOKEN = login(channel)
        try: yts.comments(channel)
        except (RuntimeError, OSError, KeyError, ValueError) as x: print(f"comments: {type(x).__name__}")
        finally: yts.TOKEN = before

def inbox():
    """What the Worker left for Python, oldest first: {"note", "vid", "reason"}, {"all", "message"} or a whole {"update"}. Each is deleted before it is acted on, so never twice."""
    if not r2.ready(): return
    try: L = sorted(k for k, _, _ in r2.listing("inbox/"))
    except r2.R2Error: print("the inbox did not answer"); return
    for key in L:
        try: q = r2.get_json(key); r2.delete(key)
        except (r2.R2Error, ValueError) as x: print(f"one tap stays in the inbox ({type(x).__name__})"); continue
        if q: yield q

def updates():
    """(what Telegram sent, whether the Worker has answered it): from the inbox, then from Telegram itself while the Worker does not listen."""
    for q in inbox():
        if q.get("note"): note(q["vid"], **({"liked": True} if q["note"] == "like" else {"reason": q.get("reason")})); held_out(q); print(f"noted: {q['note']}", flush=True)
        elif q.get("all"): print("in preview: nothing is posted" if notify.preview_only() else approve_all(q["message"], quiet=True), flush=True)
        elif q.get("update"): yield q["update"], True
    info = api("getWebhookInfo")
    if isinstance(info, dict) and info.get("url"): return                      # Telegram refuses getUpdates then
    only = {"allowed_updates": ["callback_query", "message"], "timeout": 0}
    for u in api("getUpdates", **only) or []:
        api("getUpdates", offset=u["update_id"] + 1, limit=1, **only); yield u, False      # marked as read first: never acted on twice

def held_out(q):
    """A rejected clip that is held in the release must not come along with "Approve & Schedule All"."""
    if q["note"] == "reject" and q["vid"] in batch.pending_vids(): batch.add_skip(q["vid"])

def poll():
    if not notify.ready(): print("Telegram is not set up."); return 0
    taps = 0; lessons = False
    for u, answered in updates():
        said = u.get("message") or {}
        if str(said.get("chat", {}).get("id")) in notify.team():
            if re.fullmatch(r"/studio(?:@\w+)?\s*", said.get("text") or "", re.I): studio(said); print("studio"); continue
            try: lessons = lesson(said) or lessons
            except (r2.R2Error, KeyError, ValueError) as x: api("sendMessage", chat_id=said["chat"]["id"], text="The vault did not answer. Send it again in a few minutes."); print(f"learn: {type(x).__name__}")
            continue
        q = u.get("callback_query") or {}; m = re.fullmatch(r"(approve|drip|skip|one|like|reject|why):([0-9a-f]{16})(?::([a-z]{1,12}))?|(approve_all):(\w{1,32})", q.get("data", "")); message = q.get("message") or {}
        if not m or str(message.get("chat", {}).get("id")) not in notify.team(): continue      # only you and your helpers can approve
        if not answered: api("answerCallbackQuery", callback_query_id=q["id"], text="Received")
        do, vid = m[1] or m[4], m[2]
        if do in ("skip", "reject", "why"): said = reject(vid, message, m[3] if do == "why" and m[3] in patterns.rules()["reasons"] else None)      # "skip": the button of older messages
        elif do == "approve_all": said = "in preview: nothing is posted" if notify.preview_only() else approve_all(message)
        elif do == "like" or notify.preview_only(): said = like(vid, message)
        else: note(vid, liked=True); said = {"drip": drip, "approve": approve, "one": one}[do](vid, message)
        print(said, flush=True); taps += 1
    if r2.ready():
        import reference_learner
        try: github(any("file_id" in q for q in r2.get_json(reference_learner.QUEUE) or []))
        except (r2.R2Error, ValueError): pass
    try: youtube_lane()
    except (r2.R2Error, KeyError, ValueError) as x: print(f"youtube: {type(x).__name__}")
    first_comments(); prune(); print(f"{taps} approvals handled"); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(poll())
