"""Studies the channels in config/role_models.json: looks at their last 15 posts, downloads the 3 most viewed (up to 720p), measures them and deletes them.
Only numbers are kept, in config/style_profiles.json.
   python harvest_role_models.py            shows what it would download and stops
   python harvest_role_models.py --yes      does it"""
import argparse, json, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import analyze_reference as A, style
from common import ytdlp
TMP = ROOT / "temp/role_refs"

def best_posts(url, n=3):
    c, o, e = ytdlp("--flat-playlist", "--playlist-end", "15", "--dump-json", "--ignore-errors", "--no-warnings", url, timeout=90, cookies=False); got = []
    for l in o.splitlines():
        try: got.append(json.loads(l))
        except ValueError: pass
    if not got:
        why = (e.strip().splitlines() or ["no posts"])[-1][:160]; print(f"  skipped {url}: " + ("Instagram wants a login (add credentials/ig_cookies.txt, or sign in to Instagram in Chrome and close Chrome)" if "instagram" in url else why)); return []
    return sorted([g for g in got if 5 <= (g.get("duration") or 20) <= 90], key=lambda g: -(g.get("view_count") or 0))[:n]

def words_in(post):
    """Words in the post's own caption, hashtags left out. Only the count is kept."""
    return len([w for w in (post.get("title") or "").split() if not w.startswith(("#", "@"))])

def study(yes=False, reject=None):
    models = json.loads((ROOT / "config/role_models.json").read_text(encoding="utf-8")); plan = []
    presets = [k for k in models if not k.startswith("_")]
    for preset in presets:
        for url in [u.strip() for u in models.get(preset, []) if u.strip()]:
            for g in best_posts(url): plan.append((preset, url, g.get("url") or g.get("webpage_url"), g.get("view_count") or 0, g.get("duration"), words_in(g)))
    if not plan: print("Nothing to study."); return False
    for preset, _, u, v, d, _ in plan: print(f"  {preset:<16} {v:>12,} views  {d or '?'}s  {u}")
    print(f"\n{len(plan)} videos, about {len(plan) * 3}-{len(plan) * 8} MB of data. Each is deleted right after measuring.")
    if not yes: print("Run again with --yes to download them."); return False
    D = style.data(); TMP.mkdir(parents=True, exist_ok=True)
    for preset, channel, url, views, _, said in plan:
        ytdlp("-f", "best[height<=1280][ext=mp4]/bestvideo[height<=1280]+bestaudio/best", "--merge-output-format", "mp4", "--max-filesize", "60M", "--no-playlist", "-o", str(TMP / "%(id)s.%(ext)s"), url, timeout=180, cookies=False)
        for f in list(TMP.glob("*.mp4")):
            try:
                m = {**A.analyse(f), "post_words": said}; why = reject(m, f) if reject else None
                if why: print(f"  skipped {f.stem} [{preset}]: {why}"); continue
                D["references"][f"{f.stem}"] = {"preset": preset, "channel": channel, "views": views, "measured": m}; print(f"  measured {f.stem} [{preset}]")
            except (RuntimeError, OSError, ValueError) as x: print(f"  could not measure {url}: {x}")
        for f in TMP.iterdir(): f.unlink()                                  # nothing of the video is kept
    for p in presets: A.update(D, p, reject)
    A.save(D); shutil.rmtree(TMP, ignore_errors=True); return True

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--yes", action="store_true"); study(ap.parse_args().yes)
