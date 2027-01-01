"""GitHub Actions only: writes the secrets to credentials/. Accepts plain text or base64. Never prints what is inside."""
import base64, json, os, re, sys
from common import ROOT
D = ROOT / "credentials"; D.mkdir(exist_ok=True); bad = 0

def hide(name, v):
    """GitHub hides only the whole secret by itself. This also hides each value inside it (tokens, client secret, cookie values) from the public log."""
    if not os.environ.get("GITHUB_ACTIONS"): return
    if name.endswith("COOKIES_TXT"): found = [l.split("\t")[-1] for l in v.splitlines() if l.count("\t") >= 6]
    else:
        def walk(x): return [s for y in (x.values() if isinstance(x, dict) else x) for s in walk(y)] if isinstance(x, (dict, list)) else [x] if isinstance(x, str) else []
        found = walk(json.loads(v))
    for s in found:
        if len(s) >= 8 and "\n" not in s and not s.startswith("http"): print(f"::add-mask::{s}", flush=True)

import tube_proxy
if os.environ.get("GITHUB_ACTIONS"):
    for s in tube_proxy.secrets(): print(f"::add-mask::{s}", flush=True)      # every part of the proxy addresses, also of a list
if any(os.environ.get(n, "").strip() for n in tube_proxy.NAMES): print(f"proxy addresses: {len(tube_proxy.pool())}")

def plain(v, ok):
    if ok(v): return v
    try: w = base64.b64decode(re.sub(r"\s", "", v), validate=True).decode("utf-8-sig")
    except ValueError: return None
    return w if ok(w) else None
def is_json(v):
    try: return isinstance(json.loads(v), dict)
    except ValueError: return False

for name, file, ok in (("YT_CLIENT_SECRETS", "client_secrets.json", is_json), ("YT_TOKEN_JSON", "token.json", is_json), ("YT_TOKEN_DOOMROAST", "token_doomroast.json", is_json), ("YT_TOKEN_LUMACUE", "token_lumacue.json", is_json), ("YT_TOKEN_NEARR", "token_nearr.json", is_json), ("IG_ACCOUNTS_JSON", "instagram.json", is_json), ("REDDIT_APP_JSON", "reddit.json", is_json), ("YT_COOKIES_TXT", "cookies.txt", lambda v: ".youtube.com\t" in v),
                       ("IG_COOKIES_TXT", "ig_cookies.txt", lambda v: ".instagram.com\t" in v), ("REDDIT_COOKIES_TXT", "reddit_cookies.txt", lambda v: ".reddit.com\t" in v)):
    v = os.environ.get(name, "").strip().lstrip("\ufeff")
    if not v: print(f"{name}: not set"); continue
    v = plain(v, ok)
    if v is None: print(f"::error::{name} is set but is not in the right format. See GITHUB_CLOUD_SETUP.md."); bad = 1; continue
    if name.endswith("COOKIES_TXT"): v = "# Netscape HTTP Cookie File\n" + "\n".join(l for l in v.splitlines() if l.strip() and not l.startswith("# ")) + "\n"
    hide(name, v); p = D / file; p.write_text(v, encoding="utf-8", newline="\n"); p.chmod(0o600); print(f"{name}: ready")
sys.exit(bad)
