"""Shared by every script, so the same code runs on this Windows laptop and on Linux (GitHub Actions)."""
import ctypes, json, os, re, shutil, signal, subprocess, sys, tempfile, time, urllib.parse
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; WINDOWS = sys.platform == "win32"; COOKIES = ROOT / "credentials/cookies.txt"
FONTS = ROOT / "assets/fonts"; EMOJI = FONTS / "emoji/NotoColorEmoji.ttf"; FONT, FONT_NAME = FONTS / "Montserrat-Black.ttf", "Montserrat Black"
if WINDOWS and os.environ.get("CLIP_FONTS") == "windows": FONT, FONT_NAME, EMOJI = Path("C:/Windows/Fonts/seguibl.ttf"), "Segoe UI Black", Path("C:/Windows/Fonts/seguiemj.ttf")     # the first look, only on this PC

def cpp_runtime():
    """Windows here has an old C++ runtime (14.36) that crashes the speech and face tools. Load a newer copy first, for this script only."""
    dll = ROOT / "tools/runtime/msvcp140.dll"
    if WINDOWS and dll.exists(): ctypes.WinDLL(str(dll))

def encoder(w=1080, h=1920, quality=18):
    """Intel graphics chip on the laptop (keeps the processor free), libx264 everywhere else. CLIP_ENCODER=x264 forces the second."""
    if WINDOWS and os.environ.get("CLIP_ENCODER") != "x264":
        try: subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=s={w}x{h}:d=0.2", "-c:v", "h264_qsv", "-f", "null", "-"], check=True, capture_output=True); return ["-c:v", "h264_qsv", "-global_quality", str(quality), "-preset", "faster", "-pix_fmt", "nv12"]
        except subprocess.CalledProcessError: pass
    return ["-c:v", "libx264", "-preset", "fast", "-crf", str(quality), "-pix_fmt", "yuv420p"]

def master():
    """The finished video (user, 2026-12-30): 1440x2560 at 60 fps, H.264 High, CRF 17, at most 18 Mbps. Always libx264: the graphics chip cannot hold a quality and a limit together."""
    return ["-c:v", "libx264", "-preset", "fast", "-profile:v", "high", "-crf", "17", "-maxrate", "18M", "-bufsize", "36M", "-pix_fmt", "yuv420p"]
SWS = "lanczos+accurate_rnd+full_chroma_int"           # every resize and colour conversion of a finished video
STORED = f"scale=-2:'min(1080,ih)':flags={SWS}"       # footage for the vault: 1080 lines at most, one clean Lanczos step from the original (user, 2026-12-31: 1440p and 4K packs from Telegram). Smaller footage is never enlarged
LOOP = .35                                             # seconds cut off the end of a finished video, so that it stops in the middle of a movement and loops (user, 2026-12-31)
CAS = "cas=0.80"                                       # contrast adaptive sharpening of a finished video
# THE look of every preset (user, 2026-12-31, from the football shots of the first weekly edit, 10/10): deep blacks and bright tops, more colour where there was little, local contrast; CAS follows it. One place: never a second grade beside it.
POP = "curves=all='0/0 0.10/0.065 0.28/0.235 0.55/0.575 0.80/0.865 1/1',vibrance=intensity=0.32,eq=saturation=1.06,unsharp=13:13:0.20:5:5:0"
def tags(title="", artist="", credit=""):
    """ffmpeg options: nothing that the source file said about itself, only our own title and account name, and whose footage it is (user, 2026-12-31). This is tidiness, not a way past a duplicate or copyright check: picture and sound are never changed for that."""
    one = lambda s: " ".join(str(s or "").split())[:150]; return ["-map_metadata", "-1", *[x for k, v in (("title", one(title)), ("artist", one(artist)), ("comment", f"Fan-made edit. Footage: {one(credit)}" if one(credit) else "")) if v for x in ("-metadata", f"{k}={v}")]]

FLASH = .75                                            # seconds of the climax shown before everything else (user, 2026-12-31)
def payoff_first(climax, start, total, said=()):
    """Where the flash of the climax begins (the climax itself), or None: the video is not longer than 8 s, it would pass 58 s, the climax comes in the first 3 s anyway, or it is something SAID (a punchline heard first is no punchline).
    climax, start: seconds of the footage; said: [(from, to)] spoken words on the same clock."""
    if climax is None or not 8 < total <= 58 - FLASH or climax - start < 3: return None
    spoken = sum(max(0.0, min(e, climax + FLASH) - max(s, climax)) for s, e in said); return None if spoken > .35 * FLASH else climax

def has_sound(f):
    """Is there a sound track in this file at all?"""
    return bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip())
def pcm(src, out, before=(), af=""):
    """The raw sound of a file. Damaged sound is read once more with everything that cannot be read left out; a video without a sound track gives b"" (user, 2027-01-01: a clip must not stop because of its sound). A file that is missing or no video still raises."""
    cmd = lambda how, more, f: ["ffmpeg", "-v", "error", *how, *before, "-i", str(src), "-vn", *more, *(["-af", f] if f else []), *out, "-f", "f32le", "-"]
    try: return subprocess.run(cmd((), (), af), check=True, capture_output=True).stdout
    except subprocess.CalledProcessError:
        if not has_sound(src):
            if subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=index", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout.strip(): return b""
            raise
        b = subprocess.run(cmd(("-err_detect", "ignore_err", "-fflags", "+genpts+discardcorrupt"), ("-map", "0:a:0"), ",".join(x for x in (af, "aresample=async=1") if x)), capture_output=True).stdout
        if not b: raise
        print("sound: damaged, read once more without the broken parts", flush=True); return b
def hear(f, lang="en"):
    """Writes the words of a file (tools/transcribe.py). When that fails, whatever the reason, the clip goes on as one in which nobody speaks."""
    j = ROOT / f"work/{Path(f).stem}.json"
    if j.exists(): return
    try: bad = subprocess.run([sys.executable, str(ROOT / "tools/transcribe.py"), str(f), *(["--lang", lang] if lang else [])], cwd=ROOT, capture_output=True, timeout=1200).returncode
    except (subprocess.TimeoutExpired, OSError): bad = 1
    if bad: print("speech: could not be read, so the clip goes on without words", flush=True)
    if not j.exists(): j.parent.mkdir(exist_ok=True); j.write_text(json.dumps({"language": None, "duration": 0, "heard": [None, 0.0], "segments": [], "failed": True}), encoding="utf-8")

def speaks(words, total, heard=None):
    """Is this a clip with real English speech in it, not a song or noise? words: [{"s", "e", "p"}]; heard: (language, how sure) from tools/transcribe.py."""
    if len(words) < 6 or total <= 0 or heard and (heard[0] != "en" or heard[1] < .5): return False
    P = [w["p"] for w in words if w.get("p") is not None]; return sum(min(1.2, w["e"] - w["s"]) for w in words) >= .15 * total and (not P or sum(P) / len(P) >= .5)

def rate(native):
    """Frames a second of a finished video: 60, or 59.94 when the footage itself runs on that clock."""
    return 60 * 1000 / 1001 if any(abs(native - q * 1000 / 1001) < .004 for q in (24, 30, 60)) else 60.0

def run_tree(cmd, timeout, env=None):
    """Run a program; if it hangs, stop it and everything it started. Returns (code, output, errors); code None = timed out."""
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env, **({} if WINDOWS else {"start_new_session": True})); code = 0
    try: o, e = p.communicate(timeout=timeout); code = p.returncode
    except subprocess.TimeoutExpired:
        if WINDOWS: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else: os.killpg(p.pid, signal.SIGKILL)
        o, e = p.communicate(); code = None; e += f"\nno answer in {timeout}s".encode()
    return code, o.decode("utf-8", "replace"), e.decode("utf-8", "replace")

# Sites that have their own login file. Their cookies are never mixed with the YouTube ones.
LOGINS = {"instagram.com": ROOT / "credentials/ig_cookies.txt", "reddit.com": ROOT / "credentials/reddit_cookies.txt", "redd.it": ROOT / "credentials/reddit_cookies.txt"}
NO_CHROME = re.compile(r"(?i)cookie database|DPAPI|cookies database|failed to decrypt|extracting cookies")
TOLD = set()

def site(url):
    """Which of those sites a web address belongs to, or None."""
    host = (urllib.parse.urlsplit(str(url)).hostname or "") if str(url).startswith("http") else ""
    return next((s for s in LOGINS if host == s or host.endswith("." + s)), None)
def saved(f): return f.exists() and f.stat().st_size > 50
def warn(text):
    if text not in TOLD: TOLD.add(text); print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "WARNING: ") + text, flush=True)

# YouTube's player clients to ask next when it refuses: (send the login, clients). With a login yt-dlp leaves out visionos, the one that gave 1080p
# without a login on 2026-12-30; ios, android and the web ones gave none that day but YouTube changes often. tv_embedded is gone from yt-dlp.
CLIENTS = ((False, "visionos,android_vr"), (True, "web_safari,mweb,web_embedded"), (False, "ios,android,tv_simply"))
REFUSED = re.compile(r"(?i)not a bot|HTTP Error 403|DRM protected|Requested format is not available")
# Through the proxy (measured 2027-01-01): with a PO token the web clients give 1080p, as a stream (HLS), also without the login; the other clients were all asked "not a bot".
# The login comes only after two refusals: a login that arrives from many homes looks stolen.
WEB = "web_safari,mweb,web_embedded"; PROXY_TRIES = ((False, WEB), (False, WEB), (True, WEB), (True, WEB)); PROXY_LISTS = ((False, ""), (False, ""), (True, ""))
NO_PROXY = re.compile(r"(?i)proxy|tunnel connection|timed out|connection (?:reset|aborted|refused)|remote end closed|HTTP Error (?:407|429|50\d)")

def ytdlp(*args, timeout=900, cookies=True):
    """yt-dlp, asked again with other YouTube clients when YouTube refuses. All tries share the time limit. The first answer's error is the one returned.
    On GitHub every question and download for YouTube, and Reddit's lists, go through the user's proxy (tools/tube_proxy.py), searches without the login, and each new try comes from another address."""
    import tube_proxy
    t = time.time(); key = tube_proxy.key_of(args) if tube_proxy.on() else None; only = any(str(a).startswith("youtube:") for a in args)
    if key:
        first = None
        for login, clients in ((False, ""), (False, "")) if key == "reddit" else PROXY_LISTS if key == "search" else PROXY_TRIES:      # Reddit's own login file is added by _ask
            left = timeout - (time.time() - t)
            if first and left < 15: break
            if login and not (cookies and saved(COOKIES)): continue
            if tube_proxy.full(): return first or (1, "", tube_proxy.ENOUGH)
            if first: tube_proxy.pick(key, renew=True)
            r = _ask(*(["--extractor-args", f"youtube:player_client={clients}"] if clients and not only else []), *args, timeout=left, cookies=login); first = first or r
            if r[0] in (0, None) or not (REFUSED.search(r[2]) or NO_PROXY.search(r[2]) or key == "reddit" and re.search(r"(?i)blocked|HTTP Error 40[13]", r[2])): first = r; break
        return first
    first = r = _ask(*args, timeout=timeout, cookies=cookies)
    if only or not any(re.search(r"youtube\.com/|youtu\.be/", str(a)) for a in args): return r
    for login, clients in CLIENTS:
        left = timeout - (time.time() - t)
        if r[0] in (0, None) or left < 15 or not REFUSED.search(r[2]): break
        if login and not (cookies and saved(COOKIES)): continue
        r = _ask("--extractor-args", f"youtube:player_client={clients}", *args, timeout=left, cookies=login)
    return r if r[0] == 0 else first

def _ask(*args, timeout=900, cookies=True):
    """yt-dlp with the right login. Instagram and Reddit addresses: their file in credentials/, or else (on this PC) the Chrome login. Other addresses: credentials/cookies.txt when cookies=True.
    Each run gets its own copy of a file, because yt-dlp rewrites it and several can run at once."""
    import tube_proxy
    s = next(filter(None, map(site, args)), None); own = LOGINS.get(s); f = own or (COOKIES if cookies else None); d = None; ck = []; chrome = False
    cmd = [sys.executable, "-m", "yt_dlp", "--js-runtimes", "node"]; key = tube_proxy.key_of(args) if tube_proxy.on() else None
    if key: d = Path(tempfile.mkdtemp()); cmd += tube_proxy.options(tube_proxy.pick(key), d)
    if f and saved(f): d = d or Path(tempfile.mkdtemp()); shutil.copyfile(f, d / "c.txt"); ck = ["--cookies", str(d / "c.txt")]
    elif own and not os.environ.get("GITHUB_ACTIONS"): chrome = True; ck = ["--cookies-from-browser", "chrome"]
    elif s == "instagram.com": why = f"Instagram skipped: no login. Add credentials/{own.name}."; warn(why); return 1, "", why
    before = tube_proxy.received() if key else 0
    try:
        code, out, err = run_tree([*cmd, *ck, *map(str, args)], timeout)
        if chrome and code != 0 and NO_CHROME.search(err):
            warn(f"the Chrome login could not be read for {s} (close Chrome, or add credentials/{own.name})" + (": skipped" if s == "instagram.com" else ": asking without a login"))
            if s != "instagram.com": return run_tree([*cmd, *map(str, args)], timeout)
        return code, out, tube_proxy.hush(err)
    finally:
        if key: tube_proxy.count(tube_proxy.received() - before)
        if d: shutil.rmtree(d, ignore_errors=True)
