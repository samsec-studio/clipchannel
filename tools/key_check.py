"""Once a day in the cloud (the job "keys" of daily_shorts.yml): does every login still work? One tiny reading question to each, and one Telegram message only when a login was really refused (user, 2026-12-31: Telegram is for finished previews and for this, nothing else).
No answer, a full quota, or YouTube and Reddit that refuse the machine are no expired logins: they only go to the log. Telegram's own reading login is looked at by telethon_harvester.py, so that the new account gets no extra call.
   python tools/key_check.py            asks, and tells the owner about what was refused
   python tools/key_check.py --quiet    asks, says it only here
Prints names only, never a value."""
import json, re, sys, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import instagram_publisher as insta, notify, r2, tiktok_publisher as tk, youtube_scheduler as yts
OK, NO, OFF, UNSURE = "works", "REFUSED", "not set", "no clear answer"
SHORT = {"channel_doomroast": "Doomroast", "channel_lumacue": "Lumacue", "channel_nearr": "NEARR"}

def ai(url, head, key):
    """A key of an AI provider. 403 can also mean that a key may not see the list of models, so only a clear word about the key itself counts."""
    if not key: return OFF
    try: urllib.request.urlopen(urllib.request.Request(url, headers={**head(key), "User-Agent": "clip-engine"}), timeout=30).close(); return OK
    except urllib.error.HTTPError as x: return NO if x.code == 401 or b"API_KEY_INVALID" in x.read() else UNSURE
    except OSError: return UNSURE

def vault():
    if not r2.ready(): return OFF
    try: r2.exists("state/series.json"); return OK
    except r2.R2Error as x: return NO if re.search(r"\b40[13]\b", str(x)) else UNSURE

def instagram(channel):
    a = insta.account(channel)
    if not a: return OFF
    try: insta.graph("me?fields=id", a["token"]); return OK
    except RuntimeError as x: return NO if re.search(r"\b190\b|\b40[13]\b|access token|session has", str(x), re.I) else UNSURE

def youtube(channel):
    f = ROOT / f"credentials/token_{channel.removeprefix('channel_')}.json"
    if not f.exists(): return OFF
    before = yts.TOKEN; yts.TOKEN = f
    try: yts.access(); return OK
    except RuntimeError as x: return NO if re.search(r"expired or was removed|not a complete login|\b401\b|invalid_client|unauthorized_client", str(x)) else UNSURE
    except (OSError, ValueError, KeyError): return UNSURE
    finally: yts.TOKEN = before

def tiktok(channel):
    own = tk.login(channel)
    if not own: return OFF
    try: return NO if tk.zernio(f"accounts/{own[1]}/health", own[0]).get("needsReconnect") else OK
    except tk.ZernioError as x: return NO if x.status in (401, 403) else UNSURE

def look():
    out = {"the video vault (Cloudflare R2)": vault(), "OpenAI": ai("https://api.openai.com/v1/models", lambda k: {"Authorization": f"Bearer {k}"}, notify.setting("OPENAI_API_KEY")),
           "Gemini": ai("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", lambda k: {"x-goog-api-key": k}, notify.setting("GEMINI_API_KEY"))}
    for c, name in SHORT.items(): out |= {f"Instagram of {name}": instagram(c), f"YouTube of {name}": youtube(c), f"TikTok of {name} (Zernio)": tiktok(c)}
    return out

def main(quiet=False):
    found = look(); [print(f"{n}: {s}", flush=True) for n, s in found.items()]; dead = [n for n, s in found.items() if s == NO]
    if dead and not quiet: notify.alert("keys:" + ",".join(dead), "🔑 A login has stopped working and must be renewed:\n" + "\n".join(f"• {n}" for n in dead))
    return 0

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(main("--quiet" in sys.argv))
