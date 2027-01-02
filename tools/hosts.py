"""Public files and folders on Pixeldrain, MediaFire and Google Drive, and single files on Dropbox (user, 2027-01-02; its own dl=1 address, no folders: those come as one zip), beside Mega (user, 2027-01-01). tools/tg_links.py asks here; there is nothing to start by hand.
Everything goes straight from this machine to the host, never through the paid proxy (the opener below knows no proxy at all), without a login and with none of our keys. Pixeldrain and MediaFire through their own public APIs, a MediaFire file by the address of the download button on its page.
MediaFire gets an ordinary browser's User-Agent and 3 to 5 seconds of pause between two questions, as the user asked. A captcha, a limit or a locked file is an answer: this program stops there and never looks for a way round it.
Not here, on purpose: TeraBox (wants an account's cookies) and Gofile (lets only its own web page or a paid account read a folder; a guest token with the page's secret would get past that check)."""
import html, json, random, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
import tg_links as T
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
PIXEL = re.compile(r"pixeldrain\.com/(?:(u|l)/|api/(file|list)/)([\w-]{8})(?![\w-])")
FIRE = re.compile(r"mediafire\.com/(?:(file|file_premium|view|download|folder)/|\?)([a-z0-9]{11,15})(?![a-z0-9])")
BOX = re.compile(r"dropbox\.com/(scl/fi|s)/([a-z0-9]{10,40})/([^/?#\s]+)(?:\?([^#\s]*))?")
FIRE_API, PIXEL_API = "https://www.mediafire.com/api/1.5/", "https://pixeldrain.com/api/"
BUTTON = re.compile(r"https://download\d*\.mediafire\.com/[^\s\"'<>]+")
DEEP, FOLDERS, FILES = 5, 60, 3000                                         # levels, subfolders and files of one MediaFire folder
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))       # no proxy, whatever the environment says
_last = {}

def one(url):
    """(service, id, "") of an address on one of these hosts, or None."""
    if q := PIXEL.search(url): return ("pixelfolder" if "l" in (q[1] or "")[:1] or q[2] == "list" else "pixel"), q[3], ""
    if q := FIRE.search(url): return ("mediafirefolder" if q[1] == "folder" else "mediafire"), q[2], ""
    if q := BOX.search(url):
        key = re.search(r"(?:^|&)rlkey=([a-z0-9]{10,60})(?:&|$)", q[4] or ""); return None if q[1] == "scl/fi" and not key else ("dropbox", f"{q[1]}/{q[2]}/{q[3]}", key[1] if key else "")

def ask(url, service, extra=None):
    """An open answer, or None when the thing is gone or private. Raises Limit (captcha, too much) and Later (network)."""
    fire = service.startswith("mediafire")
    if fire and (wait := _last.get("fire", 0) + random.uniform(3, 5) - time.time()) > 0: time.sleep(wait)
    try: return DIRECT.open(urllib.request.Request(url, headers={"User-Agent": BROWSER if fire else T.AGENT, **(extra or {})}), timeout=60)
    except urllib.error.HTTPError as x:
        said = x.read(3000)
        if x.code in (429, 509) or x.code == 403 and re.search(rb"captcha|limit|hotlink|Just a moment", said, re.I): raise T.Limit(f"{service.removesuffix('folder')} gives nothing more for now") from None
        if x.code in (400, 401, 403, 404, 410, 451): return None
        raise T.Later("no answer") from None
    except OSError: raise T.Later("no answer") from None
    finally:
        if fire: _last["fire"] = time.time()

def told(url, service):
    r = ask(url, service)
    if r is None: return None
    with r: b = r.read(20_000_000)
    try: d = json.loads(b)
    except ValueError: raise T.Later("no list") from None
    return d if isinstance(d, dict) else None

def item(service, id_, name, size, way=""): return {"link": (service, id_, ""), "name": str(name or ""), "path": f"{way} / {name}" if way else str(name or ""), "size": int(size) if str(size or "").isdigit() else 0, "media": None}

def listing(q):
    """The files behind a link, in the shape of tg_links.tree: sizes and names, no lengths, because these hosts do not tell them. None: gone or private."""
    service, id_, _ = q
    if service == "pixel": d = told(f"{PIXEL_API}file/{id_}/info", service); return None if not d or not d.get("name") else [item("pixel", id_, d["name"], d.get("size"))]
    if service == "pixelfolder":
        d = told(f"{PIXEL_API}list/{id_}", service); return None if not d or "files" not in d else [item("pixel", f["id"], f.get("name"), f.get("size"), str(d.get("title") or "")) for f in d["files"] if re.fullmatch(r"[\w-]{8}", str(f.get("id")))]
    if service == "mediafire": d = ((told(f"{FIRE_API}file/get_info.php?quick_key={id_}&response_format=json", service) or {}).get("response") or {}).get("file_info"); return None if not d or d.get("password_protected") == "yes" else [item("mediafire", id_, d.get("filename"), d.get("size"))]
    if service == "mediafirefolder":
        out, todo, seen = [], [(id_, "", 0)], set()
        while todo and len(seen) < FOLDERS and len(out) < FILES:
            k, way, deep = todo.pop(0)
            if k in seen: continue
            seen.add(k)
            for kind in ("files", "folders"):
                for chunk in range(1, 31):
                    d = ((told(f"{FIRE_API}folder/get_content.php?folder_key={k}&content_type={kind}&chunk={chunk}&response_format=json", service) or {}).get("response") or {}).get("folder_content")
                    if d is None:
                        if k == id_ and kind == "files" and chunk == 1: return None
                        break
                    if kind == "files": out += [item("mediafire", f["quickkey"], f.get("filename"), f.get("size"), way) for f in d.get("files") or [] if re.fullmatch(r"[a-z0-9]{11,15}", str(f.get("quickkey"))) and f.get("password_protected") != "yes" and f.get("privacy") != "private"]
                    elif deep < DEEP: todo += [(f["folderkey"], f"{way} / {f.get('name')}" if way else str(f.get("name") or ""), deep + 1) for f in d.get("folders") or [] if re.fullmatch(r"[a-z0-9]{11,15}", str(f.get("folderkey")))]
                    if d.get("more_chunks") != "yes": break
        return out[:FILES]
    if service == "dropbox": A = dropbox(q); return None if A is None else [{**item("dropbox", id_, A[2], A[1]), "link": tuple(q)}]
    if service == "drive": A = drive(id_); return None if A is None else [item("drive", id_, A[2], A[1])]
    if service == "drivefolder": L = T.inside(q); return None if L is None else [item("drive", k[1], n.rsplit("/", 1)[-1], 0, " / ".join(n.split("/")[:-1])) for k, n in L]

def drive(id_):
    """(address, size, name) of a public file on Google Drive, or None."""
    url = f"https://drive.usercontent.google.com/download?id={id_}&export=download&confirm=t"; r = ask(url, "drive")
    if r is None: return None
    with r: kind, size, said = r.headers.get("Content-Type", ""), r.headers.get("Content-Length") or "", r.headers.get("Content-Disposition") or ""
    if "text/html" in kind or not size.isdigit(): raise T.Later("private or over Google's limit")
    found = re.search(r"filename\*=UTF-8''([^;]+)", said) or re.search(r'filename="?([^";]+)', said); return url, int(size), urllib.parse.unquote(found[1]).strip() if found else ""

def dropbox(q):
    """(address, size, name) of a public file on Dropbox, or None: dl=1 gives the file itself, a page instead means it is gone or private."""
    _, id_, key = q; url = f"https://www.dropbox.com/{urllib.parse.quote(id_, safe='/%')}?" + (f"rlkey={key}&" if key else "") + "dl=1"; r = ask(url, "dropbox")
    if r is None: return None
    with r: kind, size = r.headers.get("Content-Type", ""), r.headers.get("Content-Length") or ""
    return None if "text/html" in kind or not size.isdigit() else (url, int(size), urllib.parse.unquote(id_.rsplit("/", 1)[-1]))

def address(q):
    """(address of the bytes, size) of one file, or None when it is gone. MediaFire's address comes from the button on the file's page and works for a few hours only."""
    service, id_, _ = q
    if service == "drive": A = drive(id_); return A and A[:2]
    if service == "dropbox": A = dropbox(q); return A and A[:2]
    L = listing(q)
    if not L: return None
    if service == "pixel": return f"{PIXEL_API}file/{id_}?download", L[0]["size"]
    r = ask(f"https://www.mediafire.com/file/{id_}/", service)
    if r is None: return None
    with r: page = html.unescape(r.read(3_000_000).decode("utf-8", "replace"))
    tag = next((t for t in re.findall(r"<a\b[^>]*>", page) if re.search(r'aria-label="Download file"|id="downloadButton"', t) and BUTTON.search(t)), ""); m = BUTTON.search(tag or page)
    if not m: raise T.Limit("mediafire wants a person here") if re.search(r"captcha|Just a moment", page, re.I) else T.Later("no address")
    return m[0], L[0]["size"]

def measure(q):
    """(width, height, seconds) of one file, read from its index without fetching it; None when it does not say. These hosts tell no lengths, and a picked file has to be told from a whole film."""
    import subprocess
    if not (A := address(q)): return None
    try: d = json.loads(subprocess.run(["ffprobe", "-v", "quiet", "-user_agent", T.AGENT, "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", A[0]], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, env=T.plain_env()).stdout); s = d["streams"][0]; return int(s["width"]), int(s["height"]), int(float(d["format"]["duration"]))
    except (subprocess.TimeoutExpired, OSError, ValueError, KeyError, IndexError): return None

def chunks(url, service, at, size, step):
    """The bytes from `at` on, in blocks. The host has to begin at the right place: 206, or 200 when everything was asked for."""
    r = ask(url, service, {"Range": f"bytes={at}-{size - 1}"} if at else None)
    if r is None: raise T.Later("gone")
    with r:
        if "text/html" in (r.headers.get("Content-Type") or "") or at and (r.status != 206 or not str(r.headers.get("Content-Range")).startswith(f"bytes {at}-")): raise T.Later("no such part")
        while b := r.read(step): yield b

def save(q, to):
    """One whole file to `to`. True when every byte came."""
    if not (A := address(q)): raise T.Later("gone")
    got, end = 0, time.time() + T.SLOW
    with open(to, "wb") as f:
        for b in chunks(A[0], q[0], 0, A[1], 1 << 20):
            f.write(b); got += len(b)
            if got > T.MOST or time.time() > end: break
    return got == A[1]
