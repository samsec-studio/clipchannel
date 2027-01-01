"""Scene packs that a Telegram post only links to: public single files on Mega and Google Drive (user, 2026-12-31). tools/telethon_harvester.py asks here; there is nothing to start by hand.
Only video files (.mp4, .mov) of 8 GB at most (user, 2027-01-01; it was 2.5), and of a public folder three in a run, listed first and never fetched whole (user, the same night): no archives, nothing behind a login, a short link or an advert page. Only the id (and Mega's key) is taken out of a post and the address is built anew, so a post can send this
program nowhere else. Size and, on Drive, the name are asked before anything is downloaded. Mega's files come through its public API, curl and openssl, Drive's through gdown, which GitHub installs; where they are missing, links are left alone. They get none of our keys and never the paid proxy.
A link is a key to somebody's file: never print one. The vault remembers each link by its fingerprint (state/telegram.json, "links"), so no file is fetched twice."""
import base64, hashlib, importlib.util, json, os, re, shutil, struct, subprocess, sys, tempfile, types, urllib.error, urllib.parse, urllib.request
FOLDERS, PER = 10, 3                                                      # folders listed in a run, videos of one folder in a run
MOST, EACH, TRIES, SLOW = 8 * 1024 ** 3, 14, 3, 1500                               # bytes of a file, linked files of a run, attempts for a link that fails for the moment, seconds of one download
AGENT = "clip-engine"
MEGA = re.compile(r"mega(?:\.co)?\.nz/(?:file/([\w-]{8})#([\w-]{43})|#!([\w-]{8})!([\w-]{43}))")
DRIVE = re.compile(r"(?:drive|docs)\.google\.com/(?:file/(?:u/\d+/)?d/|(?:u/\d+/)?(?:open|uc)\?(?:[\w=&%.-]*&)?id=)([\w-]{20,60})|drive\.usercontent\.google\.com/(?:download|uc)\?(?:[\w=&%.-]*&)?id=([\w-]{20,60})")
MEGAS = re.compile(r"mega(?:\.co)?\.nz/(?:folder/([\w-]{8})#([\w-]{22})|#F!([\w-]{8})!([\w-]{22}))(?:/(file|folder)/([\w-]{8}))?(?![\w-])")
DRIVES = re.compile(r"drive\.google\.com/(?:drive/(?:u/\d+/|mobile/)*folders/|folderview\?(?:[\w=&%.-]*&)?id=)([\w-]{20,60})")
VIDEO = re.compile(r"\.(?:mp4|mov)$", re.I)
URL = re.compile(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}/\S+", re.I)

class Later(RuntimeError): "It did not work this time (a limit, the network): the link may be tried again another day."
class Limit(Later): "Mega gives this machine nothing more for now: everything else from there waits for the next run."

def tools():
    """The services this machine has a program for."""
    return {s for s, there in (("mega", shutil.which("curl") and shutil.which("openssl")), ("drive", importlib.util.find_spec("gdown")), ("pixel", True), ("mediafire", True)) if there}

def one(url):
    """(service, id, key) of an address, or None."""
    if q := MEGA.search(url): return "mega", q[1] or q[3], q[2] or q[4]
    if q := DRIVE.search(url): return "drive", q[1] or q[2], ""
    if q := MEGAS.search(url): return "megafolder", q[1] or q[3], (q[2] or q[4]) + (f"/{q[5]}/{q[6]}" if q[6] else "")
    if q := DRIVES.search(url): return "drivefolder", q[1], ""
    import hosts; return hosts.one(url)                                    # Pixeldrain and MediaFire

def mark(q): return "tl_" + hashlib.sha1(f"{q[0]}:{q[1]}".encode()).hexdigest()[:20]

def find(m):
    """[(link, title)] of a message. Addresses in its text, behind words and under buttons. In a list of several links the title is what stands right before each of them."""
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
    return out

def b64(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def mega(body, folder=""):
    """One question to Mega's public API. None: gone or private."""
    r = ask("https://g.api.mega.co.nz/cs" + (f"?n={folder}" if folder else ""), json.dumps([body]).encode())
    if r is None: raise Later("no answer")
    with r: got = json.loads(r.read(20_000_000) or b"null")
    got = got[0] if isinstance(got, list) and got else got
    if isinstance(got, int):
        if got == -17: raise Limit("Mega's free limit")
        if got in (-3, -4, -6, -18): raise Later("busy")               # try again, too many questions, no transfer left for this address
        return None
    return got if isinstance(got, dict) else None

def inside(q):
    """[(link, name)] of the videos in a public folder, in its own order; None when it is gone or private. Only the list is fetched."""
    service, id_, key = q
    if service == "drivefolder":
        try: done = subprocess.run([sys.executable, "-m", "gdown", "--json", "--quiet", "--no-cookies", "--user-agent", AGENT, f"https://drive.google.com/drive/folders/{id_}"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", env=plain_env(), timeout=180)
        except (subprocess.TimeoutExpired, OSError): raise Later("no list") from None
        if done.returncode: return None
        L = [(one(str(e.get("url"))), str(e.get("path") or "")) for e in json.loads(done.stdout or "[]") if isinstance(e, dict)]; return [(k, n) for k, n in L if k and k[0] == "drive" and VIDEO.search(n)]
    L = tree(q); return None if L is None else [(x["link"], x["name"]) for x in L if VIDEO.search(x["name"]) and 3e6 <= x["size"] <= MOST]

def media(fa, raw):
    """(width, height, seconds) that Mega itself noted about a video when it was uploaded, or None. It stands in the list, so nothing of the film is fetched: eight bytes, XXTEA with the second half of the file's key, then four numbers."""
    m = re.search(r":8\*([\w-]{11})", fa or "")
    if not m: return None
    U = 0xffffffff; v0, v1 = struct.unpack("<2I", b64(m[1])[:8]); k = struct.unpack(">4I", raw[16:32]); D = 0x9E3779B9; s = 32 * D & U
    mx = lambda z, y, p, e: ((z >> 5 ^ y << 2 & U) + (y >> 3 ^ z << 4 & U) & U) ^ ((s ^ y) + (k[p & 3 ^ e] ^ z) & U)
    while s: e = s >> 2 & 3; v1 = v1 - mx(v0, v0, 1, e) & U; v0 = v0 - mx(v1, v1, 0, e) & U; s = s - D & U
    n = int.from_bytes(struct.pack("<2I", v0, v1), "little"); big = lambda x, more: (x >> 1 << 3) + more if x & 1 else x >> 1
    w, h, t = big(n & 32767, 16384), big(n >> 15 & 32767, 16384), big(n >> 38 & 262143, 131100); return (w, h, t) if 16 <= w <= 16384 and 16 <= h <= 16384 and t else None

def named(a, key):
    """The name inside Mega's encrypted attributes, or None when the key does not fit."""
    import pyaes                                                            # comes with telethon
    a = b64(a); cbc = pyaes.AESModeOfOperationCBC(key, iv=b"\0" * 16); text = b"".join(cbc.decrypt(a[i:i + 16]) for i in range(0, len(a) // 16 * 16, 16))
    if text[:5] != b'MEGA{': return None
    return str(json.JSONDecoder().raw_decode(text[4:].rstrip(b"\0").decode("utf-8", "replace"))[0].get("n") or "")

KNOWN = {}                                                                  # length in seconds of the videos that were listed, by their mark
def tree(q):
    """Everything in a public Mega folder or behind a link to one file: [{"link", "name", "path", "size", "media"}], all sizes and kinds, subfolders too. None: gone or private. Only the list is fetched."""
    def note(L):
        for x in L: KNOWN[mark(x["link"])] = (x["media"] or (0, 0, 0))[2]
        return L
    if not q[0].startswith("mega"):
        import hosts; L = hosts.listing(q); return None if L is None else note(L)
    import pyaes
    _, id_, key = q; fold = lambda k: bytes(x ^ y for x, y in zip(k[:16], k[16:]))
    if q[0] == "mega":
        got = mega({"a": "g", "p": id_})
        if not got or "at" not in got: return None
        raw = b64(key); name = named(got["at"], fold(raw)); return None if name is None else note([{"link": ("mega", id_, key), "name": name, "path": name, "size": got.get("s") or 0, "media": media(got.get("fa"), raw)}])
    key, _, rest = key.partition("/"); kind, _, sub = rest.partition("/"); got = mega({"a": "f", "c": 1, "r": 1, "ca": 1}, id_); out = []
    if not got: return None
    N = {n["h"]: n for n in got.get("f") or [] if isinstance(n, dict) and n.get("h")}; ecb = pyaes.AESModeOfOperationECB(b64(key)); K, names = {}, {}
    for n in N.values():
        for part in str(n.get("k") or "").split("/"):                       # one key for each share the file is in: the one that opens its name is ours
            try:
                k = b64(part.split(":")[-1]); k = b"".join(ecb.decrypt(k[i:i + 16]) for i in range(0, len(k) // 16 * 16, 16)); name = named(n["a"], fold(k) if len(k) == 32 else k[:16])
            except (ValueError, KeyError, TypeError, IndexError): continue
            if name is not None: K[n["h"]], names[n["h"]] = k, name; break
    def way(n):
        L = []
        for _ in range(30):
            if n is None: break
            L.insert(0, n["h"]); n = N.get(n.get("p"))
        return L
    for n in N.values():
        W = way(n)
        if n.get("t") != 0 or not re.fullmatch(r"[\w-]{8}", n["h"]) or len(K.get(n["h"], b"")) != 32 or kind == "file" and n["h"] != sub or kind == "folder" and sub not in W: continue
        k = K[n["h"]]; out.append({"link": ("mega", n["h"], f"{id_}/{fold(k).hex()}/{k[16:24].hex()}"), "name": names[n["h"]], "path": " / ".join(names.get(h, "?") for h in W), "size": n.get("s") or 0, "media": media(n.get("fa"), k)})
    if not K and N: raise ValueError("the key of this folder does not fit")
    return note(out)

def plain_env(): return {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TEMP", "TMP", "PYTHONUTF8", "LD_LIBRARY_PATH")}      # none of our keys

def address(q):
    """(address of the bytes, size, key, nonce) of one public Mega file, out of a folder or alone; None when it is gone. Raises Limit when Mega gives this machine nothing more for now."""
    _, id_, key = q
    if "/" in key: folder, key, nonce = key.split("/"); got = mega({"a": "g", "g": 1, "ssl": 2, "n": id_}, folder)
    else: raw = b64(key); key, nonce = bytes(x ^ y for x, y in zip(raw[:16], raw[16:])).hex(), raw[16:24].hex(); got = mega({"a": "g", "g": 1, "ssl": 2, "p": id_})
    if got is None: return None
    if got.get("e") == -17: raise Limit("Mega's free limit")
    url = str(got.get("g") or "")
    if not re.match(r"https://[\w.-]+\.mega(?:\.co)?\.nz/", url): raise Later("no address")
    return url, int(got.get("s") or 0), key, nonce

def from_mega(q, to):
    """One whole file: Mega names the address of its bytes, openssl takes the encryption off (AES in counter mode, as Mega documents it)."""
    if not (A := address(q)): raise Later("gone")
    url, size, key, nonce = A
    with tempfile.TemporaryFile() as said:
        a = subprocess.Popen(["curl", "-sSf", "--proto", "=https", "--max-time", str(SLOW), "--max-filesize", str(int(MOST)), "-A", AGENT, url], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=said, env=plain_env())
        try: b = subprocess.run(["openssl", "enc", "-d", "-aes-128-ctr", "-K", key, "-iv", nonce + "0" * 16, "-out", str(to)], stdin=a.stdout, capture_output=True, env=plain_env(), timeout=SLOW + 60); good = a.wait(60) == 0 and b.returncode == 0 and to.exists() and to.stat().st_size == size
        finally: a.stdout.close(); a.poll() is None and a.kill()
        said.seek(0)
        if not good and b"509" in said.read(4000): to.unlink(missing_ok=True); raise Limit("Mega's free limit")
    return good

class Remote:
    """A file on Mega or one of tools/hosts.py in the place of a Telegram client: telethon_harvester.grab fetches a small one whole and of a long pack only the busiest seconds, so 400 MB of 8 GB are enough."""
    def __init__(self, q):
        self.link = q; self.key = None
        if q[0] != "mega": import hosts; A = hosts.address(q)
        else: A = address(q)
        if not A: raise Later("gone")
        self.url, self.size, *rest = A
        if rest: self.key, self.nonce = rest
    def download_media(self, media, to):
        import hosts
        if not (from_mega if self.key else hosts.save)(self.link, __import__("pathlib").Path(to)): raise Later("the download stopped")
    def iter_download(self, media, offset=0, request_size=0, file_size=0):
        at = offset
        if not self.key: import hosts; yield from hosts.chunks(self.url, self.link[0], offset, self.size, request_size); return
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{self.url}/{offset}-{self.size - 1}", headers={"User-Agent": AGENT}), timeout=60) as r:
                while b := r.read(request_size):
                    yield subprocess.run(["openssl", "enc", "-d", "-aes-128-ctr", "-K", self.key, "-iv", self.nonce + (at // 16).to_bytes(8, "big").hex()], input=b, capture_output=True, env=plain_env(), check=True).stdout; at += len(b)
        except urllib.error.HTTPError as x: raise (Limit if x.code == 509 else Later)("Mega's free limit" if x.code == 509 else "no answer") from None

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
        if "/" in q[2]: return ""                                          # out of a folder: its list told the name and the size
        got = mega({"a": "g", "p": id_})
        if got is None: return "the linked file is gone"
        name, size = "", got.get("s")
    elif service != "drive":
        L = tree(q)
        if not L: return "the linked file is gone"
        if not VIDEO.search(L[0]["name"]): return "the linked file is no single video"
        size = L[0]["size"]
    else:
        r = ask(f"https://drive.usercontent.google.com/download?id={id_}&export=download&confirm=t")
        if r is None: return "the linked file is gone or private"
        with r: kind, size, said = r.headers.get("Content-Type", ""), r.headers.get("Content-Length"), r.headers.get("Content-Disposition") or ""
        if "text/html" in kind or not said: return "the linked file is private or over Google's limit"
        found = re.search(r"filename\*=UTF-8''([^;]+)", said) or re.search(r'filename="?([^";]+)', said); name = urllib.parse.unquote(found[1]).strip() if found else ""
        if not VIDEO.search(name): return "the linked file is no single video"
    if not str(size or "").isdigit(): return "the size of the linked file is unknown"
    return "the linked file is over 8 GB" if int(size) > MOST else "the linked file is too small" if int(size) < 3e6 else ""

def fetch(q, to):
    """Downloads one looked-at file to `to`. "" when it is there and a video, else why not."""
    service, id_, key = q; env, cmd = plain_env(), None
    if service == "drive": cmd = [sys.executable, "-m", "gdown", "--quiet", "--no-cookies", "--user-agent", AGENT, "-O", str(to), f"https://drive.google.com/uc?id={id_}"]
    import hosts
    try: done = (from_mega if service == "mega" else hosts.save)(q, to) if not cmd else subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=SLOW, cwd=to.parent).returncode == 0 and to.exists()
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

def test():
    """Does this machine really get files from Mega and Drive? The links wait in the vault (state/link_test.json: [[service, id, key]]). Whole files are fetched, measured and thrown away; numbers only, never a link."""
    import time, r2
    print("programs:", ", ".join(sorted(tools())) or "none"); good = 0; L = r2.get_json("state/link_test.json") or []
    for n, q in enumerate(L, 1):
        with tempfile.TemporaryDirectory() as d:
            f = __import__("pathlib").Path(d) / "x.mp4"; t = time.time()
            try: no = look(tuple(q)) or fetch(tuple(q), f)
            except Later as x: no = str(x)
            a = None if no else about(f); good += bool(a)
            print(f"{n}. {q[0]}{' (out of a folder)' if '/' in q[2] else ''}: " + (f"{a.size / 1e6:.0f} MB in {time.time() - t:.0f} s, {a.width}x{a.height}, {a.duration:.0f} s of video" if a else no or "came, but is no video"), flush=True)
    print(f"{good} of {len(L)} files came"); return 0 if good else 1

if __name__ == "__main__": sys.exit(test() if sys.argv[1:] == ["--test"] else __doc__)
