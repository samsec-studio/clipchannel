"""One step for TikTok (user, 2026-12-31): takes the two Zernio keys from .env, finds the three TikTok accounts, tests them, and brings keys and account ids to GitHub Actions and to the Worker clip-drip.
Paste here, on this PC only: ZERNIO_API_KEY (Doomroast and Lumacue) and ZERNIO_API_KEY_NEARR in .env.
   python tools/sync_zernio.py            finds, tests, sends to both places
   python tools/sync_zernio.py --check    only finds and tests; nothing is sent
   python tools/sync_zernio.py --empty    afterwards: empties the two keys in .env, only when all five names stand in both places
Values go through standard input, never into a command line, a file or the screen. No Zernio connection is made, moved or removed here."""
import json, os, re, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import notify, sync_instagram as si, tiktok_publisher as tk
KEYS = ("ZERNIO_API_KEY", "ZERNIO_API_KEY_NEARR"); NAMES = (*KEYS, *(i for _, i in tk.ZERNIO_ENV.values()))

def find():
    """{name: value} of all five; stops when an account is missing, wrong or cannot post."""
    out = {k: notify.setting(k) for k in KEYS}; seen = {}
    if lost := [k for k, v in out.items() if not v]: sys.exit("Empty in .env: " + ", ".join(lost))
    for channel, (key, name) in tk.ZERNIO_ENV.items():
        if key not in seen: seen[key] = tk.zernio("accounts?platform=tiktok", out[key]).get("data") or []
        mine = [a["id"] for a in seen[key] if a.get("platform") == "tiktok" and str(a.get("username", "")).lstrip("@").lower() == tk.handle(channel).lower()]
        if len(mine) != 1: sys.exit(f"@{tk.handle(channel)}: {len(mine)} TikTok accounts with that name behind {key}. Connect it in Zernio, then run this again.")
        out[name] = os.environ[name] = mine[0]
    good = tk.health(); [print(f"  {said}") for _, said in good.values()]
    if not all(g for g, _ in good.values()): sys.exit("Nothing was sent anywhere: put that right first.")
    return out

def run(cmd, text=None, cwd=None):
    r = subprocess.run(cmd, input=text.encode() if text else None, cwd=cwd, capture_output=True, timeout=110); return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

def hide(text, values):
    for v in values: text = text.replace(v, "***")
    return " ".join(re.sub(r"\x1b\[[0-9;]*m", "", text).split())[-300:]

def wrangler(): return [shutil.which("npx") or sys.exit("Node.js is not on this PC"), "--yes", "wrangler@4", "secret"]

def there():
    """The names that stand in both places. Names only: nobody can read the values back."""
    a = run([si.gh(), "secret", "list", "-R", si.REPO, "--json", "name"]); b = run([*wrangler(), "list"], cwd=si.WORKER)
    if a[0] or b[0]: sys.exit("GitHub or Cloudflare did not answer.")
    return {x["name"] for x in json.loads(a[1])} & {x["name"] for x in json.loads(b[1][b[1].index("["):])}

def main(a):
    if "--empty" in a:
        have = there()
        if lost := [n for n in NAMES if n not in have]: sys.exit("Not in both places yet: " + ", ".join(lost) + ". The keys stay in .env.")
        f = ROOT / ".env"; old = f.read_bytes(); new = re.sub(rb"(?m)^(ZERNIO_API_KEY(?:_NEARR)?=)[^\r\n]*", rb"\1", old); f.write_bytes(new); print("The two Zernio keys are out of .env; every other line is as it was."); return 0
    print("TikTok accounts at Zernio:"); found = find()
    if "--check" in a: return 0
    print("Sending:"); ok = True
    for n, v in found.items():
        code, _, err = run([si.gh(), "secret", "set", n, "-R", si.REPO], v); ok &= not code; print(f"  GitHub {n}: " + ("up to date" if not code else hide(err, found.values())))
    code, said, err = run([*wrangler(), "bulk"], json.dumps(found), si.WORKER); ok &= not code; print("  Cloudflare clip-drip: " + ("all five are up to date" if not code else hide(err or said, found.values())))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    if [x for x in sys.argv[1:] if x not in ("--check", "--empty")]: sys.exit(__doc__)
    try: sys.exit(main(sys.argv[1:]))
    except (tk.ZernioError, OSError, subprocess.TimeoutExpired) as x: sys.exit(hide(str(x), [v for k in KEYS if (v := notify.setting(k))]))
