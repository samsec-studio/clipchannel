"""The signature of each account: config/brand_signatures.json (user, 2026-12-31). Its sound is 0.3 s long and made here by FFmpeg alone, so nobody else owns it: a falling "bwomp" at the start
of every Doomroast video, a blade ringing on the drop of a Lumacue edit, two soft notes on the drop of a NEARR one. It is quiet: it is recognized, it does not cover the first word or the song.
   python tools/signatures.py --check     does everything the renderers use still match the file?
   python tools/signatures.py --sounds    writes the three sounds to work/, to listen to them"""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
FILE, LONG = ROOT / "config/brand_signatures.json", .3
END = ",alimiter=limit=0.89:level=false,afade=t=in:d=0.003,afade=t=out:st=0.22:d=0.08"
MADE = {      # an octave above the low part, so that a phone speaker plays it too
    "bwomp": "aevalsrc='0.62*sin(2*PI*(52*t+7*(1-exp(-13*t))))*exp(-5*t)+0.30*sin(2*PI*(208*t+28*(1-exp(-13*t))))*exp(-8*t)':d=0.3:s=48000",
    "blade": "aevalsrc='0.30*sin(2*PI*1865*t)*exp(-8*t)+0.24*sin(2*PI*2794*t)*exp(-10*t)+0.16*sin(2*PI*4710*t)*exp(-14*t)+0.35*sin(2*PI*58*t)*exp(-9*t)':d=0.3:s=48000",
    "two_notes": "aevalsrc='0.42*sin(2*PI*659.3*t)*exp(-10*t)+0.10*sin(2*PI*1318.5*t)*exp(-16*t)+gte(t,0.11)*(0.42*sin(2*PI*987.8*(t-0.11))*exp(-9*(t-0.11))+0.08*sin(2*PI*1975.5*(t-0.11))*exp(-15*(t-0.11)))':d=0.3:s=48000"}

def load(): return json.loads(FILE.read_text(encoding="utf-8"))
def sound(name):
    """The sound as a WAV file on this machine."""
    f = ROOT / f"work/signature_{name}.wav"
    if not f.exists(): f.parent.mkdir(exist_ok=True); t = f.with_name(f"{f.stem}_{__import__('os').getpid()}.wav"); subprocess.run(["ffmpeg", "-y", "-v", "error", "-filter_complex", MADE[name] + END + ",aformat=channel_layouts=stereo[o]", "-map", "[o]", "-ar", "48000", "-c:a", "pcm_s16le", str(t)], check=True, capture_output=True); t.replace(f)
    return f

def cue(channel, drop=None, less=0):
    """[(seconds, sound, level)] for the mixer: at the start, or on the drop of an edit that has one. Nothing for a video of none of the three accounts."""
    q = (load().get(channel) or {}).get("sound") if channel else None
    if not q: return []
    return [(float(drop) if q["at"] == "drop" and drop is not None else 0.0, {"file": str(sound(q["name"])), "hit": 0.0, "length": LONG}, q["db"] - less)]

def badge(channel, sid):
    """The name of the series as a small line under the handle, only where the file allows it (Doomroast). No number: that is given when the clip is posted."""
    import series
    return series.name(channel, sid) if (load().get(channel) or {}).get("letters", {}).get("badge") else ""

def drift():
    """What the renderers use and the file does not say, or the other way round."""
    import branding, caps, common, kdrama, onscreen
    S = load(); C = branding.channels(); out = []; same = lambda what, a, b: a == b or out.append(f"{what}: the file says {a!r}, the engine uses {b!r}")
    same("colour", S["colour"]["filter"], common.POP); same("sharpening", S["colour"]["sharpen"], common.CAS)
    for c, q in S.items():
        if not c.startswith("channel_"): continue
        same(f"{c} colour", q["colour"], "POP"); same(f"{c} handle", q["handle"], C[c]["handle"]); same(f"{c} wordmark", q["wordmark"], C[c]["wordmark"]); same(f"{c} font", q["letters"]["font"], common.FONT_NAME)
        if "caption_y" in q["letters"]: same(f"{c} captions", q["letters"]["caption_y"], caps.CAPTION_Y)
        if "title_y" in q["letters"]: same(f"{c} title", q["letters"]["title_y"], kdrama.TITLE_Y)
        if "accent" in q["letters"]: same(f"{c} spoken word", q["letters"]["accent"], onscreen.ACCENT.get(c))
        if "handle_y" in q["letters"]: same(f"{c} name", q["letters"]["handle_y"], onscreen.HANDLE_Y)
        for k, v in q.get("stream", {}).items(): same(f"{c} stream {k}", v, onscreen.STREAM.get(k))
        for k, v in q.get("wide", {}).items(): same(f"{c} wide {k}", v, onscreen.BOXED.get(k))
        if q["sound"]["name"] not in MADE or q["sound"]["at"] not in ("intro", "drop"): out.append(f"{c}: its sound is unknown")
    return out

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--sounds" in sys.argv: [print(sound(n)) for n in MADE]
    elif "--check" in sys.argv: bad = drift(); print("\n".join(bad) or "the signatures are as they were locked"); sys.exit(bool(bad))
    else: sys.exit(__doc__)
