"""Why a run ended without a clip, in plain words, for the owner's Telegram. Standard library only: the job that sends it has no packages.
What the tools print (titles, links) is kept out of the public build log: only the reason goes there."""
import collections, contextlib, os, re, sys
CI = bool(os.environ.get("GITHUB_ACTIONS"))
KNOWN = [(r"not a bot|confirm you.{0,3}re not", 'YouTube refused this machine ("confirm you\'re not a bot")'),
         (r"IP address is unable to access|blocked by network", "Reddit blocked this machine"),
         (r"Pullpush gave no answer(?: \((.*?)\))?", "the Reddit archive (Pullpush) did not answer"),
         (r"\b429\b|Too Many Requests", "the site said: too many requests"),
         (r"Requested format is not available", "no version of the video is big enough"),
         (r"No streams read from", "YouTube gave no list of streams"),
         (r"no English captions yet", "the newest streams have no captions yet")]

NO_VIDEO = "the video could not be downloaded"
FETCH = {words for _, words in KNOWN[:-1]} | {NO_VIDEO}      # these happen before a clip exists

def reason(text):
    """The first known cause found in what a tool said, or None."""
    for pattern, words in KNOWN:
        m = re.search(pattern, str(text), re.I)
        if m: return words + (f": {m[1]}" if m.groups() and m[1] else "")

def network(text):
    """The kind of a failed download in a few words of ours, for the public log: " (HTTP 403)", " (no answer in time)", or "" when nobody knows."""
    t = str(text); m = re.search(r"HTTP (?:Error|error|status)?:? ?(\d{3})", t)
    return f" (HTTP {m[1]})" if m else " (no answer in time)" if re.search(r"timed out|no answer in|timeout", t, re.I) else " (no connection)" if re.search(r"resolve|refused|reset|SSL|EOF", t) else " (ffmpeg stopped)" if re.search(r"ffmpeg|Postprocessing|Conversion failed", t) else ""

def crash(x):
    """Where a program of ours stopped, without a word of what it was working on: "could not be made (ValueError, look.py line 40)". x: the CalledProcessError, with stderr when it was captured."""
    said = getattr(x, "stderr", None) or ""; said = said.decode("utf-8", "replace") if isinstance(said, bytes) else str(said)
    if m := re.search(r"^Not rendered: ([a-z ,']{5,90})", said, re.M): return "not drawn: " + m[1].strip()
    at = [(re.split(r"[\\/]", f)[-1], n) for f, n in re.findall(r'File "([^"\n]+\.py)", line (\d+)', said) if not re.search(r"(?i)[\\/](site-packages|lib|python3?[\d.]*)[\\/]", f)]; kind = re.findall(r"^(?:\w+\.)*([A-Z]\w*(?:Error|Exception|Exit|Expired|Interrupt))\b", said, re.M)
    return f"could not be made ({kind[-1] if kind else type(x).__name__}" + (f", {at[-1][0]} line {at[-1][1]}" if at else f", code {x.returncode}" if getattr(x, "returncode", None) is not None else "") + ")"

BROKE = re.compile(r"it broke \([A-Za-z]+(?:, \w+\.py line \d+)?\)")
def where(x):
    """A mistake of ours that nobody expected, in words for the public log: "it broke (TypeError, look.py line 40)". Never its own text, which can hold a title or a link."""
    import traceback
    at = [f for f in traceback.extract_tb(x.__traceback__) if not re.search(r"(?i)[\\/](site-packages|lib|python3?[\d.]*)[\\/]", f.filename)]
    return f"it broke ({type(x).__name__}" + (f", {re.split(r'[\\/]', at[-1].filename)[-1]} line {at[-1].lineno}" if at else "") + ")"

PUBLIC = ((r"^the video is private or gone", "the video is private or gone"), (r"^the video is for members", "the video is for members only"), (r"^the video has an age limit", "the video has an age limit"), (r"^the stream is not there", "the stream is not there to watch yet"), (r"not a bot", "YouTube refused this machine"), (r"data limit", "the data limit was reached"), (r"proxy|tunnel", "the proxy did not answer"), (r"timed out|no answer in", "no answer in time"), (r"did not describe", "YouTube did not describe it"), (r"no direct|could not download|arrived broken", "the part could not be downloaded"),
          (r"logo|watermark|name in a corner|burned|subtitle", "a logo or writing"), (r"graphics|timer|chat|score box|covered", "graphics over the picture"), (r"only talk|talks", "only talk"), (r"kbit|too thin|bit rate|enlarged|soft|blur|sharp", "not sharp enough"), (r"views|replay|popular", "no proof that people like it"),
          (r"nobody|no vision|got no answer", "nobody could look"), (r"story|hook|build|payoff|beginning|ending|complete", "no complete story"), (r"niche|does not fit|what this account", "does not fit the account"), (r"\d+\s*(?:/|of|out of)\s*100|score|under 82", "under the score"), (r"song|music", "no fitting song"), (r"lead|protagonist|person", "not one lead"), (r"close|face|zoomed", "framed too close"))
def public(text):
    """The kind of reason, in our own words only, for a log that everybody can read."""
    if m := BROKE.search(str(text)): return m[0]
    return reason(text) or next((w for p, w in PUBLIC if re.search(p, str(text), re.I)), "another reason")

def note(text):
    """On GitHub: shown on the run's own page, where anyone can read it. Only for reasons made of our own words."""
    if CI: print(f"::notice::{text}", flush=True)

class Heard:
    def __init__(self, out): self.out, self.parts = out, []
    def reconfigure(self, **_): pass                                       # a tool that is loaded while somebody listens may ask for UTF-8: this keeps text as it is
    def write(self, s):
        self.parts.append(s)
        if not CI: self.out.write(s)
        return len(s)
    def flush(self): self.out.flush()
    def text(self): return "".join(self.parts)

@contextlib.contextmanager
def listen():
    """Remembers what is printed inside. On GitHub it is not shown, on your own PC it still is."""
    h = Heard(sys.stdout)
    with contextlib.redirect_stdout(h): yield h

def report(who, reasons, missing=0):
    """The message for a channel that made nothing. reasons: one line for every clip that was tried."""
    lines = [f"⚠️ {who}: 0 clean clips passed. Nothing was drawn as a replacement and nothing was posted."]
    if reasons: lines += ["What happened:"] + [f"• {n}x {r}" if n > 1 else f"• {r}" for r, n in collections.Counter(reasons).most_common(8)]
    if missing: lines.append(f"• {missing} job{'s' if missing > 1 else ''} stopped without a report (look for a red job on GitHub)")
    if reasons and all(r.startswith(tuple(FETCH)) for r in reasons): lines.append("The videos could not be fetched, so the score was never reached.")
    return "\n".join(lines)

if __name__ == "__main__":                                                 # python tools/outcome.py logs/x.txt: where the program that wrote this log stopped, for the public log of the run
    from types import SimpleNamespace
    from pathlib import Path
    f = Path(sys.argv[1]); print("::warning::" + crash(SimpleNamespace(stderr=f.read_text(encoding="utf-8", errors="replace") if f.exists() else "", returncode="?")).replace("could not be made", "a step stopped early"))
