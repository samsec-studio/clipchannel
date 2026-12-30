"""Aesthetic audio DSP, for your OWN / CC / royalty-free library only.

process() applies the popular "slowed + reverb + sub-bass" treatment to a track with one FFmpeg pass:
  - asetrate = 44100 * rate (default 0.86): slows and pitches it down (the classic slowed sound)
  - aecho: a long cathedral-style tail
  - extrastereo: a little stereo width
  - a +6 dB shelf at 85 Hz: the sub-bass
  - loudnorm to -14 LUFS, so it sits where the mixer expects it

cues() turns a track's drop and the Act-2 beat times into a sound-effect cue list for tools/mixer.mix()
(a riser/whoosh leading into the drop, a sub-bass boom ON the drop, soft transition clicks on the Act-2
cuts). The mixer already ducks everything under the dialogue envelope, so voices stay clear; this only
decides what plays and when. Onsets come from tools/beat_map (numpy), so nothing new is installed.

Only run process() on music you have the right to use. Do NOT point it at assets/audio/harvested/
(other people's tracks): slowing a copyrighted song does not make it yours, and a platform can still
mute, claim or strike a video that uses it."""
import argparse, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "tools"))
import beat_map

OWN = ROOT / "assets/audio/trending"                            # "your own current tracks" (see tools/mixer.pick)
HARVESTED = ROOT / "assets/audio/harvested"                     # other people's work: never processed here


def chain(rate=0.86, reverb=0.34, sub_gain=6.0, sub_hz=85.0, width=1.6):
    """The FFmpeg -af filter string for the slowed + reverb + sub-bass look."""
    base = int(44100 * rate)
    return (
        f"asetrate=44100*{rate:.4f},aresample=44100,"           # slow + pitch down, then back to a normal rate
        f"aecho=0.8:0.9:60|140|420:0.5|{reverb:.2f}|{max(0.08, reverb * 0.5):.2f},"   # cathedral-ish tail
        f"extrastereo=m={width:.2f},"                           # gentle widening
        f"bass=g={sub_gain:.1f}:f={sub_hz:.0f}:w=0.7,"          # +sub_gain dB low shelf around sub_hz
        f"loudnorm=I=-14:TP=-1.5:LRA=11"                        # land at -14 LUFS
    ), base


def process(src, out, rate=0.86, reverb=0.34, sub_gain=6.0, sub_hz=85.0, width=1.6):
    """Write the treated track to <out> (mp3). Returns the path, or None on failure."""
    src, out = Path(src), Path(out)
    af, _ = chain(rate, reverb, sub_gain, sub_hz, width)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-af", af,
                        "-ar", "44100", "-b:a", "192k", str(out)], check=True, capture_output=True)
        return out
    except subprocess.CalledProcessError as x:
        print(f"DSP failed on {src.name}: {(x.stderr or b'').decode('utf-8', 'replace')[-200:]}")
        return None


def onsets(path):
    """{'drop': seconds, 'beats': [...], 'hits': [...], 'bpm': n} from the numpy beat_map (no scipy)."""
    b = beat_map.beats(path)
    drop = b.get("drop_time")
    if drop is None:
        drops = b.get("drops") or []
        drop = max(drops, key=lambda d: d.get("db", 0))["t"] if drops else None
    return {"drop": drop, "beats": b.get("beat_times", []), "hits": [t for t, _ in beat_map.hits(path)], "bpm": b.get("bpm")}


def cues(drop, act2_beats=(), *, riser_lead=1.0, click_level=-16.0, boom_level=-4.0, riser_level=-8.0, max_clicks=8):
    """Sound-effect cues (at, name, level) for tools/mixer.mix(), given the music drop and the Act-2 cut times.
    Uses only effects that exist in assets/audio/library.json. Every one is ducked under dialogue by the mixer."""
    out = []
    if drop is not None:
        out.append((round(max(0.0, drop - riser_lead), 3), "riser_1s", riser_level))   # riser_1s peaks 0.8s after its start
        out.append((round(drop, 3), "sub_drop", boom_level))                            # sub-bass impact on the drop
    for t in list(act2_beats)[:max_clicks]:
        out.append((round(float(t), 3), "glitch", click_level))                         # subtle transition click on an Act-2 cut
    return sorted(out)


def _library(yes):
    """Treat every track in assets/audio/trending/ (your own) in place-safe fashion, writing *_sr.mp3 beside it."""
    tracks = [p for p in sorted(OWN.glob("*")) if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg") and not p.stem.endswith("_sr")]
    if not tracks:
        print(f"No tracks in {OWN.relative_to(ROOT)} to process."); return 0
    for p in tracks:
        print(f"  {p.name}" + ("" if yes else "  (dry run)"))
        if yes:
            o = process(p, p.with_name(p.stem + "_sr.mp3"))
            if o:
                info = onsets(o)
                print(f"    -> {o.name}  drop={info['drop']}  bpm={info['bpm']}")
    print("Run again with --yes to write the treated copies." if not yes else "Done.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?", help="one track to treat; omit to walk assets/audio/trending/")
    ap.add_argument("--out", help="output path for a single track (default: <name>_sr.mp3)")
    ap.add_argument("--rate", type=float, default=0.86)
    ap.add_argument("--yes", action="store_true", help="actually write files when walking the library")
    a = ap.parse_args()
    if a.src:
        p = Path(a.src)
        if HARVESTED in p.resolve().parents:
            sys.exit("Refusing: that track is under assets/audio/harvested/ (other people's work). Use your own / CC / royalty-free library.")
        o = process(p, a.out or p.with_name(p.stem + "_sr.mp3"), a.rate)
        if not o:
            sys.exit(1)
        info = onsets(o)
        print(f"{o}  drop={info['drop']}  bpm={info['bpm']}  hits={len(info['hits'])}")
    else:
        sys.exit(_library(a.yes))
