"""Fetches short trending sounds by mood, levels them and notes where the beat drops.
   python sound_harvester.py                    shows what it would fetch and stops
   python sound_harvester.py --yes              fetches up to 10 new sounds
   python sound_harvester.py --yes --mood sfx_pack --count 3
   python sound_harvester.py --url LINK --mood football_aura --name "MONTAGEM DANZA slowed"     one sound from a link
   python sound_harvester.py --list config/sounds.json                                         every sound in the list not fetched yet
   python sound_harvester.py --safe --yes --count 4                                            new music that may be used in videos with a credit (feeds in config/sounds.json)
For --safe the strongest drop of the whole song is found, the part around it is kept, and where the licence allows changes a slowed + reverb version is made too.
A link's sound goes to assets/audio/trending/ and is used by the preset named as its mood.
Files go to assets/audio/harvested/<mood>/ with the list in assets/audio/audio_manifest.json. Neither is ever committed:
most trending sounds belong to someone, and a platform can mute, claim or strike a video that uses them."""
import argparse, concurrent.futures as cf, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import numpy as np
import beat_map, mixer
from common import ytdlp

FOLDER, MANIFEST = ROOT / "assets/audio/harvested", ROOT / "assets/audio/audio_manifest.json"
MOODS = {   # seconds: the shortest and longest post worth taking
    "phonk_hype": {"seconds": (15, 60), "queries": ["viral tiktok brazilian phonk edit audio", "aggressive gym phonk slowed", "baila lento slowed reverb", "jersey club remix edit audio"]},
    "high_tension": {"seconds": (15, 60), "queries": ["dark cinematic tension riser bass drop", "suspense thriller background music edit"]},
    "emotional_slowed": {"seconds": (15, 60), "queries": ["sad slowed reverb edit audio", "emotional piano synth slowed", "slowed reverb tiktok edit audio", "emotional kdrama edit audio"]},
    "sfx_pack": {"seconds": (1, 15), "queries": ["vine boom sound effect clean", "cinematic whoosh riser sfx", "record scratch stop sfx"]},     # effects are much shorter than songs
}
SEARCH = 15                                                                  # results looked at per query
OWN = ROOT / "assets/audio/trending"
PRESETS = ("kdrama_velocity", "couples_meme", "football_aura", "streamer_hype", "cinematic_drama", "action_cinema")     # moods for linked sounds
QUIET = bool(os.environ.get("GITHUB_ACTIONS"))                               # public build logs: no titles or addresses there

def manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"tracks": {}}

def found(mood, have):
    """Posts of the right length that are not in the library yet, taking turns between the mood's queries."""
    lo, hi = MOODS[mood]["seconds"]; lists = []
    for q in MOODS[mood]["queries"]:
        _, out, _ = ytdlp("--flat-playlist", "--dump-json", "--ignore-errors", "--no-warnings", f"ytsearch{SEARCH}:{q}", timeout=120, cookies=False); got = []
        for line in out.splitlines():
            try: v = json.loads(line)
            except ValueError: continue
            if v.get("id") and v["id"] not in have and lo <= (v.get("duration") or 0) <= hi: got.append(v)
        lists.append(got)
    seen = set(); out = []
    for i in range(max(map(len, lists), default=0)):
        for got in lists:
            if i < len(got) and got[i]["id"] not in seen: seen.add(got[i]["id"]); out.append(got[i])
    return out

def print_of(path):
    """The loudness outline of a track, ten points a second: the same sound uploaded twice has the same outline."""
    y = beat_map.load(path); n = beat_map.SR // 10; k = len(y) // n
    e = np.sqrt((y[:k * n].reshape(k, n) ** 2).mean(1)) if k else np.zeros(1)
    return np.round(e / (e.max() + 1e-9), 3)

def same(a, b):
    n = min(len(a), len(b))
    if abs(len(a) - len(b)) > 5 or n < 5: return False                        # more than half a second apart in length
    x, y = np.asarray(a[:n]), np.asarray(b[:n])
    return bool(np.abs(x - y).mean() < .02) or bool(x.std() and y.std() and np.corrcoef(x, y)[0, 1] > .97)

def drop_of(info, outline):
    """Where the beat drops; with no clear bass drop, the sharpest rise in loudness."""
    if info.get("drop_time") is not None: return info["drop_time"]
    from_ = min(25, len(outline) // 3)                                        # the track simply starting is not a drop
    return round(float((from_ + np.argmax(np.diff(outline, prepend=outline[0])[from_:])) / 10), 3)

def level(raw, out, rate="192k"):
    """To -14 LUFS with a limiter at -1.5 dB. One-pass loudnorm falls a few dB short on peaky tracks."""
    gain = -14 - mixer.lufs(mixer.read(raw))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-vn", "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-ar", "44100", "-b:a", rate, str(out)], check=True, capture_output=True)

def fetch(mood, post, D):
    """Download one sound, level it to -14 LUFS, measure it and list it. Returns True when it was added."""
    tmp = Path(tempfile.mkdtemp())
    try:
        url = post.get("url") or post.get("webpage_url") or f"https://www.youtube.com/watch?v={post['id']}"
        ytdlp("-x", "--audio-format", "mp3", "--audio-quality", "192K", "--no-playlist", "--max-filesize", "15M", "--no-warnings", "-o", str(tmp / "raw.%(ext)s"), url, timeout=600)
        raw = tmp / "raw.mp3"
        if not raw.exists(): return False
        out = FOLDER / mood / f"{post['id']}.mp3"; out.parent.mkdir(parents=True, exist_ok=True)
        level(raw, out)
        outline = print_of(out)
        if any(same(outline, t["outline"]) for t in D["tracks"].values()): out.unlink(); return False
        info = beat_map.beats(out)
        D["tracks"][out.relative_to(ROOT).as_posix()] = {"id": post["id"], "mood": mood, "duration": info["duration"], "bpm": info["bpm"], "beat_timestamps": info["beat_times"], "hits": [t for t, _ in beat_map.hits(out)], "drop_timestamp": drop_of(info, outline),
                                                          "source": url, "title": post.get("title", "")[:100], "added": date.today().isoformat(), "outline": outline.tolist()}
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def drop_with_room(info, outline, need=8.0):
    """The main drop; when it leaves too little music after it, the strongest earlier one that does."""
    drop = drop_of(info, outline)
    if info["duration"] - drop >= need: return drop
    room = [d for d in info.get("drops", []) if info["duration"] - d["t"] >= need]
    return max(room, key=lambda d: d["db"])["t"] if room else drop

def from_link(url, mood, D, name="", browser=""):
    """One chosen post's sound: 128 kbps, -14 LUFS, beat-mapped. Tries the link, then the link with the browser's login, then a search for the name."""
    key = hashlib.md5(url.encode()).hexdigest()[:8]; slug = (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40] or "sound") + "_" + key
    out = OWN / f"{slug}.mp3"; rel = out.relative_to(ROOT).as_posix()
    if out.exists() and rel in D["tracks"]: print(f"  {mood}: already here"); return True
    tmp = Path(tempfile.mkdtemp())
    try:
        tries = [("the link", [url])] + ([("the link with the browser's login", ["--cookies-from-browser", browser, url])] if browser else []) + ([("a search for the name", [f"ytsearch1:{name}"])] if name else [])
        got = None
        for how, args in tries:
            _, _, err = ytdlp("-x", "--audio-format", "mp3", "--audio-quality", "128K", "--no-playlist", "--max-filesize", "80M", "--no-warnings", "-o", str(tmp / "raw.%(ext)s"), *args, timeout=600, cookies=False)
            if (tmp / "raw.mp3").exists(): got = how; break
            if not QUIET: print(f"  could not get {how}: {(err.strip().splitlines() or ['no file'])[-1][:120]}")
        if not got: print(f"  {mood}: NOT fetched"); return False
        OWN.mkdir(parents=True, exist_ok=True); level(tmp / "raw.mp3", out, "128k"); outline = print_of(out); info = beat_map.beats(out); drop = drop_with_room(info, outline)
        D["tracks"][rel] = {"id": key, "mood": mood, "duration": info["duration"], "bpm": info["bpm"], "beat_timestamps": info["beat_times"], "hits": [t for t, _ in beat_map.hits(out)], "drop_timestamp": drop,
                            "source": url, "fetched_by": got, "title": name[:100], "added": date.today().isoformat(), "outline": outline.tolist()}
        print(f"  {mood}: added from {got}, {info['duration']:.1f}s, {info['bpm']} BPM, drop at {drop}s"); return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def linked(jobs, browser):
    D = manifest(); D["tracks"] = {f: t for f, t in D["tracks"].items() if (ROOT / f).exists()}; ok = 0
    for j in jobs:
        try: ok += from_link(j["url"], j["mood"], D, j.get("name", ""), browser)
        except (subprocess.CalledProcessError, OSError, RuntimeError, ValueError) as x: print(f"  {j['mood']}: NOT fetched ({type(x).__name__})")
        MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    print(f"{ok} of {len(jobs)} linked sounds ready."); return 0 if ok == len(jobs) else 1

# ---------------------------------------------------------------- music that may be used with a credit
SOUNDS = ROOT / "config/sounds.json"; BEFORE, KEPT, LONGEST = 40.0, 60.0, 420      # seconds kept before the drop, after it, and the longest upload that is still one song
def sounds(): return json.loads(SOUNDS.read_text(encoding="utf-8"))

def licence(rules, title, about):
    """{"name", "credit", "tag", "changes"} as the maker wrote it, or None when the text does not say the song may be used. changes: may it be slowed?"""
    title = " ".join(title.split()); link = re.search(r"https?://\S+", about)
    if rules == "ncs":                                                      # usage policy (read 2026-12-30): credit is the condition; cut to fit, but no other change
        if "NCS" not in title and "NoCopyrightSounds" not in about: return None
        song = title.split("|")[0].strip(); page = re.search(r"https?://ncs\.io/(?!get-paid|free-music|licensing)[\w-]+", about)
        return {"name": "NCS usage policy", "changes": False, "tag": "🎵 @nocopyrightsounds #ncs", "credit": f"Song: {song}\nMusic provided by NoCopyrightSounds @nocopyrightsounds #ncs" + (f"\nFree Download/Stream: {page[0]}" if page else "")}
    if rules == "whitebat":                                                 # says nothing about slowed versions, so none are made
        if not re.search(r"copyright safe", about + title, re.I): return None
        return {"name": "White Bat Audio free licence", "changes": False, "tag": "🎵 Karl Casey @ White Bat Audio", "credit": f"Music: \"{re.split(r' - ', title)[0]}\" by Karl Casey @ White Bat Audio"}
    if rules == "cc-by":
        said = re.search(r"Attribution format:\s*(.+)", about)
        if not re.search(r"CC.BY|Creative Commons Attribution", about + title) or re.search(r"CC.BY.(?:NC|ND|SA)|non.?commercial|no.?deriv", about + title, re.I): return None
        name = re.search(r"['‘\"](.+?)['’\"]", title); credit = said[1].strip() if said else f"'{name[1] if name else title}' by Scott Buckley - released under CC-BY 4.0. www.scottbuckley.com.au"
        return {"name": "CC BY 4.0", "changes": True, "tag": "🎵 Scott Buckley (CC-BY 4.0)", "credit": f"Music: {credit}"}
    block = re.search(r"include the following credits[^\n]*\n+(.+?)(?:\n\s*\n|\n[^\n]*Find more|\Z)", about, re.S)      # BreakingCopyright: every song has its own licence, written under it
    if not block: return None
    credit = "\n".join(x.strip() for x in block[1].strip().splitlines() if re.search(r"\w", x))[:400]; cc = re.search(r"CC (BY(?:-\w+)*|0)|creativecommons\.org/licenses/(by(?:-\w+)*)", credit); kind = (cc[1] or cc[2]).upper() if cc else ""
    if "NC" in kind or "SA" in kind: return None                            # not for accounts that promote something, or passes its own terms on to the whole video
    return {"name": f"CC {kind} (BreakingCopyright)" if kind else "BreakingCopyright", "changes": kind in ("BY", "0"), "tag": "🎵 " + re.split(r"\s+https?://|,| is (?:under|licensed)", credit.splitlines()[0])[0][:70], "credit": f"Music: {credit}"}

def mood_of(feed, text):
    text = text.lower()
    if feed.get("never") and re.search(feed["never"], text): return None
    return next((m for words, m in feed["moods"] if re.search(words, text)), None)

def newest(feed):
    """The last 15 uploads of a channel from its public feed: [{"id", "title", "about"}]."""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://www.youtube.com/feeds/videos.xml?channel_id={feed['channel_id']}", headers={"User-Agent": "clip-engine"}), timeout=30) as r: x = r.read().decode("utf-8", "replace")
    except OSError: return []
    pick = lambda tag, e: html.unescape((re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", e, re.S) or ["", ""])[1])
    return [{"id": pick("yt:videoId", e), "title": pick("title", e), "about": pick("media:description", e), "link": (re.search(r'<link rel="alternate" href="([^"]+)', e) or ["", ""])[1]} for e in re.findall(r"<entry>.*?</entry>", x, re.S)]

def older(feed, have):
    """Earlier uploads for the feed's search words. Their licence text is read when one is fetched."""
    import random
    out = []
    for q in random.sample(feed.get("searches", []), min(1, len(feed.get("searches", [])))):
        _, got, _ = ytdlp("--flat-playlist", "--dump-json", "--ignore-errors", "--no-warnings", "--playlist-end", "25", f"https://www.youtube.com/channel/{feed['channel_id']}/search?query={urllib.parse.quote(q)}", timeout=150, cookies=False)
        for line in got.splitlines():
            try: v = json.loads(line)
            except ValueError: continue
            if v.get("id") and v["id"] not in have and 60 <= (v.get("duration") or 0) <= LONGEST: out.append({"id": v["id"], "title": v.get("title") or "", "about": None})
    return out

def jamendo(tags, have):
    """Optional, with JAMENDO_CLIENT_ID (free): songs whose licence is plain CC BY. (Pixabay has no music API, only pictures and videos.)"""
    import notify
    key = notify.setting("JAMENDO_CLIENT_ID")
    if not key: return []
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.jamendo.com/v3.0/tracks/?" + urllib.parse.urlencode({"client_id": key, "format": "json", "limit": 100, "fuzzytags": tags, "order": "popularity_total", "include": "licenses"}, safe="+"), headers={"User-Agent": "clip-engine"}), timeout=40) as r: rows = json.loads(r.read()).get("results", [])
    except (OSError, ValueError): return []
    out = []
    for t in rows:
        by = re.fullmatch(r"https?://creativecommons\.org/licenses/by/([\d.]+)/?", t.get("license_ccurl") or "")
        if not by or not t.get("audiodownload_allowed") or not t.get("audiodownload") or f"jam{t['id']}" in have or not 60 <= int(t.get("duration") or 0) <= LONGEST: continue
        name = f"\"{t['name']}\" by {t['artist_name']}"
        out.append({"id": f"jam{t['id']}", "title": f"{t['artist_name']} - {t['name']}", "file": t["audiodownload"], "source": t.get("shareurl") or "", "licence": {"name": f"CC BY {by[1]}", "changes": True, "tag": f"🎵 {t['artist_name']} (CC BY)", "credit": f"Music: {name} (Jamendo), licensed under CC BY {by[1]} {t['license_ccurl']}"}})
    return out

def part(x, drop, rate=1.0):
    """(the samples round the drop, where the drop is in them): up to 40 s before it and 60 s after."""
    a = max(0.0, drop - BEFORE); y = x[int(a * mixer.SR):int((drop + KEPT) * mixer.SR)].copy(); n = int(.03 * mixer.SR); y[:n] *= np.linspace(0, 1, n)[:, None]; y[-n:] *= np.linspace(1, 0, n)[:, None]; return y, drop - a

def listed(out, mood, song, drop, power, version, lic):
    """One finished file: its beats, with the drop we found as the main one."""
    b = beat_map.beats(out); near = [t for t, _ in beat_map.kicks(out) if abs(t - drop) < .12]; drop = min(near, key=lambda t: abs(t - drop)) if near else round(drop, 3)
    b["drop_time"] = drop; b["drops"] = sorted([d for d in b["drops"] if abs(d["t"] - drop) > 1] + [{"t": drop, "db": 24.0}], key=lambda d: d["t"]); out.with_suffix(".mp3.beats.json").write_text(json.dumps(b)); hits = beat_map.transients(out)
    return {"id": song["id"], "mood": mood, "duration": b["duration"], "bpm": b["bpm"], "beat_timestamps": b["beat_times"], "hits": hits, "drop_timestamp": drop, "power": power, "version": version, "licence": lic, "source": song.get("source") or f"https://www.youtube.com/watch?v={song['id']}", "title": song["title"][:100], "added": date.today().isoformat(), "outline": print_of(out).tolist()}

def take(song, feed, mood, D):
    """Fetches one song, reads its licence and writes the clean part and, where changes are allowed, the slowed one. (number of files, why not)."""
    import dsp
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); raw = tmp / "raw.mp3"
        if song.get("file"):
            with urllib.request.urlopen(urllib.request.Request(song["file"], headers={"User-Agent": "clip-engine"}), timeout=120) as r: raw.write_bytes(r.read(40_000_000))
        else:
            ytdlp("-x", "--audio-format", "mp3", "--audio-quality", "192K", "--no-playlist", "--max-filesize", "40M", "--no-warnings", "--write-info-json", "-o", str(tmp / "raw.%(ext)s"), f"https://www.youtube.com/watch?v={song['id']}", timeout=600, cookies=False); info = tmp / "raw.info.json"
            if song.get("about") is None and info.exists(): song["about"] = json.loads(info.read_text(encoding="utf-8")).get("description") or ""
        if not raw.exists(): return 0, "not downloaded"
        lic = song.get("licence") or licence(feed["rules"], song["title"], song.get("about") or "")
        if not lic: return 0, "its licence text was not found"
        x = mixer.read(raw)
        if not 60 <= len(x) / mixer.SR <= LONGEST: return 0, "not one normal song"
        got = dsp.find_drop(raw)
        if not got: return 0, "too short"
        drop, power = got; y, at = part(x, drop); folder = FOLDER / mood; name = f"safe_{song['id']}"; made = {}
        for version, z, d in [("clean", y, at)] + ([("slowed", dsp.slowed(y), at / .86)] if lic["changes"] else []):
            out = folder / f"{name}{'_sr' if version == 'slowed' else ''}.mp3"; dsp.save(z, out); l = {**lic, "credit": lic["credit"] + " (slowed + reverb)"} if version == "slowed" else lic
            t = listed(out, mood, song, d, power, version, l)
            if version == "clean" and any(same(t["outline"], o["outline"]) for o in D["tracks"].values()): out.unlink(); out.with_suffix(".mp3.beats.json").unlink(missing_ok=True); return 0, "already here"
            D["tracks"][out.relative_to(ROOT).as_posix()] = t; made[version] = t
    return len(made), made

def note(song, mood, made):
    """The licence and the beat maps of a song in config/sounds.json, one line for each."""
    d = sounds(); first = made["clean"]
    d["tracks"][song["id"]] = {"title": first["title"], "mood": mood, "licence": first["licence"]["name"], "changes": first["licence"]["changes"], "credit": first["licence"]["credit"], "source": first["source"], "versions": {v: {"bpm": t["bpm"], "drop": t["drop_timestamp"], "seconds": t["duration"], "beats": [round(q, 2) for q in t["beat_timestamps"]], "hits": [round(q, 2) for q in t["hits"]]} for v, t in made.items()}}
    store(d)

def store(d):
    head = json.dumps({k: v for k, v in d.items() if k != "tracks"}, ensure_ascii=False, indent=1).rstrip()[:-1].rstrip(); rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d["tracks"].items()); SOUNDS.write_text(f'{head},\n "tracks": {{\n{rows}\n }}\n}}\n' if rows else f'{head},\n "tracks": {{}}\n}}\n', encoding="utf-8")

def safe(count=4, yes=False, mood=None):
    """New songs that may be used with a credit, the mood with the fewest first."""
    D = manifest(); D["tracks"] = {f: t for f, t in D["tracks"].items() if (ROOT / f).exists()}; cfg = sounds(); have = {t["id"] for t in D["tracks"].values()} | set(cfg["tracks"]); seen_file = ROOT / "state/sounds_seen.json"; passed = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.exists() else []; have |= set(passed); waiting = {}
    def add(song, feed):
        if song.get("about") and not song.get("licence") and feed["rules"] != "jamendo" and ("/shorts/" in song.get("link", "") or not licence(feed["rules"], song["title"], song["about"])): return      # a talking Short, or no licence in its text: not worth a download
        m = feed["mood"] if "mood" in feed else mood_of(feed, song["title"] + (" " + re.sub(r"https?://\S+|#\w+", " ", song.get("about") or "")[:160] if feed["rules"] == "cc-by" else ""))
        if m and song["id"] not in have and (not mood or m == mood): waiting.setdefault(m, {}).setdefault(feed["name"], []).append((song, feed)); have.add(song["id"])
    with cf.ThreadPoolExecutor(4) as pool: found_ = list(pool.map(lambda f: newest(f) + older(f, have), cfg["feeds"]))
    for feed, songs in zip(cfg["feeds"], found_):
        for song in songs: add(song, feed)
    for tags, m in cfg.get("jamendo", []):
        for song in jamendo(tags, have): add(song, {"name": "Jamendo", "rules": "jamendo", "mood": m})
    number = lambda m: sum(t["mood"] == m and bool(t.get("licence")) for t in D["tracks"].values())
    print("songs with a licence: " + ", ".join(f"{m} {number(m)} here, {sum(map(len, waiting.get(m, {}).values()))} new" for m in ("phonk_hype", "high_tension", "emotional_slowed")))
    if not yes: print("Run again with --yes to fetch some."); return 0
    added = tries = 0
    while added < count and tries < count * 3 and any(q for w in waiting.values() for q in w.values()):
        m = min((m for m, w in waiting.items() if any(w.values())), key=number); who = min((n for n, q in waiting[m].items() if q), key=lambda n: sum(t["mood"] == m and n in t.get("feed", "") for t in D["tracks"].values())); song, feed = waiting[m][who].pop(0); tries += 1
        try: n, got = take(song, feed, m, D)
        except (subprocess.CalledProcessError, OSError, RuntimeError, ValueError) as x: n, got = 0, type(x).__name__
        if n:
            for t in got.values(): t["feed"] = who
            MANIFEST.parent.mkdir(parents=True, exist_ok=True); MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8"); note(song, m, got); added += 1; c = got["clean"]; print(f"  {m}: added from {who}, {c['bpm']} BPM, drop at {c['drop_timestamp']:.1f} s of the kept part, {' + '.join(got)}" + ("" if QUIET else f": {song['title'][:60]}"), flush=True)
        else:
            print(f"  {m}: skipped, {got}", flush=True)
            if got not in ("not downloaded", "URLError", "TimeoutError"): passed.append(song["id"]); seen_file.parent.mkdir(exist_ok=True); seen_file.write_text(json.dumps(passed[-600:]), encoding="utf-8")
    print(f"{added} songs added."); return 0

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true"); ap.add_argument("--count", type=int, default=10); ap.add_argument("--mood", choices=[*MOODS, *PRESETS])
    ap.add_argument("--url", help="take the sound of this one post"); ap.add_argument("--name", default="", help="its name: used for the file and as a fallback search"); ap.add_argument("--list", help="a JSON list of {url, mood, name}")
    ap.add_argument("--cookies-from-browser", default="", help="only if a link needs a login, e.g. chrome")
    ap.add_argument("--safe", action="store_true", help="music that may be used with a credit, from the feeds in config/sounds.json")
    ap.add_argument("--process", action="store_true", help="apply the slowed+reverb+sub-bass DSP to your OWN tracks in assets/audio/trending/ (writes *_sr.mp3)")
    a = ap.parse_args()
    if a.process:
        import dsp; return dsp._library(yes=True)
    if a.safe: return safe(a.count, a.yes, a.mood)
    if a.url:
        if not a.mood: ap.error("--url needs --mood")
        return linked([{"url": a.url, "mood": a.mood, "name": a.name}], a.cookies_from_browser)
    if a.list: jobs = json.loads(Path(a.list).read_text(encoding="utf-8")); return linked(jobs["links"] if isinstance(jobs, dict) else jobs, a.cookies_from_browser)
    if a.mood in PRESETS: ap.error("that mood is for --url or --list")
    D = manifest(); D["tracks"] = {f: t for f, t in D["tracks"].items() if (ROOT / f).exists()}
    have = {t["id"] for t in D["tracks"].values()}; moods = [a.mood] if a.mood else list(MOODS)
    waiting = {m: found(m, have) for m in moods}; picked = []
    while len(picked) < a.count and any(waiting.values()):                    # the mood with the fewest tracks goes first
        m = min((m for m in moods if waiting[m]), key=lambda m: sum(t["mood"] == m for t in D["tracks"].values()) + sum(p[0] == m for p in picked))
        picked.append((m, waiting[m].pop(0)))
    if not picked: print("Nothing new found (no connection, or YouTube refused the search)."); return 1
    for m, p in picked: print(f"  {m:<17} {p.get('duration', 0):>4.0f}s" + ("" if QUIET else f"  {p.get('title', '')[:70]}"))
    print(f"{len(picked)} sounds, about {sum(p.get('duration') or 30 for _, p in picked) * 16 / 1000:.1f} MB.")
    if not a.yes: print("Run again with --yes to download them."); return 0
    added = 0
    for m, p in picked:
        try: ok = fetch(m, p, D)
        except (subprocess.CalledProcessError, OSError, RuntimeError, ValueError): ok = False
        added += ok; print(f"  {m}: {'added' if ok else 'skipped (no download, or already have it)'}")
        MANIFEST.write_text(json.dumps(D, ensure_ascii=False), encoding="utf-8")
    print(f"{added} added, {len(D['tracks'])} in the library."); return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(main())
