"""YouTube's long streams without YouTube (user, 2027-01-01: nothing is paid any more). Two things:
  info(video)            the pictures and sounds of a video as yt-dlp would list them, from a public Invidious server that says itself that its API is open to everybody ("open_servers" in
                         config/vault_sources.json). Its addresses give exact pieces, so a slice of 20 seconds costs 8 MB. Asked under our own name, three pieces at a time, 300 MB a job at most.
  keep, known            what was learnt about a stream once (the most replayed places, the captions) stays in the private vault, so YouTube is asked for it only once.
Not here, on purpose: public Cobalt servers (Cobalt: not meant for other projects without permission) and Piped (none of its fifteen servers gave a stream on 2027-01-01)."""
import json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
AGENT, MOST, LANES = "clip-engine/1.0", 300, 3                              # MB a job from volunteers' servers, and pieces at the same time
DOWN = {}; USED = [0.0]; NOTES = "state/streams/"
def servers():
    try: L = json.loads((ROOT / "config/vault_sources.json").read_text(encoding="utf-8")).get("open_servers", [])
    except (OSError, ValueError): return []
    return [s for s in L if re.fullmatch(r"https://[\w-]+(?:\.[\w-]+)+", s) and DOWN.get(s, 0) < 2]
def failed(server): DOWN[server] = DOWN.get(server, 0) + 1
def one(f, base):
    """One entry of the server's list in the form yt-dlp gives, or None."""
    kind = str(f.get("type") or ""); m = re.match(r'(video|audio)/(mp4|webm); codecs="([^"]+)"', kind); u = urllib.parse.urljoin(base + "/", str(f.get("url") or ""))
    if not m or urllib.parse.urlsplit(u).scheme != "https" or urllib.parse.urlsplit(u).hostname != urllib.parse.urlsplit(base).hostname: return None      # only through the server itself, never to an address it makes up
    film = m[1] == "video"; w, _, h = str(f.get("size") or "").partition("x"); tbr = float(f.get("bitrate") or 0) / 1000; track = f.get("audioTrack") or {}
    if film and not (w.isdigit() and h.isdigit()): return None
    return {"format_id": str(f.get("itag")) + ("-drc" if "drc" in urllib.parse.unquote(u) else ""), "url": u, "of": "open", "server": base, "protocol": "https", "ext": "webm" if m[2] == "webm" else "mp4" if film else "m4a", "http_headers": {"User-Agent": AGENT},
            "vcodec": m[3] if film else "none", "acodec": "none" if film else m[3], "tbr": tbr, "filesize": int(f.get("clen") or 0), **({"width": int(w), "height": int(h), "fps": f.get("fps")} if film else {"abr": tbr, "language_preference": 10 if "original" in str(track.get("displayName")).lower() else 5 if track.get("isDefault") else 0})}
def info(vid):
    """{"id", "title", "duration", "formats" ...} from the first server that answers, or None."""
    for s in servers() if USED[0] < MOST * 1e6 and re.fullmatch(r"[\w-]{11}", vid or "") else ():
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{s}/api/v1/videos/{vid}?local=true", headers={"User-Agent": AGENT, "Accept": "application/json"}), timeout=30) as r: d = json.loads(r.read(6_000_000))
            F = [q for q in (one(f, s) for f in d.get("adaptiveFormats") or []) if q]
            if any((q.get("height") or 0) >= 720 for q in F) and any(q["vcodec"] == "none" for q in F): return {"id": vid, "title": d.get("title") or "", "duration": d.get("lengthSeconds"), "channel": d.get("author") or "", "view_count": d.get("viewCount"), "timestamp": d.get("published"), "formats": F}
        except (OSError, ValueError, TypeError, AttributeError): pass
        failed(s)
    return None
def open_(req, timeout=30):
    """One piece from an open server, counted."""
    r = urllib.request.urlopen(req, timeout=timeout); USED[0] += float(r.headers.get("Content-Length") or 0); return r

def known(vid):
    """(details, captions) of a stream that was asked about before, or None."""
    import r2
    try: d = r2.get_json(f"{NOTES}{vid}.json") if r2.ready() else None
    except (r2.R2Error, ValueError): return None
    return (d["info"], d["segments"]) if isinstance(d, dict) and d.get("info") and d.get("segments") and (d["info"].get("heatmap") or time.time() - (d.get("at") or 0) < 7 * 86400) else None      # without the graph it is asked about again after a week
FIELDS = ("id", "title", "duration", "channel", "uploader", "uploader_id", "channel_id", "timestamp", "upload_date", "view_count", "heatmap", "chapters", "categories", "language")
def keep(vid, info, segments):
    import r2
    if not (r2.ready() and info and segments): return False
    try: r2.put_json(f"{NOTES}{vid}.json", {"at": int(time.time()), "info": {k: info[k] for k in FIELDS if info.get(k) is not None}, "segments": segments}); return True
    except r2.R2Error: return False
