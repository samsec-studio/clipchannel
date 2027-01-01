"""The one-tap daily batch: a single Telegram card for everything waiting, and the staggered WAT slots.

It is additive. Clips are still rendered and held in the cloud-drop release exactly as before (each with its
own Approve button as a fallback). This adds:
  - `summary`  : read the names of the pending clips in the release and send ONE "Approve & Schedule All" card.
  - slot_for() : the next staggered WAT posting slot (post_times_utc in config/auto.json), with a +15 min
                 fallback when a slot time has already passed, so a tap still goes out today.
  - skip store : a small batch_skips.json asset in the release; tools/approvals.py excludes skipped clips.

Build logs are public, so nothing here prints a title, link or clip id.

  python tools/batch.py summary       send today's card (run after the daily render, before 6:00 AM WAT)
"""
import json, re, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools"))
import notify, r2

SKIPS = "batch_skips.json"
CONFIG = ROOT / "config/auto.json"
PENDING = re.compile(r"^pending_([0-9a-f]{16})\.enc$")


def today_id():
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def assets():
    try:
        return json.loads(notify.gh("view", notify.RELEASE, "--json", "assets"))["assets"]
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError):
        return []


def pending_vids():
    """The ids of clips waiting in the release, newest first."""
    out = []
    for a in sorted(assets(), key=lambda a: a.get("createdAt", ""), reverse=True):
        m = PENDING.match(a["name"])
        if m:
            out.append(m.group(1))
    return out


def vault_vids():
    """The ids of finished vault clips that were neither approved, rejected nor posted yet, newest first. Not those whose preview never reached you (unseen)."""
    if not r2.ready(): return []
    try:
        gone = {k.rsplit("/", 1)[-1][:-5].rsplit("_", 1)[-1] for p in ("queue/", "posted/") for k, _, _ in r2.listing(p)} | {k[5:-5] for k, _, _ in r2.listing("taps/")}      # taps/: approved or rejected before
        return [k[6:-5] for k, _, _ in sorted(r2.listing("clips/"), key=lambda q: q[2], reverse=True) if re.fullmatch(r"clips/[0-9a-f]{16}\.json", k) and k[6:-5] not in gone]
    except r2.R2Error: print("the vault did not answer"); return []


def read_skips():
    if not any(a["name"] == SKIPS for a in assets()):
        return set()
    try:
        with tempfile.TemporaryDirectory() as d:
            notify.gh("download", notify.RELEASE, "--pattern", SKIPS, "--dir", d, "--clobber")
            return set(json.loads((Path(d) / SKIPS).read_text(encoding="utf-8")))
    except (subprocess.CalledProcessError, OSError, ValueError):
        return set()


def write_skips(vids):
    try:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / SKIPS; p.write_text(json.dumps(sorted(vids)), encoding="utf-8")
            notify.gh("upload", notify.RELEASE, str(p), "--clobber")
            return True
    except (subprocess.CalledProcessError, OSError):
        return False


def add_skip(vid):
    s = read_skips(); s.add(vid); return write_skips(s)


def slots_utc():
    try:
        s = json.loads(CONFIG.read_text(encoding="utf-8")).get("post_times_utc") or []
    except (OSError, ValueError):
        s = []
    return sorted(s) or ["08:00", "11:30", "15:00", "18:30", "21:00"]


def slot_for(index, now=None):
    """The ISO-8601 UTC time for the index-th clip of the batch: the index-th WAT slot, rolling to later days
    as the index grows. A slot already in the past becomes now + 15 min (staggered), so the tap still posts today."""
    now = now or datetime.now(timezone.utc); slots = slots_utc(); day, pos = divmod(index, len(slots))
    hh, mm = map(int, slots[pos].split(":"))
    when = (now + timedelta(days=day)).replace(hour=hh, minute=mm, second=0, microsecond=0)
    if when <= now + timedelta(minutes=2):
        when = now + timedelta(minutes=15 + index * 2)                 # +15 min fallback, lightly staggered
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def send_summary():
    if not notify.ready():
        print("Telegram is not set up."); return 1
    skipped = read_skips(); held, vault = [[v for v in vids if v not in skipped] for vids in (pending_vids(), vault_vids())]; live = held + vault
    if not live:
        print("Nothing waiting; no card sent."); return 0
    if notify.preview_only():                                               # nothing can be scheduled, so there is no "all" button
        print("preview: no batch card"); return 0
    slots = slots_utc()
    text = (f"🎬 Daily batch: {len(live)} clip(s) ready.\n"
            f"Tap once to approve them all, each on its own account.\n"
            + (f"• {len(held)} go to YouTube, Instagram and TikTok (where a login exists), spread over {', '.join(slots)} UTC.\n" if held else "")
            + (f"• {len(vault)} from the vault go into the Instagram queue, one per slot.\n" if vault else "") +
            f"To drop one first, tap ❌ Reject under that clip above, then approve the batch.\n"
            f"Nothing posts unless the repository variable UPLOAD is true.")
    ok = notify.summary(text, today_id())
    print("summary card sent" if ok else "summary card could not be sent"); return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if len(sys.argv) > 1 and sys.argv[1] == "summary":
        sys.exit(send_summary())
    print(__doc__)
