"""Downloads only the bytes of a YouTube video that cover a few seconds, at full speed.
yt-dlp gives the direct links; the small index at the start of the file says which bytes hold which seconds. Much faster than letting FFmpeg stream it."""
import gzip, http.client, json, re, shutil, time, struct, subprocess, tempfile, threading, urllib.request
import concurrent.futures as cf, urllib.parse
from pathlib import Path
from common import ytdlp
import tube_proxy

class Refused(RuntimeError): pass                      # the link is no longer accepted: ask for a new one
INFO = {}; LOCK = threading.Lock()
def info(url):
    with LOCK: return _info(url)
def _info(url):
    k = tube_proxy.key_of([url])
    if url in INFO and tube_proxy.old(k): INFO.pop(url); tube_proxy.pick(k, renew=True)      # the links belong to an address that is about to go
    if url not in INFO and tube_proxy.free():                              # first the open servers, which need nothing from YouTube (user, 2027-01-01)
        import open_video
        if d := open_video.info(k): INFO[url] = d
    if url not in INFO:
        for i in range(3):                                                 # YouTube sometimes answers with nothing
            c, o, e = ytdlp("--no-playlist", "--no-warnings", "--socket-timeout", "20", "-J", url, timeout=75)
            if o.strip().startswith("{"): break
        else: raise RuntimeError((e.strip() or "no details")[-400:])
        INFO[url] = json.loads(o)
        for f in INFO[url].get("formats") or []: f["of"] = k                # its links open only from the address that asked
    return INFO[url]

def seed(url, d):
    """The details yt-dlp gave a moment ago together with the captions: asking again would cost another 4 to 5 MB."""
    k = tube_proxy.key_of([url])
    if not d.get("formats") or tube_proxy.old(k) or tube_proxy.free(): return      # in the free mode the open servers are asked first
    for f in d["formats"]: f["of"] = k
    INFO[url] = d

def get(f, a, b, tries=4):
    if tube_proxy.full(): raise RuntimeError(tube_proxy.ENOUGH)
    for i in range(tries):
        try:
            with tube_proxy.opener(f.get("of"))(urllib.request.Request(f["url"], headers={**f.get("http_headers", {}), "Range": f"bytes={a}-{b}", "Accept-Encoding": "identity"}), timeout=15) as r: d = r.read(); tube_proxy.count(len(d))
            if len(d) == b - a + 1 or a == 0: return d
        except (OSError, http.client.HTTPException) as x: err = x; tube_proxy.count(len(getattr(x, "partial", b"")))      # HTTPException: the line was cut in the middle of an answer
        else: err = "short answer"
        if getattr(err, "code", 0) == 403: raise Refused(f"bytes {a}-{b}: {err}")
        time.sleep(1 + i * 2)
    raise RuntimeError(tube_proxy.hush(f"bytes {a}-{b}: {err}"))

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

def cues(f):
    """The same for a webm file (4K is often only there as webm): the start and first byte of every cluster are listed in its Cues."""
    head = get(f, 0, 199_999); size = int(f.get("filesize") or 0)
    if not size: raise RuntimeError("no file size")
    def element(p, whole=False):                                           # (id, first byte of the content, its length)
        n = 9 - head[p].bit_length(); i = head[p:p + n]; p += n; m = 9 - head[p].bit_length(); return i, p + m, int.from_bytes(head[p:p + m], "big") & (1 << 7 * m) - 1
    _, p, n = element(0); p += n; _, base, _ = element(p); p = base; out = []      # the EBML header, then inside the Segment
    while p < len(head) - 12:
        i, q, n = element(p)
        if i == b"\x1f\x43\xb6\x75": break                                  # the first cluster
        if i == b"\x1c\x53\xbb\x6b":
            if q + n > len(head): head += get(f, len(head), q + n + 15)
            c = q
            while c < q + n:
                _, d, m = element(c); c = d + m; t = at = None
                while d < c:
                    k, v, l = element(d); d = v + l
                    if k == b"\xb3": t = int.from_bytes(head[v:v + l], "big") / 1000
                    if k == b"\xb7":
                        while v < d:
                            k2, v2, l2 = element(v); v = v2 + l2
                            if k2 == b"\xf1": at = base + int.from_bytes(head[v2:v2 + l2], "big")
                if t is not None and at: out.append((t, at))
        p = q + n
    if not out: raise RuntimeError("no index in this file")
    return [(t, at, (out[i + 1][1] if i + 1 < len(out) else size) - 1) for i, (t, at) in enumerate(out)], head[:out[0][1]]

PLAYLISTS = {}
def piece(f, url, tries=4):
    """One whole small file of a stream, from the address its links belong to."""
    for i in range(tries):
        if tube_proxy.full(): raise RuntimeError(tube_proxy.ENOUGH)
        try:
            with tube_proxy.opener(f.get("of"))(urllib.request.Request(url, headers={**f.get("http_headers", {}), "Accept-Encoding": "gzip"}), timeout=25) as r: d = r.read(); tube_proxy.count(len(d)); return gzip.decompress(d) if d[:2] == b"\x1f\x8b" else d
        except (OSError, EOFError, http.client.HTTPException) as x: err = x
        if getattr(err, "code", 0) in (403, 410): raise Refused(f"a part of the stream: HTTP {err.code}")
        time.sleep(1 + i * 2)
    raise RuntimeError("a part of the stream did not come: " + tube_proxy.hush(str(err))[:120])

def listed(text, base):
    """(the address of the header or None, [(start, seconds, address)]) of a stream's playlist."""
    at = 0.0; n = 0.0; out = []; head = None
    for l in map(str.strip, text.splitlines()):
        if l.startswith("#EXTINF:"): n = float(l[8:].split(",")[0])
        elif l.startswith("#EXT-X-MAP:") and (m := re.search(r'URI="([^"]+)"', l)): head = urllib.parse.urljoin(base, m[1])
        elif l and l[0] != "#": out.append((at, n, urllib.parse.urljoin(base, l))); at += n
    return head, out

def stream_part(f, a, b, to):
    """The same as part() for a stream (HLS): only its small files that cover the seconds. FFmpeg cannot log in to the proxy, so they are fetched here."""
    if f["url"] not in PLAYLISTS: PLAYLISTS[f["url"]] = listed(piece(f, f["url"]).decode("utf-8", "replace"), f["url"])
    head, L = PLAYLISTS[f["url"]]; want = [s for s in L if s[0] < b and s[0] + s[1] > a]
    if not want: raise RuntimeError("no index in this file")
    with cf.ThreadPoolExecutor(4) as ex: data = b"".join(ex.map(lambda u: piece(f, u), ([head] if head else []) + [s[2] for s in want]))
    to.write_bytes(data); return want[0][0], len(data)

def part(f, a, b, to):
    if str(f.get("protocol")).startswith("m3u8"): return stream_part(f, a, b, to)
    ix, head = (cues if f.get("ext") == "webm" else index)(f); want = [s for i, s in enumerate(ix) if s[0] < b and (i + 1 == len(ix) or ix[i + 1][0] > a)]; lo, hi = want[0][1], want[-1][2]; step = 400_000                 # small requests: YouTube slows down big ones
    with cf.ThreadPoolExecutor(3 if f.get("of") == "open" else 5) as ex: data = b"".join(ex.map(lambda x: get(f, x, min(hi, x + step - 1)), range(lo, hi + 1, step)))
    to.write_bytes(head + data); return want[0][0], len(head) + len(data)

def fetch(url, a, b, out, height=1440, least=1080):
    """Exact [a, b] seconds of the video -> out (mp4). Raises RuntimeError when the video cannot be read this way."""
    import quality_gate; height = quality_gate.cap(height)                 # never more than 1080 lines (user, 2026-12-31), through the paid proxy 720 (user, 2027-01-01)
    for i in range(4):
        try: return _fetch(url, a, b, out, height if i < 2 else min(height, 1080), least)
        except RuntimeError as x:
            F = (INFO.get(url) or {}).get("formats") or [{}]
            if F[0].get("of") != "open" and not isinstance(x, Refused) or i == 3: raise
            if F[0].get("of") == "open":                                   # that server does not manage it: the next one, then the tunnel
                import open_video; open_video.failed(F[0]["server"]); INFO.pop(url, None); last = x; continue
            print(f"  YouTube refused a link, asking for a new one ({i + 1})", flush=True); INFO.pop(url, None); tube_proxy.on() and tube_proxy.pick(tube_proxy.key_of([url]), renew=True); time.sleep(4 * (i + 1)); last = x
    raise last

def _fetch(url, a, b, out, height, least=1080):
    every = [f for f in info(url)["formats"] if (f.get("dynamic_range") or "SDR") == "SDR"]      # an HDR copy looks grey and washed out in a normal video
    F = [f for f in every if f.get("protocol") == "https" and f.get("url") and f.get("ext") in ("mp4", "m4a")]
    V = [f for f in F if f.get("acodec") == "none" and (f.get("vcodec") or "").startswith(("avc1", "av01")) and (f.get("height") or 0) <= height and ((f.get("height") or 0) >= least or (f.get("width") or 0) >= 1900)]; A = [f for f in F if f.get("vcodec") == "none" and "drc" not in f["format_id"]]
    if not V or not A:                                                     # through the proxy YouTube gives the large pictures only as a stream
        S = [f for f in every if str(f.get("protocol")).startswith("m3u8") and f.get("url")]; V = [f for f in S if (f.get("vcodec") or "none").startswith(("avc1", "av01", "vp09", "vp9")) and (f.get("height") or 0) <= height and ((f.get("height") or 0) >= least or (f.get("width") or 0) >= 1900)]
        A = [f for f in S if f.get("vcodec") == "none" and "drc" not in f["format_id"]]
        V = [f for f in V if A or f.get("acodec") not in (None, "none")]
    if not V: raise RuntimeError(f"no direct {least}p mp4")
    best = lambda f: (f["height"], (f.get("fps") or 0) > 50, f.get("tbr") or 0); v = max(V, key=best)      # the largest, then 60 pictures a second, then the richest stream (user, 2026-12-31)
    W = [f for f in every if f.get("protocol") == "https" and f.get("url") and f.get("ext") == "webm" and f.get("acodec") == "none" and v["height"] < (f.get("height") or 0) <= height]; v = max(W, key=best) if W else v      # a webm only when it is larger than every mp4
    au = v if not A else max(A, key=lambda f: (f.get("language_preference") or 0, f.get("abr") or f.get("tbr") or 0)); d = Path(tempfile.mkdtemp())      # the original language first
    try:
        if au is v: (tv, n1), n2 = part(v, a, b, d / ("v." + v["ext"])), 0; ta = tv; shutil.copyfile(d / ("v." + v["ext"]), d / "a.m4a")      # picture and sound in one file
        else:
            with cf.ThreadPoolExecutor(2) as ex: (tv, n1), (ta, n2) = ex.map(lambda q: part(q[0], a, b, d / q[1]), [(v, "v." + v["ext"]), (au, "a.m4a")])
        import quality_gate; quality_gate.note_source(out, {**quality_gate.stream(d / ("v." + v["ext"])), "codec": v.get("vcodec", "")[:4], "listed_kbps": round(float(v.get("tbr") or 0))})      # YouTube's own picture, before we encode it again (user, 2026-12-31)
        film = d / ("v." + v["ext"]); cut = lambda x, at: f"{x}setpts=PTS-STARTPTS,{x}trim=start={max(0, a - at):.3f}:duration={b - a:.3f},{x}setpts=PTS-STARTPTS"      # counted from the first picture that came, never by the clock of the file: a long stream says 0 in its header while its pictures begin at 630 s, and the part was empty (2027-01-01)
        from common import encoder
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(film), "-i", str(d / "a.m4a"), "-map", "0:v", "-map", "1:a", "-vf", cut("", tv), "-af", cut("a", ta), *encoder(1920, 1080, 16 if v["height"] <= 1440 else 19), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], check=True, capture_output=True)
        return n1 + n2
    finally: shutil.rmtree(d, ignore_errors=True)
