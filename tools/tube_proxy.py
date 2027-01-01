"""The way to YouTube from GitHub, whose own machines YouTube refuses. Since 2027-01-01 (user) it costs nothing: FREE_TUNNEL is Cloudflare WARP on the same machine (.github/actions/warp).
The paid home proxies (YT_PROXY_POOL, one address a line, else YT_PROXY_URL) have a limit of 0 MB: nothing touches them until the user sets the repository variable PAID_PROXY_MB to a number of megabytes a day.
   python tools/tube_proxy.py --test      one short 720p part of a listed stream through the proxy, then it is deleted; prints numbers only
One address stays with one video, because YouTube ties a download link to the address that asked for it; after a refusal another one is taken.
The address, its name and its password are never printed and never stand in a command line (`hush`, `options`).
The traffic is paid by the gigabyte: all jobs of a day together stop at DAY (an account book in the vault), one job at YT_PROXY_MB. Without the vault nothing goes through.
Reddit: only its lists (a few hundred kilobytes). Its videos, Telegram, Mega and Google Drive never use the proxy."""
import atexit, os, random, re, shlex, string, sys, threading, time, urllib.parse, urllib.request, uuid
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; NAMES = ("YT_PROXY_POOL", "YT_PROXY_URL", "RESIDENTIAL_PROXY_URL")
TURN = re.compile(r"(?i)([_-](?:session|sessid|sid)-)([a-z0-9]+)"); LIFE = re.compile(r"(?i)[_-](?:ttl|lifetime|sesstime)-(\d+)")
LOCK = threading.Lock(); NOW = {}                                         # key (a video) -> (address, since when)

def whole(v):
    """One address in the form http://name:password@host:port, or None."""
    v = v.strip().strip("\"'"); v = v if re.match(r"(?i)(?:https?|socks5h?)://", v) else "http://" + v
    return v if re.fullmatch(r"(?i)(?:https?|socks5h?)://(?:[^\s@/]+@)?[\w.-]+:\d{2,5}/?", v) else None
def free():
    """The free tunnel of this machine, or None."""
    v = os.environ.get("FREE_TUNNEL", "").strip(); return v if re.fullmatch(r"http://127\.0\.0\.1:\d{2,5}", v) else None
def paid():
    """MB a day that the user allows for the paid proxies: 0 unless PAID_PROXY_MB says otherwise, and never more than DAY."""
    try: return min(float(DAY), max(0.0, float(os.environ.get("PAID_PROXY_MB") or 0)))
    except ValueError: return 0.0
def pool():
    if free(): return [free()]
    if not paid() > 0: return []
    for n in NAMES:
        got = [u for u in map(whole, re.split(r"[\s,]+", os.environ.get(n, "").strip())) if u] if os.environ.get(n, "").strip() else []
        if got: return list(dict.fromkeys(got))
    return []
def on(): return bool(os.environ.get("GITHUB_ACTIONS") and pool())          # never on the user's PC

def another():
    """A random address; where the provider counts sessions ("session-..."), a new session, which is another home."""
    def new(m): return m[1] + "".join(random.choice(string.digits if c.isdigit() and m[2].isdigit() else string.ascii_lowercase + string.digits) for c in m[2])
    return TURN.sub(new, random.choice(pool()))
def life(url): m = LIFE.search(url); return int(m[1]) * 60 if m else 600
def pick(key, renew=False):
    """The address of this video. It changes after a refusal (`renew`) and before the provider takes it away."""
    with LOCK:
        u, since = NOW.get(key, (None, 0))
        if not u or renew: u, since = another(), time.time(); NOW[key] = (u, since)
        return u
def old(key):
    """Is the address of this video about to change? Then its links are worth nothing any more and are asked for again."""
    u, since = NOW.get(key, (None, 0)); return bool(u) and not free() and time.time() - since > max(60, life(u) - 150)
def key_of(args):
    """What a yt-dlp call is about: the id of a YouTube video, "search" for a list or a search, "reddit" (one address for the whole job, because a login may go with it; not its video server v.redd.it, which answers GitHub too), None for every other site."""
    if any(re.match(r"https?://(?:(?:[\w-]+\.)*reddit\.com|(?:www\.)?redd\.it)(?:[/:?]|$)", str(a)) for a in args): return "reddit"
    for a in map(str, args):
        m = re.search(r"(?:youtube\.com/(?:watch\?v=|live/|shorts/|embed/)|youtu\.be/)([\w-]{11})", a)
        if m: return m[1]
    return "search" if any(re.search(r"youtube\.com/|^ytsearch", str(a)) for a in args) else None
def options(url, folder):
    """The option for yt-dlp, in a small file: what stands in a command line can be read by every program of the machine."""
    f = Path(folder) / "proxy.conf"; f.write_text(f"--proxy {shlex.quote(url)}\n", encoding="utf-8"); f.chmod(0o600); return ["--config-locations", str(f)]
def handlers(key): u = pick(key); return [urllib.request.ProxyHandler({"http": u, "https": u})]
def opener(key):
    """Opens web addresses of one video through its proxy; without a proxy the ordinary way. "open": an open server (open_video), always directly."""
    if key == "open": import open_video; return open_video.open_
    if not on(): return urllib.request.urlopen
    return urllib.request.build_opener(*handlers(key)).open

def secrets():
    """Everything in the addresses that nobody may read."""
    out = set()
    for n in NAMES:
        for part in re.split(r"[\s,]+", os.environ.get(n, "")):
            u = whole(part) if part else None
            if not u: continue
            q = urllib.parse.urlsplit(u); word = q.password or ""; out |= {part, u, q.netloc, q.netloc.rpartition("@")[0], q.username, word, TURN.split(word)[0], re.split(r"_(?=[a-z]+-)", word)[0], q.hostname}
    return sorted({x for x in out if x and len(x) >= 4}, key=len, reverse=True)
def hush(text):
    """A message without the address, the name or the password of any proxy, whatever session number it has now."""
    if not text: return text
    S = secrets()
    if not S: return text
    text = re.sub(r"(?i)\b(?:https?|socks5h?)://[^\s@/'\"]+@[\w.-]+(?::\d+)?", "***", text)
    for x in S: text = text.replace(x, "***")
    return text

def received():
    """Bytes this machine has received from outside so far."""
    try: L = Path("/proc/net/dev").read_text().splitlines()[2:]
    except OSError: return 0
    return sum(int(l.split(":")[1].split()[0]) for l in L if not re.match(r"\s*(?:lo|docker|veth|br-)", l))

# The account book. Every job writes what it used into a file of its own in the vault (state/proxy/<day>/), so that jobs that run at the same time never lose each other's numbers,
# and a job that is stopped has written down all but its last few megabytes.
DAY, EDGE, EXTRA = 250, 8e6, 1.08                                          # MB a day for all jobs together (user, 2027-01-01: 3 GB have to last 10 to 14 days); what is kept back for pieces already on their way; what the provider counts on top (requests, handshakes)
COUNT = threading.Lock(); MINE = uuid.uuid4().hex[:8]; BOOK = {"used": 0.0, "written": 0.0, "others": None}
def today(): return time.strftime("%Y-%m-%d", time.gmtime())
def page(): return f"state/proxy/{today()}/{os.environ.get('GITHUB_RUN_ID', 'x')}_{MINE}.json"
def read(prefix=""):
    """MB in the book: of today, without this job. None when the vault does not answer: then nothing goes through the proxy."""
    import r2
    if not r2.ready(): return None
    try: return sum(float((r2.get_json(k) or {}).get("mb") or 0) for k, _, _ in r2.listing(prefix or f"state/proxy/{today()}/") if MINE not in k)
    except (r2.R2Error, OSError, ValueError): return None
def write():
    """Notes what this job has used so far, and looks what the others have used."""
    if free() or not on() or BOOK["used"] <= BOOK["written"]: return
    import r2
    try: r2.put_json(page(), {"mb": round(BOOK["used"] / 1e6, 1)}); BOOK["written"] = BOOK["used"]
    except (r2.R2Error, OSError, ValueError): pass
    BOOK["others"] = read()
def count(n):
    """n bytes came through the proxy."""
    if not on() or n <= 0: return
    with COUNT:
        BOOK["used"] += n * EXTRA
        if BOOK["used"] - BOOK["written"] >= 8e6: write()
atexit.register(write)
def spent(): return BOOK["used"]
FREE_MB = 1500                                                             # what one job may fetch through the free tunnel: it costs nothing, but it is somebody else's line
def limit():
    if free(): return FREE_MB * 1e6
    try: return min(paid(), max(1, float(os.environ.get("YT_PROXY_MB") or DAY))) * 1e6
    except ValueError: return paid() * 1e6
def left():
    """Bytes that may still come today."""
    if free(): return max(0, limit() - BOOK["used"])
    if BOOK["others"] is None: BOOK["others"] = read()
    return 0 if BOOK["others"] is None else max(0, min(paid() * 1e6 - BOOK["others"] * 1e6 - EDGE, limit()) - BOOK["used"])
def full(share=1.0, need=0): return on() and (spent() >= limit() * share or left() <= need)
def report():
    """For the public log: numbers only."""
    if free() or not on(): return f"0 MB paid, {spent() / 1e6:.0f} MB through the free tunnel"
    write(); every = read("state/proxy/"); return f"{spent() / 1e6:.0f} MB now, {(BOOK['others'] or 0) + spent() / 1e6:.0f} of {paid():.0f} today" + (f", {(every + spent() / 1e6) / 1000:.2f} GB in all" if every is not None else "")
ENOUGH = "the data limit for the proxy is reached"

def test():
    """Does YouTube answer through the proxy? Numbers only: this log is public."""
    sys.path.insert(0, str(ROOT / "tools")); sys.path.insert(0, str(ROOT)); import json, common, quality_gate, slices, vod_miner
    print(f"addresses: {len(pool())}; on: {on()}")
    if not on(): print("::error::the free tunnel does not stand"); return 1
    try: spent(); print("country: " + (re.search(r"loc=(\w+)", opener("test")("https://www.cloudflare.com/cdn-cgi/trace", timeout=25).read().decode()) or [0, "?"])[1])
    except OSError as x: print("::error::the proxy does not answer: " + hush(str(x))[:200]); return 1
    U = [u for g in json.loads((ROOT / "config/vault_sources.json").read_text(encoding="utf-8"))["youtube_cloud"]["streams"] for u in g["urls"]]; url = U[0]; vid = key_of([url])
    def ask(name, login, clients):
        t = time.time(); a = spent(); c, o, e = common._ask("-v", "--no-playlist", "--socket-timeout", "20", *(["--extractor-args", f"youtube:player_client={clients}"] if clients else []), "-J", url, timeout=70, cookies=login)
        try: F = [f for f in json.loads(o)["formats"] if f.get("vcodec") not in (None, "none")]
        except (ValueError, KeyError, TypeError): F = []
        D = [f.get("height") or 0 for f in F if f.get("protocol") == "https" and f.get("url") and f.get("acodec") == "none"]; why = "" if F else " - " + (re.findall(r"ERROR:(?: \[youtube\] [\w-]{11}:)? (.{0,60})", hush(e)) or ["no answer"])[0]
        print(f"{name}{' (login)' if login else ''}: {len(F)} pictures, largest {max([f.get('height') or 0 for f in F], default=0)}, direct {max(D, default=0)}, PO tokens {len(re.findall(r'(?i)generating a .{0,30}PO token', e))}, {time.time() - t:.0f} s, {(spent() - a) / 1e6:.1f} MB{why}", flush=True); return bool(F)
    for i in range(4):
        pick(vid, renew=True)
        if ask(f"address {i + 1}", True, common.WEB): break
    for login, clients in ((True, "tv"), (False, common.WEB)): ask(clients, login, clients)      # the same address
    c, o, e = common.ytdlp("--flat-playlist", "--dump-json", "--no-warnings", "ytsearch6:scene pack 1080p", timeout=60); print(f"search: {len(o.splitlines())} of 6 found")
    t = time.time(); a = spent()
    try:
        f, _ = slices.fetch(url, 3600, 3616, vod_miner.yt, easy=True); s = quality_gate.source_of(f) or {}; own = quality_gate.stream(f)
        print(f"PART: {s.get('width')}x{s.get('height')} at {s.get('kbps')} kbit/s, {f.stat().st_size / 1e6:.1f} MB kept for a moment, {time.time() - t:.0f} s, {(spent() - a) / 1e6:.1f} MB through the proxy"); return 0 if own.get("height", 0) >= 720 else 1
    except (RuntimeError, OSError, ValueError, SystemExit) as x: print("::error::no part came: " + re.sub(r"https?://\S+", "***", hush(str(x)))[-260:].replace("\n", " ")); return 1
    finally:
        __import__("shutil").rmtree(ROOT / "temp/slices", ignore_errors=True); print(f"all together {spent() / 1e6:.0f} MB")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True); sys.exit(test() if "--test" in sys.argv else print(__doc__))
