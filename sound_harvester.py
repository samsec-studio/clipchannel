"""Fetches short trending sounds by mood, levels them and notes where the beat drops.
   python sound_harvester.py                    shows what it would fetch and stops
   python sound_harvester.py --yes              fetches up to 10 new sounds
   python sound_harvester.py --yes --mood sfx_pack --count 3
   python sound_harvester.py --url LINK --mood football_aura --name "MONTAGEM DANZA slowed"     one sound from a link
   python sound_harvester.py --list config/sounds.json                                         every sound in the list not fetched yet
A link's sound goes to assets/audio/trending/ and is used by the preset named as its mood.
Files go to assets/audio/harvested/<mood>/ with the list in assets/audio/audio_manifest.json. Neither is ever committed:
most trending sounds belong to someone, and a platform can mute, claim or strike a video that uses them."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile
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

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true"); ap.add_argument("--count", type=int, default=10); ap.add_argument("--mood", choices=[*MOODS, *PRESETS])
    ap.add_argument("--url", help="take the sound of this one post"); ap.add_argument("--name", default="", help="its name: used for the file and as a fallback search"); ap.add_argument("--list", help="a JSON list of {url, mood, name}")
    ap.add_argument("--cookies-from-browser", default="", help="only if a link needs a login, e.g. chrome")
    ap.add_argument("--process", action="store_true", help="apply the slowed+reverb+sub-bass DSP to your OWN tracks in assets/audio/trending/ (writes *_sr.mp3)")
    a = ap.parse_args()
    if a.process:
        import dsp; return dsp._library(yes=True)
    if a.url:
        if not a.mood: ap.error("--url needs --mood")
        return linked([{"url": a.url, "mood": a.mood, "name": a.name}], a.cookies_from_browser)
    if a.list: return linked(json.loads(Path(a.list).read_text(encoding="utf-8")), a.cookies_from_browser)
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
