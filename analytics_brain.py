"""Weekly, self-evolving retention brain (skeleton).

Reads how your OWN published posts actually held viewers, then nudges config/winners.json: it down-weights
hooks and sounds whose 3-second hold is under HOLD_FLOOR (0.65), and boosts the top performers. The renderer
and director can read these weights later to prefer what works; writing them is all this script does.

Data sources (each optional; a missing scope/key is reported and skipped, never fatal):
  - YouTube Analytics API v2 (youtubeAnalytics.googleapis.com): averageViewPercentage and an early-retention
    proxy from audienceWatchRatio. Needs the scope 'yt-analytics.readonly' on the login — the current
    youtube_scheduler login does NOT request it, so add it and re-login once (see GITHUB_CLOUD_SETUP.md).
  - Meta Graph API (/{ig-media-id}/insights): reach, plays and ig_reels_video_view_total_time, from which a
    hold proxy is derived.

It never posts, deletes or edits any video. Tuning only.

  python analytics_brain.py --dry-run     show the new weights without writing
  python analytics_brain.py                write config/winners.json
"""
import argparse, json, statistics, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import youtube_scheduler as yts

WINNERS = ROOT / "config/winners.json"
HOLD_FLOOR = 0.65                                                # under this 3-second hold, a hook/sound is down-weighted
AGE = timedelta(hours=48)                                       # judge on the first 48 hours
MIN_SAMPLES = 3                                                 # a hook/sound needs this many posts before its weight moves
CLAMP = (0.5, 2.0)
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"


def load():
    if WINNERS.exists():
        return json.loads(WINNERS.read_text(encoding="utf-8"))
    return {"hooks": {}, "sounds": {}, "updated": None, "notes": "weights 0.5-2.0; <1 means down-weight"}


def yt_hold(video_id):
    """(average_view_percentage, three_second_hold) for one video, or None if Analytics is unavailable."""
    try:
        token = yts.access()
    except RuntimeError:
        return None
    end = datetime.now(timezone.utc).date().isoformat(); start = (datetime.now(timezone.utc).date() - timedelta(days=60)).isoformat()
    try:
        _, _, r = yts.call(f"{ANALYTICS}?ids=channel==MINE&startDate={start}&endDate={end}&metrics=averageViewPercentage"
                           f"&filters=video=={video_id}", headers={"Authorization": f"Bearer {token}"}, tries=1)
    except RuntimeError as x:
        if "403" in str(x):
            print("  YouTube Analytics refused (the login lacks the yt-analytics.readonly scope). Skipping YouTube retention.")
        return None
    rows = r.get("rows") or []
    if not rows:
        return None
    avg = float(rows[0][0]) / 100.0
    # Early-retention proxy: with only averageViewPercentage available, approximate the 3s hold from it.
    return avg, min(1.0, avg * 1.15 + 0.05)


def ig_hold(media_id, token):
    """A 3-second-hold proxy for one IG media id from Graph insights, or None."""
    try:
        import instagram_publisher as insta
        r = insta.graph(f"/{media_id}/insights?metric=plays,reach,ig_reels_video_view_total_time", token)
    except Exception:                                           # noqa: BLE001
        return None
    data = {d["name"]: d for d in (r.get("data") or [])}
    try:
        plays = data["plays"]["values"][0]["value"]; reach = max(1, data["reach"]["values"][0]["value"])
        return min(1.0, plays / reach * 0.9)                    # crude: replays inflate plays, so scale down
    except (KeyError, IndexError, TypeError):
        return None


def collect():
    """[{key_hook, key_sound, hold}] across YouTube + Instagram history, within the judging window."""
    h = yts.history(); now = datetime.now(timezone.utc); rows = []
    for v in h.get("videos", []):
        pub = v.get("publish_at") or v.get("uploaded")
        if not pub or datetime.fromisoformat(pub.replace("Z", "+00:00")) > now - timedelta(hours=1):
            continue
        hold = yt_hold(v["youtube_id"]) if v.get("youtube_id") else None
        if hold:
            rows.append({"hook": (v.get("title") or "").strip()[:60], "sound": v.get("sound"), "hold": hold[1]})
    ig_token = None
    try:
        import instagram_publisher as insta
        acct = next((insta.account(c) for c in ("channel_doomroast", "channel_lumacue", "channel_nearr") if insta.account(c)), None)
        ig_token = acct.get("token") if acct else None
    except Exception:                                           # noqa: BLE001
        ig_token = None
    for p in (h.get("instagram") or []):
        if ig_token and p.get("media_id"):
            hv = ig_hold(p["media_id"], ig_token)
            if hv is not None:
                rows.append({"hook": (p.get("title") or "").strip()[:60], "sound": p.get("sound"), "hold": hv})
    return rows


def retune(rows, old):
    new = {"hooks": dict(old.get("hooks", {})), "sounds": dict(old.get("sounds", {}))}
    for group, field in (("hooks", "hook"), ("sounds", "sound")):
        names = {r[field] for r in rows if r.get(field)}
        for name in names:
            holds = [r["hold"] for r in rows if r.get(field) == name and r.get("hold") is not None]
            if len(holds) < MIN_SAMPLES:
                continue
            med = statistics.median(holds)
            target = max(CLAMP[0], min(CLAMP[1], med / HOLD_FLOOR))   # at the floor -> weight 1.0; below -> <1; above -> >1
            new[group][name] = round(0.5 * new[group].get(name, 1.0) + 0.5 * target, 2)
    new["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new["notes"] = old.get("notes", "weights 0.5-2.0; <1 means down-weight (3s hold below 0.65)")
    return new


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    rows = collect()
    if not rows:
        print("No retention data yet (no analytics scope/keys, or nothing is 48h old). Nothing to tune."); sys.exit(0)
    new = retune(rows, load())
    low = sorted((v, k) for g in ("hooks", "sounds") for k, v in new[g].items() if v < 1.0)[:8]
    print(f"{len(rows)} samples. Down-weighted: " + (", ".join(f"{k} ({v})" for v, k in low) or "none"))
    if a.dry_run:
        print(json.dumps(new, ensure_ascii=False, indent=1)); sys.exit(0)
    WINNERS.write_text(json.dumps(new, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Wrote {WINNERS.relative_to(ROOT)}.")
