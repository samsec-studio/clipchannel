"""Shared by every script, so the same code runs on this Windows laptop and on Linux (GitHub Actions)."""
import ctypes, os, shutil, signal, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; WINDOWS = sys.platform == "win32"; COOKIES = ROOT / "credentials/cookies.txt"
FONTS = ROOT / "assets/fonts"; EMOJI = FONTS / "emoji/NotoColorEmoji.ttf"; FONT, FONT_NAME = FONTS / "Montserrat-Black.ttf", "Montserrat Black"
if WINDOWS and os.environ.get("CLIP_FONTS") == "windows": FONT, FONT_NAME, EMOJI = Path("C:/Windows/Fonts/seguibl.ttf"), "Segoe UI Black", Path("C:/Windows/Fonts/seguiemj.ttf")     # the first look, only on this PC

def cpp_runtime():
    """Windows here has an old C++ runtime (14.36) that crashes the speech and face tools. Load a newer copy first, for this script only."""
    dll = ROOT / "tools/runtime/msvcp140.dll"
    if WINDOWS and dll.exists(): ctypes.WinDLL(str(dll))

def encoder(w=1080, h=1920, quality=20):
    """Intel graphics chip on the laptop (keeps the processor free), libx264 everywhere else. CLIP_ENCODER=x264 forces the second."""
    if WINDOWS and os.environ.get("CLIP_ENCODER") != "x264":
        try: subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=s={w}x{h}:d=0.2", "-c:v", "h264_qsv", "-f", "null", "-"], check=True, capture_output=True); return ["-c:v", "h264_qsv", "-global_quality", str(quality), "-preset", "faster", "-pix_fmt", "nv12"]
        except subprocess.CalledProcessError: pass
    return ["-c:v", "libx264", "-preset", "fast", "-crf", str(quality), "-pix_fmt", "yuv420p"]

def run_tree(cmd, timeout):
    """Run a program; if it hangs, stop it and everything it started. Returns (code, output, errors); code None = timed out."""
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **({} if WINDOWS else {"start_new_session": True})); code = 0
    try: o, e = p.communicate(timeout=timeout); code = p.returncode
    except subprocess.TimeoutExpired:
        if WINDOWS: subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else: os.killpg(p.pid, signal.SIGKILL)
        o, e = p.communicate(); code = None; e += f"\nno answer in {timeout}s".encode()
    return code, o.decode("utf-8", "replace"), e.decode("utf-8", "replace")

def ytdlp(*args, timeout=900, cookies=True):
    """yt-dlp with credentials/cookies.txt when that file exists. Each run gets its own copy, because yt-dlp rewrites the file and several can run at once."""
    d = None; ck = []
    if cookies and COOKIES.exists() and COOKIES.stat().st_size > 50: d = Path(tempfile.mkdtemp()); shutil.copyfile(COOKIES, d / "c.txt"); ck = ["--cookies", str(d / "c.txt")]
    try: return run_tree([sys.executable, "-m", "yt_dlp", "--js-runtimes", "node", *ck, *map(str, args)], timeout)
    finally:
        if d: shutil.rmtree(d, ignore_errors=True)
