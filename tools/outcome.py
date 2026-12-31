"""Why a run ended without a clip, in plain words, for the owner's Telegram. Standard library only: the job that sends it has no packages.
What the tools print (titles, links) is kept out of the public build log: only the reason goes there."""
import collections, contextlib, os, re, sys
CI = bool(os.environ.get("GITHUB_ACTIONS"))
KNOWN = [(r"not a bot|confirm you.{0,3}re not", 'YouTube refused this machine ("confirm you\'re not a bot")'),
         (r"IP address is unable to access|blocked by network", "Reddit blocked this machine"),
         (r"Pullpush gave no answer(?: \((.*?)\))?", "the Reddit archive (Pullpush) did not answer"),
         (r"\b429\b|Too Many Requests", "the site said: too many requests"),
         (r"Requested format is not available", "no version of the video is big enough (1080p, Reddit 720p)"),
         (r"No streams read from", "YouTube gave no list of streams"),
         (r"no English captions yet", "the newest streams have no captions yet")]

NO_VIDEO = "the video could not be downloaded"
FETCH = {words for _, words in KNOWN[:-1]} | {NO_VIDEO}      # these happen before a clip exists

def reason(text):
    """The first known cause found in what a tool said, or None."""
    for pattern, words in KNOWN:
        m = re.search(pattern, str(text), re.I)
        if m: return words + (f": {m[1]}" if m.groups() and m[1] else "")

def crash(x):
    """Where a program of ours stopped, without a word of what it was working on: "could not be made (ValueError, look.py line 40)". x: the CalledProcessError, with stderr when it was captured."""
    said = getattr(x, "stderr", None) or ""; said = said.decode("utf-8", "replace") if isinstance(said, bytes) else str(said)
    if m := re.search(r"^Not rendered: ([a-z ,']{5,90})", said, re.M): return "not drawn: " + m[1].strip()
    at = [(re.split(r"[\\/]", f)[-1], n) for f, n in re.findall(r'File "([^"\n]+\.py)", line (\d+)', said) if not re.search(r"(?i)[\\/](site-packages|lib|python3?[\d.]*)[\\/]", f)]; kind = re.findall(r"^(?:\w+\.)*([A-Z]\w*(?:Error|Exception|Exit|Expired|Interrupt))\b", said, re.M)
    return f"could not be made ({kind[-1] if kind else type(x).__name__}" + (f", {at[-1][0]} line {at[-1][1]}" if at else f", code {x.returncode}" if getattr(x, "returncode", None) is not None else "") + ")"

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
