"""Scene packs that a Telegram post only links to: public single files on Mega and Google Drive (user, 2026-12-31). tools/telethon_harvester.py asks here; there is nothing to start by hand.
Only one video file (.mp4, .mov) of 2.5 GB at most: no folders, no archives, nothing behind a login, a short link or an advert page. Only the id (and Mega's key) is taken out of a post and the address is built anew, so a post can send this
program nowhere else. Size and, on Drive, the name are asked before anything is downloaded. The download is done by megatools and gdown, which GitHub installs; where they are missing, links are left alone. They get none of our keys.
A link is a key to somebody's file: never print one. The vault remembers each link by its fingerprint (state/telegram.json, "links"), so no file is fetched twice."""
import hashlib, importlib.util, json, os, re, shutil, subprocess, sys, types, urllib.error, urllib.parse, urllib.request
MOST, EACH, TRIES, SLOW = 2.5e9, 12, 3, 1500                               # bytes of a file, linked files of a run, attempts for a link that fails for the moment, seconds of one download
AGENT = "clip-engine"
MEGA = re.compile(r"mega(?:\.co)?\.nz/(?:file/([\w-]{8})#([\w-]{43})|#!([\w-]{8})!([\w-]{43}))")
DRIVE = re.compile(r"(?:drive|docs)\.google\.com/(?:file/(?:u/\d+/)?d/|(?:u/\d+/)?(?:open|uc)\?(?:[\w=&%.-]*&)?id=)([\w-]{20,60})|drive\.usercontent\.google\.com/(?:download|uc)\?(?:[\w=&%.-]*&)?id=([\w-]{20,60})")
FOLDER = re.compile(r"mega(?:\.co)?\.nz/(?:folder/|#F!)|drive\.google\.com/(?:drive/(?:u/\d+/)?folders/|folderview)")
URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/\S+", re.I)

class Later(RuntimeError): "It did not work this time (a limit, the network): the link may be tried again another day."

def tools():
    """The services this machine has a program for."""
    return {s for s, there in (("mega", shutil.which("megadl") or shutil.which("megatools")), ("drive", importlib.util.find_spec("gdown"))) if there}

def one(url):
    """(service, id, key) of an address, or None."""
    if q := MEGA.search(url): return "mega", q[1] or q[3], q[2] or q[4]
    if q := DRIVE.search(url): return "drive", q[1] or q[2], ""

def mark(q): return "tl_" + hashlib.sha1(f"{q[0]}:{q[1]}".encode()).hexdigest()[:20]

def find(m):
    """[(link, title)] of a message and whether it only points to folders. Addresses in its text, behind words and under buttons. In a list of several links the title is what stands right before each of them."""
    text = getattr(m, "message", None) or ""; out, taken, last = [], set(), 0
    def put(url, title):
        q = one(url)
        if q and q[1] not in taken: taken.add(q[1]); out.append((q, " ".join(URL.sub(" ", title).split())))
    L = list(URL.finditer(text)); several = len({q[1] for x in L if (q := one(x[0]))}) > 1
    for x in L:
        if one(x[0]): put(x[0], text[last:x.start()] if several and re.search(r"\w", text[last:x.start()]) else text); last = x.end()
    raw = text.encode("utf-16-le"); hidden = [e for e in getattr(m, "entities", None) or [] if getattr(e, "url", None)]
    for e in hidden: put(e.url, (raw[2 * e.offset:2 * (e.offset + e.length)].decode("utf-16-le", "ignore") + " " + text) if len(hidden) > 1 else text)
    rows = getattr(getattr(m, "reply_markup", None), "rows", None) or []; keys = [b for r in rows for b in getattr(r, "buttons", None) or [] if getattr(b, "url", None)]
    for b in keys: put(b.url, f"{getattr(b, 'text', '')} {text}")
    return out, not out and any(FOLDER.search(u) for u in [text, *(e.url for e in hidden), *(b.url for b in keys)])

def ask(url, data=None):
    try: return urllib.request.urlopen(urllib.request.Request(url, data, {"User-Agent": AGENT, **({"Content-Type": "application/json"} if data else {})}), timeout=40)
    except urllib.error.HTTPError as x:
        if x.code in (400, 401, 403, 404, 410): return None
        raise Later("no answer") from None
    except OSError: raise Later("no answer") from None

def look(q):
    """Why this file is not worth its download, or "". Nothing of the file itself is fetched."""
    service, id_, _ = q
    if service == "mega":
        r = ask("https://g.api.mega.co.nz/cs", json.dumps([{"a": "g", "p": id_}]).encode())
        if r is None: raise Later("no answer")
        with r: got = json.loads(r.read(100000) or b"null")
        got = got[0] if isinstance(got, list) and got else got
        if isinstance(got, int):
            if got in (-3, -4, -6, -17, -18): raise Later("busy")                       # try again, too many questions, no transfer left for this address
            return "the linked file is gone"
        name, size = "", got.get("s") if isinstance(got, dict) else None
    else:
        r = ask(f"https://drive.usercontent.google.com/download?id={id_}&export=download&confirm=t")
        if r is None: return "the linked file is gone or private"
        with r: kind, size, said = r.headers.get("Content-Type", ""), r.headers.get("Content-Length"), r.headers.get("Content-Disposition") or ""
        if "text/html" in kind or not said: return "the linked file is private or over Google's limit"
        found = re.search(r"filename\*=UTF-8''([^;]+)", said) or re.search(r'filename="?([^";]+)', said); name = urllib.parse.unquote(found[1]).strip() if found else ""
        if not re.search(r"\.(?:mp4|mov)$", name, re.I): return "the linked file is no single video"
    if not str(size or "").isdigit(): return "the size of the linked file is unknown"
    return "the linked file is over 2.5 GB" if int(size) > MOST else "the linked file is too small" if int(size) < 3e6 else ""

def fetch(q, to):
    """Downloads one looked-at file to `to`. "" when it is there and a video, else why not."""
    service, id_, key = q; env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TEMP", "TMP", "PYTHONUTF8", "LD_LIBRARY_PATH")}      # none of our keys
    if service == "mega": cmd = [*([shutil.which("megadl")] if shutil.which("megadl") else [shutil.which("megatools"), "dl"]), "--no-progress", "--path", str(to), f"https://mega.nz/#!{id_}!{key}"]
    else: cmd = [sys.executable, "-m", "gdown", "--quiet", "--no-cookies", "--user-agent", AGENT, "-O", str(to), f"https://drive.google.com/uc?id={id_}"]
    try: done = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=SLOW, cwd=to.parent).returncode == 0 and to.exists()
    except (subprocess.TimeoutExpired, OSError): done = False
    if not done: to.unlink(missing_ok=True); raise Later("the download stopped")
    with open(to, "rb") as f: head = f.read(12)
    if head[4:8] in (b"ftyp", b"moov", b"wide", b"free", b"mdat", b"skip") and to.stat().st_size <= MOST: return ""
    to.unlink(); return "the linked file is no single video"                # whatever it was called

def about(f):
    """What Telegram would have told about the file (message.file)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", str(f)], capture_output=True, text=True).stdout
    try: d = json.loads(out); s = d["streams"][0]; return types.SimpleNamespace(width=int(s["width"]), height=int(s["height"]), duration=float(d["format"]["duration"]), size=f.stat().st_size, ext=".mp4", name=None)
    except (ValueError, KeyError, IndexError): return None

class Disk:
    """A file that is here already, read the way a file on Telegram is: so that a long pack gives its busiest stretches too."""
    def __init__(self, f): self.f = f
    def iter_download(self, media, offset=0, request_size=0, file_size=0):
        with open(self.f, "rb") as g:
            g.seek(offset)
            while b := g.read(request_size): yield b
