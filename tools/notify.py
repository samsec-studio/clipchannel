"""Sends to your own Telegram chat when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set (.env here, or GitHub secrets). Neither is ever printed."""
import json, os, subprocess, tempfile, urllib.request, uuid
from pathlib import Path

def setting(name):
    """The environment first (GitHub secrets), else the line NAME=value in .env."""
    v = os.environ.get(name, "").strip(); f = Path(__file__).resolve().parents[1] / ".env"
    if v or not f.exists(): return v
    return next((l.split("=", 1)[1].strip().strip("\"'") for l in f.read_text(encoding="utf-8").splitlines() if l.startswith(name + "=")), "")

def ready(): return bool(setting("TELEGRAM_BOT_TOKEN") and setting("TELEGRAM_CHAT_ID"))

def _post(method, data, kind):
    url = f"https://api.telegram.org/bot{setting("TELEGRAM_BOT_TOKEN")}/{method}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, {"Content-Type": kind}), timeout=300) as r: return bool(json.loads(r.read()).get("ok"))
    except Exception as x: print(f"Telegram: could not send ({type(x).__name__})"); return False      # the address holds the token, so the error text is not shown

def message(text):
    return ready() and _post("sendMessage", json.dumps({"chat_id": setting("TELEGRAM_CHAT_ID"), "text": text[:4000], "disable_web_page_preview": True}).encode(), "application/json")

def fit(f, limit=47_000_000):
    """A copy under the bot limit that keeps the full 1080x1920 picture: only the bit rate comes down."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout)
    rate = int(limit * 8 / dur - 200_000); out = Path(tempfile.gettempdir()) / f"tg_{f.stem}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-c:v", "libx264", "-preset", "medium", "-b:v", str(rate), "-maxrate", str(int(rate * 1.15)), "-bufsize", str(rate * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)], check=True)
    return out

def video(path, caption=""):
    if not ready(): return False
    f = Path(path)
    if f.stat().st_size > 49_000_000: f = fit(f)
    if f.stat().st_size > 49_000_000: return message(f"{caption}\n(the video is over Telegram's 50 MB limit for bots)")
    b = uuid.uuid4().hex; body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (("chat_id", setting("TELEGRAM_CHAT_ID")), ("caption", caption[:1000]), ("supports_streaming", "true"), ("width", "1080"), ("height", "1920")))
    body += f'--{b}\r\nContent-Disposition: form-data; name="video"; filename="clip.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode() + f.read_bytes() + f"\r\n--{b}--\r\n".encode()
    return _post("sendVideo", body, f"multipart/form-data; boundary={b}")
