"""Finds the best moments of a long YouTube stream without downloading the video.
   python vod_miner.py "URL"              captions, chapters, replay heatmap, comments -> temp/candidates.json
   python vod_miner.py "URL" --allow-audio    no captions? also fetch the smallest audio (about 150 MB for 7 hours)
   python vod_miner.py --slices plans/a.json plans/b.json   fetch only those parts in 1080p, render to output/, clean up"""
import argparse, json, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path.insert(0, str(ROOT / "tools")); TEMP = ROOT / "temp"
sys.stdout.reconfigure(encoding="utf-8")
from common import ytdlp
hms = lambda t: f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{int(t % 60):02d}"

def yt(*a, timeout=900):
    c, o, e = ytdlp("--no-playlist", "--retries", "20", "--socket-timeout", "20", *a, timeout=timeout); return c, o + e

def fetch(url, audio, comments):
    TEMP.mkdir(exist_ok=True); vid = re.search(r"(?:v=|youtu\.be/|live/|shorts/)([\w-]{11})", url)
    if not vid: sys.exit("That is not a link to one video. It should look like https://www.youtube.com/watch?v=XXXXXXXXXXX")
    old = TEMP / "vod.info.json"
    if old.exists() and json.loads(old.read_text(encoding="utf-8")).get("id") != vid[1]:
        for f in [*TEMP.glob("vod*"), *TEMP.glob("com.*"), TEMP / "transcript.json", TEMP / "candidates.json"]: f.unlink(missing_ok=True)
    if not old.exists():
        c, o = yt("--write-auto-subs", "--write-subs", "--sub-lang", "en", "--sub-format", "vtt", "--write-info-json", "--skip-download", "-o", "temp/vod", url)
        if not old.exists(): sys.exit("YouTube did not return the video details:\n" + o[-800:])
    info = json.loads(old.read_text(encoding="utf-8"))
    if comments and not (TEMP / "com.info.json").exists():                 # viewers often post times of funny moments
        c, _ = yt("--skip-download", "--write-comments", "--write-info-json", "--extractor-args", f"youtube:max_comments={comments},{comments},0,0;comment_sort=top", "-o", "temp/com", url, timeout=300)
        if c is None: print("Comments took too long, going on without them.")
    import score_windows as sw
    vtt = TEMP / "vod.en.vtt"
    if vtt.exists():
        segs = sw.parse_vtt(vtt); (TEMP / "transcript.json").write_text(json.dumps({"source": "youtube captions", "segments": segs}, ensure_ascii=False), encoding="utf-8"); (TEMP / "captions").mkdir(exist_ok=True); shutil.copyfile(TEMP / "transcript.json", TEMP / f"captions/{info['id']}.json")
    elif not (TEMP / "transcript.json").exists():
        sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in info["formats"] if f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
        if not audio: sys.exit(f"No English captions on this video. The smallest audio is about {min([s for s in sizes if s] or [0]) / 1e6:.0f} MB. Add --allow-audio to download it.")
        c, o = yt("-f", "worstaudio", "-o", "temp/vod_audio.m4a", url, timeout=7200)
        if c: sys.exit(o[-800:])
        subprocess.run([sys.executable, "tools/transcribe.py", "temp/vod_audio.m4a", "--lang", "en"], cwd=ROOT, check=True); (ROOT / "work/vod_audio.json").replace(TEMP / "transcript.json")
    used = sum(f.stat().st_size for f in TEMP.iterdir() if f.is_file() and f.suffix in (".vtt", ".m4a") or f.name.endswith("info.json"))
    return sw.score(), used

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("url", nargs="?"); ap.add_argument("--allow-audio", action="store_true"); ap.add_argument("--comments", type=int, default=300); ap.add_argument("--slices", nargs="+"); ap.add_argument("--preview", action="store_true", help="also save a small 480p copy"); ap.add_argument("--keep", action="store_true", help="keep the downloaded parts")
    a = ap.parse_args(); t0 = time.time()
    if a.url and Path(a.url).is_file():                                    # a video file on this PC: look for silent action and emotion
        import visual_emotion_miner; visual_emotion_miner.run(a.url); sys.exit()
    if a.slices:
        import slices; slices.run(a.slices, yt, a.keep, a.preview)
    elif a.url:
        r, used = fetch(a.url, a.allow_audio, a.comments)
        print(f"{r['title']}  ({hms(r['duration'])})\nsignals used: {', '.join(r['signals'])}\n")
        for c in r["candidates"]: print(f"{c['rank']:2d}. {hms(c['start'])}-{hms(c['end'])}  score {c['score']:5.2f}  {c['chapter']}  | {', '.join(c['why'])} | {', '.join(c['reactions'][:7])}")
        print(f"\nSaved temp/candidates.json. About {used / 1e6:.1f} MB of data kept, {time.time() - t0:.0f}s.")
    else: ap.print_help()
