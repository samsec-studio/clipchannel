"""Links the owner sent to the bot with /drop (user, 2027-01-01): queue/drops/ in the vault, written by the Worker (cloudflare/drip-publisher/src/drop.js). Every job of harvest_vault.yml takes its own kind before anything else.
   python tools/drops.py packs|twitch|reddit|youtube      on GitHub only
  packs    Mega, MediaFire, Google Drive, Dropbox files, Pixeldrain: directly, never through a proxy; the rest of a large folder stays on the list of links (state/mega_sources.json) for later runs
  youtube  up to three moments of one video or stream, through the free tunnel; Doomroast only, like Twitch clips and Reddit posts
A dropped link comes first, but it passes the same checks as everything else: size, marks, story, limits. An item is deleted when its footage lies in the vault or was refused for good; what only failed for the moment gets three tries.
What became of it stands in state/drops_done.json (the bot's /drop without a link shows the last five). Lines that start with "drops:" hold numbers only: the links are keys and the log is public."""
import collections, json, os, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import r2
QUEUE, DONE, TRIES = "queue/drops/", "state/drops_done.json", 3
SERVICE = {"packs": "pack", "twitch": "twitch", "reddit": "reddit", "youtube": "youtube"}; MINUTES = {"packs": 60, "twitch": 20, "reddit": 10, "youtube": 60}
CHANNELS = ("channel_doomroast", "channel_lumacue", "channel_nearr"); USUAL = {"channel_doomroast": "movie_action", "channel_lumacue": "movie", "channel_nearr": "kdrama"}
class Wait(Exception): "Not now (a limit, the network): it stays where it is, without losing a try. Its text, if any: why."

def waiting(service):
    """[(key, item)] of one kind, oldest first."""
    out = []
    for k, _, _ in sorted(r2.listing(QUEUE)):
        q = r2.get_json(k) if k.endswith(".json") else None
        if isinstance(q, dict) and q.get("service") == service and q.get("channel") in CHANNELS and isinstance(q.get("url"), str): out.append((k, q))
    return out

def kind_of(channel, files):
    """The kind of footage by the names of the files, else what the account usually takes."""
    import telethon_harvester as H
    n = collections.Counter(p[1] for f in files[:200] if (p := H.home(f["path"])) and p[1] in H.KINDS[channel])
    if n: return n.most_common(1)[0][0]
    got = H.sort([files[0]["path"]]).get(1); return got[1] if got and got[1] in H.KINDS[channel] else USUAL[channel]

def streamer(q):
    """(name, full name) the user picked on the Add page of the Mini App, or None. Only names of config/streamers.json count."""
    L = json.loads((ROOT / "config/streamers.json").read_text(encoding="utf-8"))["streamers"]; m = next((s for s in L if s["name"] == q.get("who")), None)
    return (m["name"], m.get("full") or m["name"]) if m else None

def packs(q):
    import mega_sources as M, tg_links
    link = tg_links.one(q["url"]); c = q["channel"]
    if not link: return "this kind of link cannot be read"
    try: files = tg_links.tree(link)
    except tg_links.Limit: raise Wait
    if not files: return "the link is dead, private or empty"
    one = not link[0].endswith("folder") or "/file/" in link[2]
    if c != "channel_doomroast" and (q.get("ends") or one and len(files) == 1) and (said := picked(q, c)): return said
    way = files[0]["path"].rpartition(" / ")[0].split(" / ")[0] or re.sub(r"\.\w{2,4}$", "", files[0]["name"]); e = {"channel": c, "name": way[:60] or "Scenes", "kind": kind_of(c, files), "link": list(link), "ok": [], "page": "drop"}
    if c != "channel_doomroast":                                            # the packs of a folder that are left come in later runs
        L = r2.get_json(M.LIST) or []
        if all(tuple(x["link"][:2]) != tuple(link[:2]) for x in L): r2.put_json(M.LIST, [*L, e])
    M.run(25, [e]); got = M.LAST
    if got["arcs"]: return f"{got['arcs']} sets of scenes stored"
    if got["limit"]: raise Wait
    if got["failed"]: raise RuntimeError("it did not work this time")
    return "nothing stored: " + (", ".join(w for w, _ in got["why"].most_common(2)) or "no fitting video in it")

def picked(q, c):
    """An edit from the very files the owner picked: the first link is the film of the edit, up to two more (q["ends"]) bring hard cuts for its ending (tools/endings.py). "" when one file alone is better stored the usual way (sport)."""
    import endings, hosts, mega_sources as M, tg_links, fetch_vault as F
    urls = [q["url"], *[u for u in q.get("ends") or [] if isinstance(u, str)][:2]]; E = []; name = lambda i: f"file {i}: " if len(urls) > 1 else ""
    for i, u in enumerate(urls, 1):                                        # all of them are looked at before anything is downloaded
        link = tg_links.one(u)
        if not link: return f"nothing stored: {name(i)}this kind of link cannot be read"
        try: L = tg_links.tree(link)
        except tg_links.Limit: raise Wait
        if not L: return f"nothing stored: {name(i)}the link is dead, private or empty"
        if len(L) != 1: return f"nothing stored: {name(i)}it is a folder, send the link of the one file in it"
        f = L[0]; f = f if f.get("media") or link[0].startswith("mega") else {**f, "media": hosts.measure(f["link"])}; kind = kind_of(c, [f])
        if kind == "sport":
            if len(urls) == 1: return ""
            kind = USUAL[c]
        e = {"channel": c, "name": re.sub(r"\.\w{2,4}$", "", f["name"])[:60] or "Scenes", "kind": kind, "link": list(link), "ok": [], "page": "drop", "files": [f]}
        if why := M.no(f, e): return f"nothing stored: {name(i)}{why}"
        E.append(e)
    vids = [M.number(e["files"]) for e in E]; had = len(F.SENT)
    for i, (e, v) in enumerate(zip(E, vids), 1):
        if endings.arcs(c, v): continue                                    # its shots lie in the vault already
        M.run(25, [e]); got = M.LAST
        if got["arcs"]: continue
        if got["limit"]: raise Wait
        if got["failed"]: raise RuntimeError("it did not work this time")
        return f"nothing stored: {name(i)}" + (", ".join(w for w, _ in got["why"].most_common(2)) or "no fitting scenes in it")
    key, why = endings.make(c, vids)
    if key: return f"1 edit stored{f' from {len(vids)} files' if len(vids) > 1 else ''}"
    if not F.for_good(why): raise RuntimeError(why)
    return f"nothing stored as an edit, but the scenes lie in the vault: {why}"

def twitch(q):
    import fetch_vault as F
    m = F.one_clip(q["url"], streamer(q)); F.twitch([m]); return said(F)
def couple(q, F):
    """A YouTube link for NEARR or Lumacue (user, 2027-01-02): one short edit from it. Through the free tunnel that is 720 lines, which is enough here."""
    import kdrama, outcome, quality_gate as G
    cfg = json.loads((Path(__file__).resolve().parents[1] / "config/sources.json").read_text(encoding="utf-8"))["kdrama_velocity"]; usual = G.rules
    G.rules = lambda: {**usual(), "min_height": 720, "min_kbps": usual()["chaos_kbps"]}
    try:
        brand = q["channel"].removeprefix("channel_"); plan, why = kdrama.plan(q["url"], cfg, brand, world=brand)
        if plan:
            p = Path(plan); p.write_text(json.dumps({**json.loads(p.read_text(encoding="utf-8")), "low": True}, ensure_ascii=False), encoding="utf-8")
            if F.send(p): F.stored(p); return "1 edit stored"
    finally: G.rules = usual
    if why and not F.for_good(why): raise RuntimeError(outcome.public(why))      # only trouble of the moment: the link keeps its place
    return "nothing stored: " + (outcome.public(why) if why else "it did not pass the checks")

def youtube(q):
    import fetch_vault as F, tube_proxy
    if not tube_proxy.on(): raise Wait("the free tunnel to YouTube is not up")
    if tube_proxy.full(1.0, 40e6): raise Wait("the data limit of today is reached")
    if q["channel"] != "channel_doomroast": return couple(q, F)
    F.TAKEN = F.PLACES = 0; F.WHY.clear(); F.diary()
    try: bad = F.streams([q["url"]], True, 3, who=streamer(q))
    finally: F.diary(save=True)
    if not F.TAKEN and (bad or F.WHY and F.tired(F.WHY[-1])): raise Wait("YouTube refused this machine today")                                     # the tunnel's address is refused today
    return said(F)
def said(F):
    import outcome
    if not F.TAKEN and (open_ := [w for w in F.WHY if not F.for_good(w)]): raise RuntimeError(outcome.public(open_[-1]))      # only trouble of the moment: the link keeps its place (2027-01-02: one was thrown away because YouTube had not answered)
    return f"{F.TAKEN} clip{'s' if F.TAKEN > 1 else ''} stored" if F.TAKEN else "nothing stored: " + (", ".join(dict.fromkeys(outcome.public(w) for w in F.WHY[-3:])) or "no strong moment found")

def reddit(q):
    import common, outcome, quality_gate, reddit_scout as S
    pid = str(q.get("ref") or ""); d = S.post(pid) if re.fullmatch(r"\w{4,10}", pid) else None
    if not d: return "Reddit does not know this post"
    v, video = S.video_of(d)
    if not video: return "the post has no video of its own on Reddit"
    if d.get("over_18"): return "the post is marked 18+"
    src = ROOT / f"source/reddit_{pid}.mp4"
    try:
        with outcome.listen(): S.bring(pid, "https://www.reddit.com" + d["permalink"], d); why = S.MUTE if not common.has_sound(src) else quality_gate.clean([src], check_file=True, **quality_gate.ease("reddit"))
        if why: return "nothing stored: " + outcome.public(why)
        entry = {"platform": "Reddit", "id": pid, "title": str(d.get("title") or "")[:140], "url": "https://www.reddit.com" + d["permalink"], "creator": "u/" + str(d.get("author") or "?"), "subreddit": d["subreddit"], "views": d.get("score", 0), "likes": d.get("score", 0), "score": d.get("score", 0), "comments": d.get("num_comments", 0), "duration": v.get("duration"), "height": v.get("height"), "posted": float(d.get("created_utc") or 0), "video": video, "judge": None, "raw": d, "drop": True}
        r2.put(f"{S.SHELF}{pid}.mp4", src); r2.put_json(f"{S.SHELF}{pid}.json", entry); return "the post is stored and is drawn next"
    except SystemExit as x: raise RuntimeError(str(x)[:100]) from None      # the download did not work
    finally: [f.unlink(missing_ok=True) for f in (src, src.with_suffix(".info.json"))]

def tried(key, q, why):
    """The link waits on; the Worker tells the owner why it did not work this time (report() in drop.js)."""
    r2.put_json(key, {**q, "last": why[:120], "tried": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

def trend(keys, drawn):
    """New packages of a trend go before all others. In youtube_links.yml (TREND_DRAW) the first few are drawn at once: their keys go to the next job. Returns how many that are by now."""
    import vault
    now = keys[:max(0, int(os.environ.get("TREND_DRAW") or 0) - len(drawn))]; drawn += now
    if now: vault.put_first(now, True)
    if keys[len(now):]: vault.put_first(keys[len(now):], False)
    if now and (f := os.environ.get("GITHUB_OUTPUT")):
        with open(f, "a", encoding="utf-8") as o: o.write("first=" + json.dumps([{"key": k, "channel": k.split("/")[1]} for k in drawn]) + "\nany=true\n")      # the last line counts

def run(what):
    import auto_director as brain, visual_director
    L = sorted(waiting(SERVICE[what]), key=lambda q: not q[1].get("trend")); end = time.time() + 60 * float(os.environ.get("DROPS_MINUTES") or MINUTES[what]); done = stored = 0; drawn = []
    if not L: print(f"drops: {what}: none waiting"); return 0
    if not brain.awake(): [tried(k, q, "the free AI answers of today are used up") for k, q in L]; print(f"drops: {what}: {len(L)} wait, {brain.ASLEEP}"); return 0
    visual_director.LOOKS = 1                                              # as in every harvest: the finished video is looked at three times
    for i, (k, q) in enumerate(L):
        if time.time() > end: [tried(k, q, "there was no time left in this run") for k, q in L[i:]]; break
        sent = sys.modules["fetch_vault"].SENT if "fetch_vault" in sys.modules else []; had = len(sent)
        try: text = {"packs": packs, "twitch": twitch, "reddit": reddit, "youtube": youtube}[what](q)
        except Wait as x:
            tried(k, q, str(x) or "a limit of the day is reached")
            if what != "youtube": continue
            [tried(k, q, str(x)) for k, q in L[i + 1:]]; break             # each further question would only make YouTube's pause longer
        except Exception as x:                                             # one bad link never stops the others or the harvest after it
            q["tries"] = q.get("tries", 0) + 1; print(f"  a link failed ({type(x).__name__}), try {q['tries']}", flush=True)
            import outcome
            if q["tries"] < TRIES: tried(k, q, outcome.public(x)); continue
            text = "it failed three times: " + outcome.public(x)
        if (q.get("trend") or what == "packs") and "fetch_vault" in sys.modules and (new := sys.modules["fetch_vault"].SENT[had:]): trend(list(new), drawn)
        r2.put_json(DONE, [*(r2.get_json(DONE) or []), {"id": q.get("id"), "brand": q["channel"].removeprefix("channel_"), "service": q["service"], **({"who": q["who"]} if streamer(q) else {}), "said": text[:160], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}][-200:])
        r2.delete(k); done += 1; stored += not text.startswith(("nothing", "it ", "this ", "the link")) and "stored" in text
    print(f"drops: {what}: {len(L)} waited, {stored} brought footage, {done - stored} gave nothing, {len(L) - done} stay for the next run", flush=True); return stored

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2 or sys.argv[1] not in SERVICE: sys.exit(__doc__)
    if not os.environ.get("GITHUB_ACTIONS"): sys.exit("Downloads run on GitHub only: gh workflow run harvest_vault.yml -f only=drops")
    if not r2.ready(): sys.exit("The vault is not set up yet.")
    run(sys.argv[1])
