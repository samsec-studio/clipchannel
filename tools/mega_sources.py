"""The user's own list of public links with scene packs (2027-01-01), beside what Telegram posts link to: Mega, Google Drive, Pixeldrain and MediaFire, files and folders (tools/tg_links.py, tools/hosts.py). TeraBox and Gofile are left alone.
   python tools/mega_sources.py --check      reads the lists of files only (no video) of the links in the vault's state/mega_links.json and writes state/mega_report.json there
   python tools/mega_sources.py --yes        fetches packs from state/mega_sources.json into the shot library, through the same checks as every other pack (GitHub only, harvest_vault.yml)
   python tools/mega_sources.py --add nearr kdrama "Queen of Tears" LINK      puts one more link on the list (kinds: kdrama, movie, anime, sport), from this PC too: nothing is downloaded
A page that only collects links (Carrd, Webflow) can stand in the vault's state/source_hubs.json ([{"channel", "kind", "name", "url"}]); its direct links are read in each run.
The links are keys to somebody's files and the repository is public: they live in the private vault alone, and logs get numbers only. Every host is asked directly, never through the paid proxy.
Scene packs only: whole films and whole episodes stay out (full). Files of 8 GB at most; of a long one only the busiest stretches are read, and every file is gone from the disk before the next one starts.
Short clips of the same person or couple (one subfolder) make one pack. What was looked at once is remembered (state/mega_state.json), so the next run goes on with the rest; when a host's free limit is reached its links wait for the next run."""
import collections, hashlib, os, re, sys, tempfile, time, types, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import tg_links
LINKS, REPORT, LIST, STATE, HUBS = "state/mega_links.json", "state/mega_report.json", "state/mega_sources.json", "state/mega_state.json", "state/source_hubs.json"      # LINKS: [{"channel", "name", "link": [service, id, key]}]; LIST: the same with "kind" and "ok" (ids of long files without a label that were looked at by hand)
EACH, TRIES, STRIKES = 10, 3, 3                                            # good packs for each account in a run, attempts for a file that fails for the moment, packs of one link with marks on them before it rests for this run
SOUND = 150                                                                # kbit/s of a file that are its sound: the list knows only both together
SMALL, LONG, CLIPS, TOGETHER, ROOM = 180, 20 * 60, 16, 600, 4.5e8          # seconds: shorter clips are put together, a longer file must call itself a pack; clips, seconds and bytes of one pack made of clips
VIDEO, MKV, UNSEEN = re.compile(r"\.(?:mp4|mov|mkv)$", re.I), 4e9, 3.7e8    # an .mkv is fetched whole and put into an .mp4 first, so 4 GB at most; bytes from which a file of unknown length has to call itself a pack (20 minutes at the lowest bit rate)
WHOLE = re.compile(r"(?i)\bfull (?:episodes?|movies?|films?|seasons?)\b|\ball episodes\b|\bcomplete (?:movie|film|season|series)\b|\bthe movie\b")
LABEL = re.compile(r"(?i)scene ?packs?|\bscenes?\b|\bscps?\b|\bcuts?\b|\bclips?\b|twixtor|\braws?\b")
OTHER = re.compile(r"(?i)premiere|now playing|trailer|teaser|featurette|interview|behind the scenes|\bbts\b|\bendings?\b|\bopenings?\b")      # no footage of the story itself

def check(entries, pause=1.0):
    """Each entry with "state" ("open", "dead", "empty", "no videos", "busy") and its "files": [{"path", "size", "media", "link"}]."""
    out = []
    for e in entries:
        for turn in range(3):
            try: L = tg_links.tree(tuple(e["link"])); state = "dead" if L is None else "empty" if not L else "open" if any(tg_links.VIDEO.search(x["name"]) for x in L) else "no videos"; break
            except tg_links.Later: L, state = [], "busy"; time.sleep(5 * (turn + 1))
            except (ValueError, KeyError, TypeError): L, state = [], "wrong key"; break
        out.append({**e, "state": state, "files": [{"path": x["path"], "size": x["size"], "media": x["media"], "link": x["link"]} for x in L or []]}); time.sleep(pause)
    return out

NAMELESS = "long, and nothing says that it is a pack"
class Refused(Exception): "Seen only when the download began: never again."
def bare(text): return re.sub(r"@[\w.]+", " ", text)                       # "@hstvscenes" is a name, not a label
def no(f, entry):
    """Why a file of a list is not fetched, or "". Everything here comes from the list: name, size, and the length and picture size Mega noted."""
    import quality_gate, telethon_harvester as H
    way = bare(f["path"]); name = way.rsplit(" / ", 1)[-1]; w, h, t = f.get("media") or (0, 0, 0)
    if not VIDEO.search(f["path"]): return "not a video file"
    if WHOLE.search(way) or H.FILM.search(way): return "a whole film or episode"
    if t > LONG and not LABEL.search(name) and f["link"][1] not in entry.get("ok", ()): return "a whole film or episode"
    if OTHER.search(way): return "no footage of the story"
    if f["size"] > tg_links.MOST: return "over 8 GB"
    if H.HDR.search(way): return "an HDR copy"
    if f["path"].lower().endswith(".mkv") and f["size"] > MKV: return "an .mkv over 4 GB"
    if not t and f["link"][0] != "mega": return NAMELESS if f["size"] > UNSEEN and not LABEL.search(name) and f["link"][1] not in entry.get("ok", ()) else "too short" if 0 < f["size"] < 3e6 else ""      # only Mega tells how long a video is
    if not t: return "" if f["size"] > 3e6 else "too short"
    if t < 8: return "too short"
    if w < h: return "somebody's finished tall edit"
    d = {"width": w, "height": h}; return f"under {quality_gate.rules()['min_height']} lines" if quality_gate.lines_of(d) < quality_gate.rules()["min_height"] else "thin" if quality_gate.poor({**d, "kbps": round(f["size"] * 8 / 1000 / t) - SOUND}) else ""

def order(text): return [int(q) if q.isdigit() else q.lower() for q in re.split(r"(\d+)", text)]
def couple(way): return bool(re.search(r"\s[&+x×]\s|\band\b|wilmon|haydove", way.lower()))
def packs(files, entry, gone=()):
    """[[files]]: a long file alone, short ones of the same subfolder together. One pack of every subfolder first, then the second of each; couples first for NEARR."""
    by = collections.OrderedDict()
    for f in sorted((f for f in files if tg_links.mark(f["link"]) not in gone and not no(f, entry)), key=lambda f: order(f["path"])): by.setdefault(f["path"].rpartition(" / ")[0], []).append(f)
    rows = []
    for way, L in by.items():
        out, now = [], []
        secs = lambda q: sum((f["media"] or (0, 0, 30))[2] for f in q)
        for f in L:
            if (f["media"] or (0, 0, 0))[2] >= SMALL or f["size"] > ROOM or not f["media"] and f["size"] > 1e8: out.append([f]); continue
            if now and (len(now) >= CLIPS or secs(now) >= TOGETHER or sum(x["size"] for x in now) + f["size"] > ROOM): out.append(now); now = []
            now.append(f)
        if now and (secs(now) >= 40 or not out): out.append(now)
        rows.append((way, [q for q in out if secs(q) >= 20]))
    if entry["channel"] == "channel_nearr": rows.sort(key=lambda r: not couple(r[0] or " ".join(f["path"] for q in r[1] for f in q)))
    return [L[i] for i in range(max((len(L) for _, L in rows), default=0)) for _, L in rows if i < len(L)]

def number(files): return "mg_" + hashlib.sha1("".join(tg_links.mark(f["link"]) for f in files).encode()).hexdigest()[:14]      # the name of a pack in the vault

def maker(files):
    """Who made the pack, as it stands in its names ("@okhyvcks"), for the credit."""
    L = [q for f in files for q in re.findall(r"@[\w.]{3,30}", f["path"])]; return max(set(L), key=L.count).rstrip(".").removesuffix(".mp4").removesuffix(".mov") if L else ""
def title(entry, files):
    way = bare(files[0]["path"]).split(" / "); last = way[-1].rsplit(".", 1)[0] if len(files) == 1 else way[-2] if len(way) > 1 else ""
    return " ".join(re.sub(r"[\[\]{}()_;]+", " ", f"{entry['name'].split(' (')[0]} {last}").split())[:120]

def state():
    import r2
    return {"done": {}, "tries": {}, "turn": {}, **((r2.get_json(STATE) if r2.ready() else None) or {})}
def done():
    """The marks of all files that were looked at already; the Telegram harvester leaves them alone."""
    try: return set(state()["done"])
    except (RuntimeError, OSError, ValueError): return set()

WINDOWS, ROOM = 18, 8e8                                                     # a long pack is looked at in up to 18 places of 75 s, 800 MB of it at most (user, 2027-01-01; Telegram packs keep 10 places and 400 MB)
def bring(files, folder, key, entry):
    """(files on this disk, SHA-256 of the pack): small ones whole, of a large one its busiest stretches."""
    import subprocess, telethon_harvester as H
    F, S = [], []
    for n, f in enumerate(files):
        to = Path(folder) / f"{key}_{n:02d}.mp4"; far = tg_links.Remote(tuple(f["link"])); how = {**H.calm(entry.get("channel")), "room": ROOM}
        if why := no({**f, "size": far.size}, entry): raise Refused(why)       # a folder on Google Drive is listed without sizes
        if f["path"].lower().endswith(".mkv"):
            raw = to.with_suffix(".mkv"); far.download_media(None, str(raw)); done = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac", str(to)], stdin=subprocess.DEVNULL, capture_output=True).returncode; raw.unlink(missing_ok=True)
            if done or not to.exists(): raise Refused("not a video file")
            if to.stat().st_size > H.PART * 1.25: big = to.with_name("whole_" + to.name); to.rename(big); got = H.stretches(tg_links.Disk(big), types.SimpleNamespace(file=types.SimpleNamespace(size=big.stat().st_size), media=None), to, WINDOWS, **how); S.append(H.digest(big)); big.unlink(); F += got
            else: S.append(H.digest(to)); F.append(to)
            continue
        m = types.SimpleNamespace(file=types.SimpleNamespace(size=far.size, duration=(f["media"] or (0, 0, 600))[2]), media=None)
        if sha := H.grab(far, m, to, WINDOWS, **how): S.append(sha); F += H.parts(to)
        if len(files) > 1: time.sleep(1)
    return F, (S[0] if len(S) == 1 else hashlib.sha256("".join(S).encode()).hexdigest()) if S else ""

def bad(F, least=8):
    """The files that hold what their list promised, measured here, and why the others do not."""
    import quality_gate, telethon_harvester as H
    good, why = [], ""
    for f in F:
        a = tg_links.about(f)
        if not a: why = "not a video file"; continue
        if a.duration < least: why = why or "too short"; continue
        q = types.SimpleNamespace(**{**vars(a), "duration": max(H.LEAST, min(a.duration, H.LONGEST))}); q.size = min(a.size * q.duration / a.duration, H.LARGEST)      # of a clip only the size and the bit rate count here
        if w := H.fits(q) or quality_gate.local(f): why = w               # one thin clip goes, the others of its pack stay
        else: good.append(f)
    return good, why

def hubs(L):
    """The direct links on pages that only collect links. Nothing else of such a page is followed."""
    import hosts, html
    out, seen = [], set()
    for h in L[:12]:
        if h.get("off") or not re.match(r"https://[\w.-]+/", str(h.get("url")) + "/"): continue
        try:
            with hosts.ask(h["url"], "hub") or [] as r: page = html.unescape(r.read(4_000_000).decode("utf-8", "replace"))
        except (tg_links.Later, AttributeError, TypeError): continue
        for a, text in re.findall(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page):
            q = tg_links.one(a)
            if q and q[:2] not in seen and len(out) < 200: seen.add(q[:2]); out.append({"channel": h.get("channel"), "kind": h.get("kind"), "name": (" ".join(re.sub(r"<[^>]+>", " ", text).split()) or h.get("name") or "Scenes")[:60], "link": list(q)})
    return out

def posted():
    """Links that channels of the config with "links": true have in their posts, found with the search of their open page (t.me/s/name), without the login (user, 2027-01-01). New ones go onto the list in the vault, each once. Returns how many were new; prints none of them."""
    import html, r2, telethon_harvester as H
    L = r2.get_json(LIST) or []; known = {tuple(e["link"][:2]) for e in L}; n = 0
    for q in H.listed():
        a, kind = q.get("home") or (None, None)
        if not q.get("links") or a not in ("channel_nearr", "channel_lumacue"): continue
        for word in ("mega", "mediafire", "drive"):
            try:
                with urllib.request.urlopen(urllib.request.Request(f"https://t.me/s/{q['name'].lstrip('@')}?q={word}", headers={"User-Agent": tg_links.AGENT}), timeout=30) as r: page = r.read(4_000_000).decode("utf-8", "replace")
            except (OSError, ValueError): continue
            for post in page.split("tgme_widget_message_wrap")[1:]:
                text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", " ".join(re.findall(r'(?s)message_text[^>]*>(.*?)</div>', post)))).split()); title = " ".join(re.sub(r"https?\S+|[@#]\w+", " ", text).split())[:60]
                if H.wanted({"home": 1}, types.SimpleNamespace(message=text, file=None)) or re.search(r"(?i)\bleak", text): continue      # no whole films, nothing with a grade on it, and nothing that somebody says was leaked
                for url in re.findall(r'href="(https?://[^"]+)"', post):
                    k = tg_links.one(html.unescape(url)); to = H.home(text) or (a, kind)
                    if k and k[:2] not in known and n < 60 and to[0] in ("channel_nearr", "channel_lumacue"): known.add(k[:2]); n += 1; L.append({"channel": to[0], "name": f"{q.get('title') or q['name']} {title}".strip(), "kind": to[1], "link": list(k), "ok": [], "page": q["name"]})
            time.sleep(2)
    if n: r2.put_json(LIST, L)
    print(f"mega: {n} new links from the pages of Telegram channels", flush=True); return n

def add(account, kind, name, url):
    import r2
    q, a = tg_links.one(url), f"channel_{account.lower()}"
    if a not in ("channel_nearr", "channel_lumacue") or kind not in ("kdrama", "movie", "anime", "sport"): sys.exit("Say: --add nearr|lumacue kdrama|movie|anime|sport \"name\" LINK")
    if not q: sys.exit("This host is not supported. Mega, Google Drive, Pixeldrain and MediaFire are.")
    L = r2.get_json(LIST) or []
    if any(tuple(e["link"][:2]) == q[:2] for e in L): print("This link is on the list already."); return 0
    files = tg_links.tree(q)
    if not files: sys.exit("The link is dead, private or empty.")
    e = {"channel": a, "name": name, "kind": kind, "link": list(q), "ok": []}; r2.put_json(LIST, [*L, e]); print(f"Added: {len(files)} files, {len(packs(files, e))} packs."); return 0

LAST = {"arcs": 0, "why": collections.Counter(), "limit": False, "failed": False}      # of the last run
def run(minutes=90, only=None):
    """only: these entries and no others (tools/drops.py); they may be for Doomroast too, which keeps whole stretches with their sound."""
    import patterns, quality_gate, r2, shot_slicer, stock, subprocess, telethon_harvester as H
    if not r2.ready(): print("mega: no vault"); return 0
    import auto_director as brain
    if not brain.awake(): print("mega: " + brain.ASLEEP); return 0
    only or posted(); E = only or [e for e in [*(r2.get_json(LIST) or []), *hubs(r2.get_json(HUBS) or [])] if e.get("channel") in ("channel_lumacue", "channel_nearr") and not e.get("off")]; st = state(); tg = r2.get_json(H.STATE) or {}; gone = set(st["done"]) | {k for k, n in (tg.get("links") or {}).items() if n >= tg_links.TRIES}
    sizes = {k.split("_")[0] for k in tg.get("files") or {}}; shas = set((tg.get("files") or {}).values()) | set(st.get("shas") or []); end = time.time() + 60 * minutes; C = tuple(dict.fromkeys(e["channel"] for e in only)) if only else ("channel_nearr", "channel_lumacue"); limit = False
    gone -= {tg_links.mark(f["link"]) for e in only or [] for f in e.get("files") or []}      # files the owner picked are looked at again
    have = {a: len(stock.arcs(a)) for a in C}; full = {a: stock.full(a) for a in C}; got, tries = {a: 0 for a in C}, {a: 0 for a in C}; why, lists, strikes, arcs, resting, fails = collections.Counter(), {}, collections.Counter(), 0, set(), 0
    def keep(): st["shas"] = list(shas)[-6000:] if len(shas) < 6000 else list(shas)[:6000]; st["done"] = dict(list(st["done"].items())[-20000:]); r2.put_json(STATE, st)
    def over(files, said):
        for f in files: k = tg_links.mark(f["link"]); st["done"][k] = said[:60]; gone.add(k)
    while time.time() < end:
        A = [a for a in C if not full[a] and got[a] < EACH and tries[a] < 2 * EACH and any(e["channel"] == a and id(e) not in resting for e in E)]
        if not A: break
        a = min(A, key=lambda a: (have[a], tries[a])); e = min((e for e in E if e["channel"] == a and id(e) not in resting), key=lambda e: st["turn"].get(tg_links.mark(e["link"]), 0)); k = tg_links.mark(e["link"]); st["turn"][k] = time.time()
        try:
            if k not in lists: lists[k] = e.get("files") or tg_links.tree(tuple(e["link"])); time.sleep(1)
            if not (L := packs([f for f in lists[k] or [] if e.get("files") or str(f["size"]) not in sizes], e, gone)): why["links with nothing new"] += 1; resting.add(id(e)); continue
            P = L[0]; key = number(P); who = maker(P) or maker(lists[k]); source = f"{who or 'mega ' + e['name'].split(' (')[0]}/{e['kind']}"; tries[a] += 1
            if patterns.blocked(source, key): over(P, "you rejected its like"); why["you rejected its like"] += 1; continue
            (ROOT / "temp").mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:       # gone before the next one starts
                F, sha = bring(P, d, key, e); fails = 0; F, said = bad(F)
                said = said or "nothing came of it" if not F else "the same file as an earlier one" if sha in shas and not e.get("files") else "an HDR copy" if H.grey(F[0]) else quality_gate.clean(F, marks=False, check_file=True) or H.marked(F); shas.add(sha)
                if said:
                    over(P, said); why[re.sub(r"\s*\(.*", "", said)] += 1; strikes[k] += said.startswith("somebody's logo")
                    if strikes[k] == STRIKES: resting.add(id(e)); why["links left for this run: they mark their packs"] += 1
                    keep(); continue
                about = (title(e, P), f"{who} (scene pack)" if who else "fan scene pack", ""); n = H.scenes_of(F, a, key, *about, source, e["kind"]) if a in H.WHOLE else shot_slicer.store(F, a, key, *about, e["kind"], source=source, query=e["kind"])
            over(P, f"{n} arcs"); got[a] += bool(n); have[a] += n; arcs += n; full[a] = stock.full(a); why["too few clean shots in it"] += not n; print(f"  mega: {n} arcs for {a.removeprefix('channel_')} ({e['kind']})", flush=True)
        except Refused as x: over(P, str(x)); why[str(x)] += 1
        except tg_links.Limit:
            limit = True; s = e["link"][0].removesuffix("folder"); resting |= {id(q) for q in E if q["link"][0].removesuffix("folder") == s}; print(f"mega: the free limit of {s} is reached, the rest waits for the next run", flush=True)
        except (tg_links.Later, OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as x:
            why[f"did not work this time ({type(x).__name__})"] += 1; fails += 1
            if k not in lists: resting.add(id(e))
            elif "P" in locals():
                for f in P: m = tg_links.mark(f["link"]); st["tries"][m] = st["tries"].get(m, 0) + 1; gone.add(m); st["tries"][m] >= TRIES and st["done"].update({m: "failed three times"})
            if fails >= 4: print("mega: four failures in a row, so that is all for this run", flush=True); break
        keep(); time.sleep(2)
    keep(); LAST.update(arcs=arcs, why=+why, limit=limit, failed=fails > 0)
    for a in C: print(f"mega: {a.removeprefix('channel_')}: {tries[a]} tried, {got[a]} stored")
    if +why: print("mega: passed over" + ",".join(f" {n} {w}" for w, n in (+why).most_common()))
    print(f"mega: {sum(got.values())} packs stored, {arcs} arcs, {len(st['done'])} files looked at so far", flush=True); return sum(got.values())

def main():
    import r2
    got = check(r2.get_json(LINKS) or []); r2.put_json(REPORT, {"made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "links": got})
    for n, e in enumerate(got, 1):
        V = [f for f in e["files"] if tg_links.VIDEO.search(f["path"])]; print(f"{n}. {e['channel'].removeprefix('channel_')} {e['link'][0]}: {e['state']}" + (f", {len(V)} videos of {len(e['files'])} files, {sum(f['size'] > tg_links.MOST for f in V)} over 8 GB, {sum(bool(f['media']) for f in V)} with known length" if e["files"] else ""), flush=True)
    print(f"{len(got)} links: " + ", ".join(f"{n} {s}" for s, n in collections.Counter(e["state"] for e in got).most_common())); return 0

if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]: sys.exit(main())
    if sys.argv[1:2] == ["--add"] and len(sys.argv) == 6: sys.exit(add(*sys.argv[2:]))
    if sys.argv[1:] != ["--yes"]: sys.exit(__doc__)
    if not os.environ.get("GITHUB_ACTIONS"): sys.exit("Downloads run on GitHub only: gh workflow run harvest_vault.yml -f only=mega")
    run(float(os.environ.get("HARVEST_MINUTES") or 90))
