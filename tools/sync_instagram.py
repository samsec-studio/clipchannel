"""One step for a new Instagram login (user, 2026-12-31): reads it, tests all three accounts, and only then brings it to GitHub Actions and to the Cloudflare Worker clip-drip.
Where to paste, on this PC only: META_APP_ID, META_APP_SECRET and META_ACCESS_TOKEN in .env, or a finished credentials/instagram.json.
   python tools/sync_instagram.py              builds instagram.json when the three META_ lines are filled, tests, sends it to both places
   python tools/sync_instagram.py --check      only tests; nothing is changed and nothing is sent anywhere
   python tools/sync_instagram.py --github     only GitHub (or --cloudflare: only the Worker)
   python tools/sync_instagram.py --missing-ok also when one of the accounts is not linked yet; an account whose login is refused still stops everything
Both places get the one secret they read, IG_ACCOUNTS_JSON. The app secret and the user token stay here: nothing on GitHub or in the Worker uses them, and a copy there could only leak.
Values go through standard input, never into a command line, a file or the screen."""
import json, os, re, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, notify
REPO, WORKER, SECRET = "samsec-studio/clipchannel", ROOT / "cloudflare/drip-publisher", "IG_ACCOUNTS_JSON"
NEEDS = ("instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement"); NICE = {"instagram_manage_comments": "the first comment", "instagram_manage_insights": "views and watch time"}

def gh(): return shutil.which("gh") or next((str(f) for f in [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/gh/bin/gh.exe"] if f.is_file()), None)

def fresh():
    """New Page logins from the three META_ lines in .env. Without them the file is taken as it is."""
    app, secret, token = (notify.setting(k) for k in ("META_APP_ID", "META_APP_SECRET", "META_ACCESS_TOKEN"))
    if not token: print("No META_ACCESS_TOKEN in .env, so credentials/instagram.json is taken as it is."); return
    if token.startswith("IG"): sys.exit("META_ACCESS_TOKEN is an Instagram token (it starts with IG). The engine posts through Facebook Pages: make a user token in the Graph API Explorer instead (it starts with EAA).")
    if not (app and secret): sys.exit("META_ACCESS_TOKEN is filled, but META_APP_ID or META_APP_SECRET is empty in .env.")
    if insta.FILE.exists(): shutil.copyfile(insta.FILE, insta.FILE.with_name("instagram.old.json"))
    if not insta.build(app, secret, token): sys.exit("That token leads to none of the three accounts. Nothing was changed.")

def permissions(token):
    """What this login may do, asked of Meta with the app's own login; None without the app secret."""
    app, secret = notify.setting("META_APP_ID"), notify.setting("META_APP_SECRET")
    if not (app and secret): return None
    d = insta.graph("debug_token?" + insta.urllib.parse.urlencode({"input_token": token}), f"{app}|{secret}").get("data", {}); return {"scopes": set(d.get("scopes") or []), "ends": d.get("expires_at") or 0}

def test():
    """(accounts that work, accounts that are not there yet, faults)"""
    A = insta.accounts(); C = insta.channels(); good, missing, faults = [], [], []
    for name, c in C.items():
        a, who = A.get(name), c["handle"]
        if not isinstance(a, dict): missing.append(who); print(f"  {who}: NOT in the file yet"); continue
        if not re.fullmatch(r"\d{10,20}", str(a.get("ig_id", ""))) or not a.get("token"): faults.append(who); print(f"  {who}: its entry needs ig_id (numbers only) and token"); continue
        try:
            page = insta.graph("me?fields=id,name", a["token"]); ig = insta.graph(f"{a['ig_id']}?fields=id,username", a["token"])
            if str(ig.get("username", "")).lower() != who.lstrip("@").lower() or str(ig.get("id")) != str(a["ig_id"]): faults.append(who); print(f"  {who}: WRONG account, this login answers as @{ig.get('username')}"); continue
            said = f"  {who}: works (account ...{str(ig['id'])[-4:]}, Page answers)" if page.get("id") else f"  {who}: works"
            p = permissions(a["token"])
            if p:
                lost = [s for s in NEEDS if s not in p["scopes"]]; said += f"; MISSING permission: {', '.join(lost)}" if lost else ""; said += "".join(f"; without {s} there is no {w}" for s, w in NICE.items() if s not in p["scopes"]); said += "; does not run out" if not p["ends"] else f"; runs out on {time.strftime('%d %b %Y', time.gmtime(p['ends']))}"
                if lost: faults.append(who); print(said); continue
            good.append(name); print(said)
        except RuntimeError as x: faults.append(who); print(f"  {who}: {x}")
    return good, missing, faults

def give(name, cmd, text, cwd=None):
    """The value goes in through standard input. What the tool prints is only shown when it fails, without the value."""
    try: r = subprocess.run(cmd, input=text.encode(), cwd=cwd, capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as x: print(f"  {name}: did not work ({type(x).__name__})"); return False
    if r.returncode:
        why = (r.stderr or r.stdout).decode("utf-8", "replace"); [why := why.replace(a["token"], "***") for a in json.loads(text).values()]
        print(f"  {name}: did not work. " + " ".join(re.sub(r"\x1b\[[0-9;]*m", "", why).split())[-300:]); return False
    print(f"  {name}: {SECRET} is up to date"); return True

def main(a):
    if "--check" not in a: fresh()
    if not insta.accounts(): print("No credentials/instagram.json yet, and nothing to build it from."); return 1
    print("Instagram:"); good, missing, faults = test()
    if faults: print("Nothing was sent anywhere: put these right first: " + ", ".join(faults)); return 1
    if "--check" in a: return 1 if missing else 0
    if missing and "--missing-ok" not in a: print(f"Nothing was sent anywhere: {', '.join(missing)} is not linked yet. To go on with the others: --missing-ok"); return 1
    text = json.dumps({k: {f: v[f] for f in ("username", "ig_id", "token") if f in v} for k, v in insta.accounts().items() if k in good}); ok = True; both = not {"--github", "--cloudflare"} & set(a); print("Sending:")
    if both or "--github" in a: ok &= give("GitHub", [gh(), "secret", "set", SECRET, "-R", REPO], text) if gh() else bool(print("  GitHub: the tool gh is not on this PC"))
    if both or "--cloudflare" in a:
        npx = shutil.which("npx"); ok &= give("Cloudflare clip-drip", [npx, "--yes", "wrangler@4", "secret", "put", SECRET], text, WORKER) if npx else bool(print("  Cloudflare: Node.js is not on this PC"))
        if not ok: print("  (Cloudflare needs its login once: npx wrangler login, in the folder cloudflare/drip-publisher)")
    if ok and notify.setting("META_ACCESS_TOKEN"): print("Done. You can now empty META_ACCESS_TOKEN in .env: it has done its work.")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); bad = [x for x in sys.argv[1:] if x not in ("--check", "--github", "--cloudflare", "--missing-ok")]
    if bad: sys.exit(__doc__)
    try: sys.exit(main(sys.argv[1:]))
    except RuntimeError as x: sys.exit(str(x))
