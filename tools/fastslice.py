"""Downloads only the bytes of a YouTube video that cover a few seconds, at full speed.
yt-dlp gives the direct links; the small index at the start of the file says which bytes hold which seconds. Much faster than letting FFmpeg stream it."""
import json, shutil, time, struct, subprocess, tempfile, threading, urllib.request
import concurrent.futures as cf
from pathlib import Path
from common import ytdlp

class Refused(RuntimeError): pass                      # the link is no longer accepted: ask for a new one
INFO = {}; LOCK = threading.Lock()
def info(url):
    with LOCK: return _info(url)
def _info(url):
    if url not in INFO:
        for i in range(3):                                                 # YouTube sometimes answers with nothing
            c, o, e = ytdlp("--no-playlist", "--no-warnings", "--socket-timeout", "20", "-J", url, timeout=75)
            if o.strip().startswith("{"): break
        else: raise RuntimeError((e.strip() or "no details")[-400:])
        INFO[url] = json.loads(o)
    return INFO[url]

def get(f, a, b, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(f["url"], headers={**f.get("http_headers", {}), "Range": f"bytes={a}-{b}", "Accept-Encoding": "identity"}), timeout=15) as r: d = r.read()
            if len(d) == b - a + 1 or a == 0: return d
        except OSError as x: err = x
        else: err = "short answer"
        if getattr(err, "code", 0) == 403: raise Refused(f"bytes {a}-{b}: {err}")
        time.sleep(1 + i * 2)
    raise RuntimeError(f"bytes {a}-{b}: {err}")

def index(f):
    """[(start time, first byte, last byte)] and the header bytes."""
    head = get(f, 0, 199_999); p = 0
    while p + 8 <= len(head):
        n, k = struct.unpack(">I4s", head[p:p + 8])
        if k == b"sidx":
            v = head[p + 8]; scale = struct.unpack(">I", head[p + 16:p + 20])[0]; q = p + 20; t, first = struct.unpack(">II" if v == 0 else ">QQ", head[q:q + (8 if v == 0 else 16)]); q += 8 if v == 0 else 16; m = struct.unpack(">H", head[q + 2:q + 4])[0]; q += 4; at = p + n + first; out = []
            if q + 12 * m > len(head): head += get(f, len(head), q + 12 * m)
            for _ in range(m): size, dur, _x = struct.unpack(">III", head[q:q + 12]); size &= 0x7FFFFFFF; out.append((t / scale, at, at + size - 1)); t += dur; at += size; q += 12
            return out, head[:p + n]
        if n < 8: break
        p += n
    raise RuntimeError("no index in this file")

def part(f, a, b, to):
    ix, head = index(f); want = [s for i, s in enumerate(ix) if s[0] < b and (i + 1 == len(ix) or ix[i + 1][0] > a)]; lo, hi = want[0][1], want[-1][2]; step = 400_000                 # small requests: YouTube slows down big ones
    with cf.ThreadPoolExecutor(5) as ex: data = b"".join(ex.map(lambda x: get(f, x, min(hi, x + step - 1)), range(lo, hi + 1, step)))
    to.write_bytes(head + data); return want[0][0], len(head) + len(data)

def fetch(url, a, b, out, height=1440):
    """Exact [a, b] seconds of the video -> out (mp4). Raises RuntimeError when the video cannot be read this way."""
    for i in range(4):
        try: return _fetch(url, a, b, out, height if i < 2 else min(height, 1080))
        except Refused as x: print(f"  YouTube refused a link, asking for a new one ({i + 1})", flush=True); INFO.pop(url, None); time.sleep(4 * (i + 1)); last = x
    raise last

def _fetch(url, a, b, out, height):
    F = [f for f in info(url)["formats"] if f.get("protocol") == "https" and f.get("url") and f.get("ext") in ("mp4", "m4a")]
    V = [f for f in F if f.get("acodec") == "none" and (f.get("vcodec") or "").startswith(("avc1", "av01")) and 1080 <= (f.get("height") or 0) <= height]; A = [f for f in F if f.get("vcodec") == "none" and "drc" not in f["format_id"]]
    if not V or not A: raise RuntimeError("no direct 1080p mp4")
    v = max(V, key=lambda f: (f["height"], -(f.get("tbr") or 9e9))); au = max(A, key=lambda f: (f.get("language_preference") or 0, f.get("abr") or f.get("tbr") or 0)); d = Path(tempfile.mkdtemp())      # the original language first
    try:
        with cf.ThreadPoolExecutor(2) as ex: (tv, n1), (ta, n2) = ex.map(lambda q: part(q[0], a, b, d / q[1]), [(v, "v.mp4"), (au, "a.m4a")])
        pr = lambda p: float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "json", str(p)], capture_output=True, check=True).stdout)["format"]["start_time"])
        sv, sa = pr(d / "v.mp4"), pr(d / "a.m4a"); tv = 0 if sv > tv - 15 and sv > 30 else tv; ta = 0 if sa > ta - 15 and sa > 30 else ta     # some files keep the original clock
        from common import encoder
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, a - tv - (sv if tv == 0 else 0)):.3f}", "-i", str(d / "v.mp4"), "-ss", f"{max(0, a - ta - (sa if ta == 0 else 0)):.3f}", "-i", str(d / "a.m4a"), "-map", "0:v", "-map", "1:a", "-t", f"{b - a:.3f}", *encoder(1920, 1080, 16), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True, capture_output=True)
        return n1 + n2
    finally: shutil.rmtree(d, ignore_errors=True)
