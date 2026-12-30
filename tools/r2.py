"""The Cloudflare R2 vault: one private bucket that this PC, GitHub and the publisher share. Standard library only (R2 speaks Amazon's S3 language).
   python tools/r2.py check       is the login right? Writes, reads and deletes one tiny file, then shows how full the bucket is
Settings, in .env here or as GitHub secrets: R2_ENDPOINT_URL (https://<account id>.r2.cloudflarestorage.com), R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY,
and R2_BUCKET_NAME (clipchannel-vault when it is not set). None of them is ever printed. The bucket is private: another service gets a link that runs out (presign).

What lies where:  raw/<channel>/<id>.tar      footage and plan from this PC, waiting for the daily render
                  clips/<id>.mp4 and .json    finished, waiting for your tap in Telegram
                  queue/<channel>/<when>_<id>.json   approved, waiting for the next free slot
                  posted/<channel>/<id>.json, failed/<channel>/<id>.json, state/..."""
import hashlib, hmac, http.client, json, re, sys, time, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
import notify
NAMES = ("R2_ENDPOINT_URL", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY"); BUCKET = "clipchannel-vault"
FREE = 10_000_000_000                                                      # bytes kept free of charge
ROOM = 9_000_000_000                                                       # nothing is added above this, so the free amount is never passed

class R2Error(RuntimeError): pass

def missing(): return [n for n in NAMES if not notify.setting(n)]
def ready(): return not missing()
def login():
    """(host, access key, secret key, bucket)"""
    if missing(): raise R2Error("not set up yet: " + ", ".join(missing()) + " (CLOUDFLARE_SETUP.md)")
    end, access, secret = map(notify.setting, NAMES); u = urllib.parse.urlsplit(end.strip())
    if u.scheme != "https" or not u.hostname: raise R2Error("R2_ENDPOINT_URL must look like https://<account id>.r2.cloudflarestorage.com")
    return u.hostname, access, secret, notify.setting("R2_BUCKET_NAME") or BUCKET

def signed(method, path, query, host, payload, key, secret, now, region="auto"):
    """The headers of one signed request (AWS Signature Version 4, region "auto")."""
    day, stamp = now.strftime("%Y%m%d"), now.strftime("%Y%m%dT%H%M%SZ"); head = {"host": host, "x-amz-content-sha256": payload, "x-amz-date": stamp}; names = ";".join(sorted(head))
    ask = "\n".join([method, path, query, *(f"{k}:{head[k]}" for k in sorted(head)), "", names, payload]); scope = f"{day}/{region}/s3/aws4_request"
    text = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(ask.encode()).hexdigest()]); k = ("AWS4" + secret).encode()
    for part in (day, region, "s3", "aws4_request"): k = hmac.new(k, part.encode(), "sha256").digest()
    return {**head, "authorization": f"AWS4-HMAC-SHA256 Credential={key}/{scope}, SignedHeaders={names}, Signature={hmac.new(k, text.encode(), 'sha256').hexdigest()}"}

def signed_link(path, host, key, secret, now, seconds, region="auto"):
    """A link that lets anyone who has it read one file until it runs out. It is a key in itself: never print it."""
    day, stamp = now.strftime("%Y%m%d"), now.strftime("%Y%m%dT%H%M%SZ"); scope = f"{day}/{region}/s3/aws4_request"
    q = "&".join(f"{k}={urllib.parse.quote(str(v), safe='-_.~')}" for k, v in (("X-Amz-Algorithm", "AWS4-HMAC-SHA256"), ("X-Amz-Credential", f"{key}/{scope}"), ("X-Amz-Date", stamp), ("X-Amz-Expires", seconds), ("X-Amz-SignedHeaders", "host")))
    text = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256("\n".join(["GET", path, q, f"host:{host}", "", "host", "UNSIGNED-PAYLOAD"]).encode()).hexdigest()]); k = ("AWS4" + secret).encode()
    for part in (day, region, "s3", "aws4_request"): k = hmac.new(k, part.encode(), "sha256").digest()
    return f"https://{host}{path}?{q}&X-Amz-Signature={hmac.new(k, text.encode(), 'sha256').hexdigest()}"

def call(method, key="", query=None, file=None, body=b"", to=None, kind="application/octet-stream", tries=4):
    """One request. file: a path to send, to: a path to save the answer in. Returns (status, bytes). The error text never holds a key."""
    host, access, secret, bucket = login()
    path = "/" + urllib.parse.quote(f"{bucket}/{key}" if key else bucket, safe="/-_.~"); q = "&".join(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(str(v), safe='-_.~')}" for k, v in sorted((query or {}).items()))
    if file:
        h = hashlib.sha256()
        with open(file, "rb") as f:
            while b := f.read(1 << 20): h.update(b)
        size, payload = Path(file).stat().st_size, h.hexdigest()
    else: size, payload = len(body), hashlib.sha256(body).hexdigest()
    for i in range(tries):
        c = http.client.HTTPSConnection(host, timeout=120)
        try:
            c.putrequest(method, path + ("?" + q if q else ""), skip_host=True, skip_accept_encoding=True)
            for k, v in signed(method, path, q, host, payload, access, secret, datetime.now(timezone.utc)).items(): c.putheader(k, v)
            if method == "PUT": c.putheader("content-length", str(size)); c.putheader("content-type", kind)
            c.endheaders()
            if method == "PUT":
                if file:
                    with open(file, "rb") as f:
                        while b := f.read(1 << 18): c.send(b)
                else: c.send(body)
            r = c.getresponse()
            if to and r.status == 200:
                part = Path(str(to) + ".part"); got = 0; part.parent.mkdir(parents=True, exist_ok=True)
                with open(part, "wb") as f:
                    while b := r.read(1 << 20): f.write(b); got += len(b)
                if got != int(r.headers.get("content-length") or got): raise OSError("short answer")
                part.replace(to); return 200, b""
            data = r.read()
            if r.status < 500 and r.status != 429: return r.status, data
            why = f"R2 said {r.status}"
        except (OSError, http.client.HTTPException) as x: why = f"no connection ({type(x).__name__})"
        finally: c.close()
        if i < tries - 1: time.sleep(2 ** i * 2)
    raise R2Error(why)

def must(status, data, ok=(200, 204)):
    if status in ok: return data
    code = re.search(rb"<Code>(\w+)</Code>", data); raise R2Error(f"R2 said {status}" + (f" ({code[1].decode()})" if code else ""))

def put(key, file): must(*call("PUT", key, file=file, tries=7, kind="video/mp4" if str(file).endswith(".mp4") else "application/octet-stream"))
def put_json(key, value): must(*call("PUT", key, body=json.dumps(value, ensure_ascii=False).encode(), kind="application/json"))
def get(key, to): must(*call("GET", key, to=to)); return Path(to)
def get_json(key, other=None):
    status, data = call("GET", key)
    return other if status == 404 else json.loads(must(status, data))
def exists(key): return call("HEAD", key)[0] == 200
def delete(key): must(*call("DELETE", key), ok=(200, 204, 404))

def listing(prefix=""):
    """[(key, bytes, time)] of everything whose name starts with prefix, in name order."""
    out, more = [], None
    while True:
        x = ET.fromstring(must(*call("GET", query={"list-type": 2, "prefix": prefix, **({"continuation-token": more} if more else {})}))); n = x.tag.split("}")[0] + "}" if x.tag.startswith("{") else ""
        out += [(c.findtext(n + "Key"), int(c.findtext(n + "Size")), datetime.fromisoformat(c.findtext(n + "LastModified").replace("Z", "+00:00"))) for c in x.iter(n + "Contents")]
        more = x.findtext(n + "NextContinuationToken")
        if x.findtext(n + "IsTruncated") != "true" or not more: return out

def presign(key, seconds=86400):
    """A link to one file for a service that has to fetch it, for at most 7 days."""
    host, access, secret, bucket = login(); return signed_link("/" + urllib.parse.quote(f"{bucket}/{key}", safe="/-_.~"), host, access, secret, datetime.now(timezone.utc), min(604800, int(seconds)))

def used(): return sum(size for _, size, _ in listing())

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] != ["check"]: sys.exit(__doc__)
    try:
        for n in NAMES: print(f"  {n:<22} {'set' if notify.setting(n) else 'MISSING'}")
        put_json("state/check.json", {"ok": True}); good = get_json("state/check.json") == {"ok": True}; delete("state/check.json")
        print("The vault works." if good else "The vault gave back something else."); print(f"In use: {used() / 1e9:.2f} of {FREE / 1e9:.0f} GB free.")
    except R2Error as x: sys.exit(f"The vault does not work yet: {x}")
