"""Shared by every script, so the same code runs on this Windows laptop and on Linux (GitHub Actions)."""
import ctypes, os, re, shutil, signal, subprocess, sys, tempfile, time, urllib.parse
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
CAS = "cas=0.80"                                       # contrast adaptive sharpening of a finished video
def rate(native):
    """Frames a second of a finished video: 60, or 59.94 when the footage itself runs on that clock."""
    return 60 * 1000 / 1001 if any(abs(native - q * 1000 / 1001) < .004 for q in (24, 30, 60)) else 60.0

def run_tree(cmd, timeout):
    """Run a program; if it hangs, stop it and everything it started. Returns (code, output, errors); code None = timed out."""
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **({} if WINDOWS else {"start_new_session": True})); code = 0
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

def ytdlp(*args, timeout=900, cookies=True):
    """yt-dlp, asked again with other YouTube clients when YouTube refuses. All tries share the time limit. The first answer's error is the one returned."""
    t = time.time(); first = r = _ytdlp(*args, timeout=timeout, cookies=cookies)
    if not any(re.search(r"youtube\.com/|youtu\.be/", str(a)) for a in args) or any(str(a).startswith("youtube:") for a in args): return r
    for login, clients in CLIENTS:
        left = timeout - (time.time() - t)
        if r[0] in (0, None) or left < 15 or not REFUSED.search(r[2]): break
        if login and not (cookies and saved(COOKIES)): continue
        r = _ytdlp("--extractor-args", f"youtube:player_client={clients}", *args, timeout=left, cookies=login)
    return r if r[0] == 0 else first

def _ytdlp(*args, timeout=900, cookies=True):
    """yt-dlp with the right login. Instagram and Reddit addresses: their file in credentials/, or else (on this PC) the Chrome login. Other addresses: credentials/cookies.txt when cookies=True.
    Each run gets its own copy of a file, because yt-dlp rewrites it and several can run at once."""
    s = next(filter(None, map(site, args)), None); own = LOGINS.get(s); f = own or (COOKIES if cookies else None); d = None; ck = []; chrome = False
    cmd = [sys.executable, "-m", "yt_dlp", "--js-runtimes", "node"]
    if f and saved(f): d = Path(tempfile.mkdtemp()); shutil.copyfile(f, d / "c.txt"); ck = ["--cookies", str(d / "c.txt")]
    elif own and not os.environ.get("GITHUB_ACTIONS"): chrome = True; ck = ["--cookies-from-browser", "chrome"]
    elif s == "instagram.com": why = f"Instagram skipped: no login. Add credentials/{own.name}."; warn(why); return 1, "", why
    try:
        code, out, err = run_tree([*cmd, *ck, *map(str, args)], timeout)
        if chrome and code != 0 and NO_CHROME.search(err):
            warn(f"the Chrome login could not be read for {s} (close Chrome, or add credentials/{own.name})" + (": skipped" if s == "instagram.com" else ": asking without a login"))
            if s != "instagram.com": return run_tree([*cmd, *map(str, args)], timeout)
        return code, out, err
    finally:
        if d: shutil.rmtree(d, ignore_errors=True)
