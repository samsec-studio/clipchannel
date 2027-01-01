"""The user's own list of public Mega links with scene packs (2027-01-01), beside what Telegram posts link to.
   python tools/mega_sources.py --check      reads the lists of files only (no video) of the links in the vault's state/mega_links.json and writes state/mega_report.json there
   python tools/mega_sources.py --yes        fetches packs from state/mega_sources.json into the shot library, through the same checks as every other pack (GitHub only, harvest_vault.yml)
The links are keys to somebody's files and the repository is public: they live in the private vault alone, and logs get numbers only. Mega is asked directly, never through the paid proxy.
Scene packs only: whole films and whole episodes stay out (full). Files of 8 GB at most; of a long one only the busiest stretches are read, and every file is gone from the disk before the next one starts.
Short clips of the same person or couple (one subfolder) make one pack. What was looked at once is remembered (state/mega_state.json), so the next run goes on with the rest; when Mega's free limit is reached the run ends quietly."""
import collections, hashlib, os, re, sys, tempfile, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import tg_links
LINKS, REPORT, LIST, STATE = "state/mega_links.json", "state/mega_report.json", "state/mega_sources.json", "state/mega_state.json"      # LINKS: [{"channel", "name", "link": [service, id, key]}]; LIST: the same with "kind" and "ok" (ids of long files without a label that were looked at by hand)
EACH, TRIES, STRIKES = 10, 3, 3                                            # good packs for each account in a run, attempts for a file that fails for the moment, packs of one link with marks on them before it rests for this run
SOUND = 150                                                                # kbit/s of a file that are its sound: the list knows only both together
SMALL, LONG, CLIPS, TOGETHER, ROOM = 180, 20 * 60, 16, 600, 4.5e8          # seconds: shorter clips are put together, a longer file must call itself a pack; clips, seconds and bytes of one pack made of clips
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

def bare(text): return re.sub(r"@[\w.]+", " ", text)                       # "@hstvscenes" is a name, not a label
def no(f, entry):
    """Why a file of a list is not fetched, or "". Everything here comes from the list: name, size, and the length and picture size Mega noted."""
    import quality_gate, telethon_harvester as H
    way = bare(f["path"]); name = way.rsplit(" / ", 1)[-1]; w, h, t = f.get("media") or (0, 0, 0)
    if not tg_links.VIDEO.search(f["path"]): return "not a video file"
    if WHOLE.search(way) or H.FILM.search(way): return "a whole film or episode"
    if t > LONG and not LABEL.search(name) and f["link"][1] not in entry.get("ok", ()): return "a whole film or episode"
    if OTHER.search(way): return "no footage of the story"
    if f["size"] > tg_links.MOST: return "over 8 GB"
    if H.HDR.search(way): return "an HDR copy"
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

def bring(files, folder, key):
    """(files on this disk, SHA-256 of the pack): small ones whole, of a large one its busiest stretches."""
    import telethon_harvester as H
    F, S = [], []
    for n, f in enumerate(files):
        to = Path(folder) / f"{key}_{n:02d}.mp4"; far = tg_links.Remote(tuple(f["link"])); m = types.SimpleNamespace(file=types.SimpleNamespace(size=far.size, duration=(f["media"] or (0, 0, 600))[2]), media=None)
        if sha := H.grab(far, m, to, 10): S.append(sha); F += H.parts(to)
        if len(files) > 1: time.sleep(1)
    return F, (S[0] if len(S) == 1 else hashlib.sha256("".join(S).encode()).hexdigest()) if S else ""

def bad(F):
    """The files that hold what their list promised, measured here, and why the others do not."""
    import quality_gate, telethon_harvester as H
    good, why = [], ""
    for f in F:
        a = tg_links.about(f)
        if not a: why = "not a video file"; continue
        if a.duration < 8: why = why or "too short"; continue
        q = types.SimpleNamespace(**{**vars(a), "duration": max(H.LEAST, min(a.duration, H.LONGEST))}); q.size = min(a.size * q.duration / a.duration, H.LARGEST)      # of a clip only the size and the bit rate count here
        if w := H.fits(q) or quality_gate.local(f): why = w               # one thin clip goes, the others of its pack stay
        else: good.append(f)
    return good, why

def run(minutes=90):
    import patterns, quality_gate, r2, shot_slicer, stock, subprocess, telethon_harvester as H
    if not r2.ready(): print("mega: no vault"); return 0
    E = [e for e in r2.get_json(LIST) or [] if e.get("channel") in ("channel_lumacue", "channel_nearr") and not e.get("off")]; st = state(); tg = r2.get_json(H.STATE) or {}; gone = set(st["done"]) | {k for k, n in (tg.get("links") or {}).items() if n >= tg_links.TRIES}
    sizes = {k.split("_")[0] for k in tg.get("files") or {}}; shas = set((tg.get("files") or {}).values()) | set(st.get("shas") or []); end = time.time() + 60 * minutes; C = ("channel_nearr", "channel_lumacue")
    have = {a: len(stock.arcs(a)) for a in C}; full = {a: stock.full(a) for a in C}; got, tries = {a: 0 for a in C}, {a: 0 for a in C}; why, lists, strikes, arcs, resting, fails = collections.Counter(), {}, collections.Counter(), 0, set(), 0
    def keep(): st["shas"] = list(shas)[-6000:] if len(shas) < 6000 else list(shas)[:6000]; st["done"] = dict(list(st["done"].items())[-20000:]); r2.put_json(STATE, st)
    def over(files, said):
        for f in files: k = tg_links.mark(f["link"]); st["done"][k] = said[:60]; gone.add(k)
    while time.time() < end:
        A = [a for a in C if not full[a] and got[a] < EACH and tries[a] < 2 * EACH and any(e["channel"] == a and id(e) not in resting for e in E)]
        if not A: break
        a = min(A, key=lambda a: (have[a], tries[a])); e = min((e for e in E if e["channel"] == a and id(e) not in resting), key=lambda e: st["turn"].get(tg_links.mark(e["link"]), 0)); k = tg_links.mark(e["link"]); st["turn"][k] = time.time()
        try:
            if k not in lists: lists[k] = tg_links.tree(tuple(e["link"])); time.sleep(1)
            if not (L := packs([f for f in lists[k] or [] if str(f["size"]) not in sizes], e, gone)): why["links with nothing new"] += 1; resting.add(id(e)); continue
            P = L[0]; key = "mg_" + hashlib.sha1("".join(tg_links.mark(f["link"]) for f in P).encode()).hexdigest()[:14]; who = maker(P) or maker(lists[k]); source = f"{who or 'mega ' + e['name'].split(' (')[0]}/{e['kind']}"; tries[a] += 1
            if patterns.blocked(source, key): over(P, "you rejected its like"); why["you rejected its like"] += 1; continue
            (ROOT / "temp").mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=ROOT / "temp") as d:       # gone before the next one starts
                F, sha = bring(P, d, key); fails = 0; F, said = bad(F)
                said = said if not F else "the same file as an earlier one" if sha in shas else "an HDR copy" if H.grey(F[0]) else quality_gate.clean(F, marks=False, check_file=True) or H.marked(F); shas.add(sha)
                if said:
                    over(P, said); why[re.sub(r"\s*\(.*", "", said)] += 1; strikes[k] += said.startswith("somebody's logo")
                    if strikes[k] == STRIKES: resting.add(id(e)); why["links left for this run: they mark their packs"] += 1
                    keep(); continue
                n = shot_slicer.store(F, a, key, title(e, P), f"{who} (scene pack)" if who else "fan scene pack", "", e["kind"], source=source, query=e["kind"])
            over(P, f"{n} arcs"); got[a] += bool(n); have[a] += n; arcs += n; full[a] = stock.full(a); why["too few clean shots in it"] += not n; print(f"  mega: {n} arcs for {a.removeprefix('channel_')} ({e['kind']})", flush=True)
        except tg_links.Limit: print("mega: Mega's free limit is reached, the rest waits for the next run", flush=True); break
        except (tg_links.Later, OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as x:
            why[f"did not work this time ({type(x).__name__})"] += 1; fails += 1
            if k not in lists: resting.add(id(e))
            elif "P" in locals():
                for f in P: m = tg_links.mark(f["link"]); st["tries"][m] = st["tries"].get(m, 0) + 1; gone.add(m); st["tries"][m] >= TRIES and st["done"].update({m: "failed three times"})
            if fails >= 4: print("mega: four failures in a row, so that is all for this run", flush=True); break
        keep(); time.sleep(2)
    keep()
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
    if sys.argv[1:] != ["--yes"]: sys.exit(__doc__)
    if not os.environ.get("GITHUB_ACTIONS"): sys.exit("Downloads run on GitHub only: gh workflow run harvest_vault.yml -f only=mega")
    run(float(os.environ.get("HARVEST_MINUTES") or 90))
