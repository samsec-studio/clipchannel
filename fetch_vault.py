"""Run once a day on YOUR OWN PC to stage fresh raw source clips into the private R2 vault.

It is an ordinary, honest fetcher: it uses yt-dlp's standard client (via tools/common.ytdlp, which
carries the program's normal User-Agent and only your own saved logins), reads public RSS feeds and the
public "Most Replayed" heatmap, and respects the repo's permission flow for Reddit. It does NOT rotate
IPs, spoof browsers, or try to dodge any platform's rate limits; running it from home is just convenience.

What it does, per lane:
  football : for each channel in config/vault_sources.json -> read the Atom RSS feed -> for recent videos
             read the yt-dlp heatmap -> take the single hottest 14-18s window -> slice it (up to 1440p)
             -> upload to R2 under raw/football/
  kdrama   : slice the windows listed in config/vault_sources.json["kdrama_clips"] (your own vetted links;
             burned-in subtitles are rejected later by visual_director's burned_text gate, which scores them 0)
  reddit   : DISCOVERY ONLY here. Downloading a Reddit clip for posting needs the owner's yes, so this lane
             just prints the candidates and the exact reddit_scout command to run once you have permission.

Nothing is downloaded or uploaded without --yes. Rights holders can still mute, block or strike anything
sourced this way; this only stages raw material for you to review and edit.

  python fetch_vault.py                       show what each lane would fetch (dry run)
  python fetch_vault.py --yes                  fetch football + kdrama and upload to R2
  python fetch_vault.py --lane football --yes
"""
import argparse, json, re, sys, urllib.request, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from common import ytdlp
import fastslice
r2 = __import__("r2")

SOURCES = ROOT / "config/vault_sources.json"
CLIP_LO, CLIP_HI = 14.0, 18.0
UA = "fetch_vault (clipchannel; yt-dlp)"                          # honest: says what it is, not a browser


def cfg():
    return json.loads(SOURCES.read_text(encoding="utf-8")) if SOURCES.exists() else {}


def rss_video_ids(channel_id, limit=6):
    """Recent video ids from a channel's public Atom feed. Empty on any failure."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            xml = r.read().decode("utf-8", "replace")
    except OSError:
        return []
    return list(dict.fromkeys(re.findall(r"<yt:videoId>([\w-]{11})</yt:videoId>", xml)))[:limit]


def heatmap_peak(video_id):
    """The hottest 14-18s window of a video from its yt-dlp heatmap, as (start, end), or None."""
    c, out, _ = ytdlp("--dump-json", "--skip-download", "--no-warnings", f"https://www.youtube.com/watch?v={video_id}", timeout=120)
    if c != 0 or not out.strip():
        return None
    try:
        info = json.loads(out.splitlines()[0])
    except ValueError:
        return None
    heat = info.get("heatmap") or []
    dur = float(info.get("duration") or 0)
    if not heat or dur < CLIP_LO:
        return None
    best = max(heat, key=lambda h: h.get("value", 0))
    mid = (float(best["start_time"]) + float(best["end_time"])) / 2
    span = min(CLIP_HI, max(CLIP_LO, 16.0))
    start = max(0.0, min(mid - span / 2, dur - span))
    return round(start, 2), round(start + span, 2), info.get("title", "")[:100]


def football(yes):
    chans = cfg().get("football_youtube_channels", [])
    if not chans:
        print("  football: add channel ids to config/vault_sources.json['football_youtube_channels'] first."); return 0
    staged = 0
    for ch in chans:
        cid = ch["channel_id"] if isinstance(ch, dict) else ch
        for vid in rss_video_ids(cid):
            peak = heatmap_peak(vid)
            if not peak:
                continue
            a, b, title = peak
            key = f"raw/football/{vid}_{int(a)}_{int(b)}.mp4"
            if r2.list_keys(key):                                 # already staged
                continue
            print(f"  football: {vid} {a:.1f}-{b:.1f}s" + ("" if __import__('os').environ.get('GITHUB_ACTIONS') else f"  {title}"))
            if yes:
                with tempfile.TemporaryDirectory() as d:
                    out = Path(d) / "clip.mp4"
                    try:
                        fastslice.fetch(f"https://www.youtube.com/watch?v={vid}", a, b, out, height=1440)
                        if out.exists() and r2.upload(out, key):
                            staged += 1
                    except Exception as x:                        # noqa: BLE001
                        print(f"    skipped ({type(x).__name__})")
            break                                                 # one best moment per channel per run
    print(f"  football: {staged} staged." if yes else "  football: run with --yes to stage these.")
    return staged


def kdrama(yes):
    clips = cfg().get("kdrama_clips", [])
    if not clips:
        print("  kdrama: add vetted {url,start,end} entries to config/vault_sources.json['kdrama_clips'] first."); return 0
    staged = 0
    for i, c in enumerate(clips):
        a = float(c["start"]); b = min(float(c["end"]), a + CLIP_HI); b = max(b, a + CLIP_LO)
        key = f"raw/kdrama/{re.sub(r'[^A-Za-z0-9]+', '_', c['url'])[-40:]}_{int(a)}.mp4"
        if r2.list_keys(key):
            continue
        print(f"  kdrama: {c['url'][:60]} {a:.1f}-{b:.1f}s")
        if yes:
            with tempfile.TemporaryDirectory() as d:
                out = Path(d) / "clip.mp4"
                try:
                    fastslice.fetch(c["url"], a, b, out, height=2160)
                    if out.exists() and r2.upload(out, key):
                        staged += 1
                except Exception as x:                            # noqa: BLE001
                    print(f"    skipped ({type(x).__name__})")
    print(f"  kdrama: {staged} staged." if yes else "  kdrama: run with --yes to stage these.")
    return staged


def reddit(yes):
    """Discovery only. Downloading for posting needs the owner's permission, via reddit_scout."""
    print("  reddit: discovery is read-only here. To stage a clip you have permission to repost, run:")
    print('         python reddit_scout.py --get <v.redd.it URL> --permission "<how the owner said yes>"')
    print("         then upload the saved file to R2 raw/reddit/ yourself, or re-run with that path.")
    return 0


LANES = {"football": football, "kdrama": kdrama, "reddit": reddit}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lane", choices=list(LANES), help="only this lane (default: football + kdrama)")
    ap.add_argument("--yes", action="store_true", help="actually fetch and upload")
    a = ap.parse_args()
    if not r2.configured():
        print("Note: R2 is not set up, so nothing can be uploaded. Set R2_* in .env to enable staging.\n")
    lanes = [a.lane] if a.lane else ["football", "kdrama"]
    total = 0
    for name in lanes:
        print(f"[{name}]")
        total += LANES[name](a.yes)
    print(f"\n{'Staged' if a.yes else 'Would stage'} {total} clip(s) into R2 raw/." if r2.configured() else "\nDone (R2 off).")
