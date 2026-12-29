"""Everything a render needs, listed and checked: music, effects, fonts, beat maps.
   python asset_vault.py          makes any missing beat map and writes temp/asset_index.json; exit 1 if something is missing
It is all in the repository, so a cloud machine has it as soon as the code is checked out; a second cache would only add time."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent; sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import beat_map
from common import EMOJI, FONT
AUDIO = ROOT / "assets/audio"; MUSIC = ("music_tension", "music", "trending"); KINDS = (".mp3", ".ogg", ".wav", ".m4a")

def length(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True)
    try: return round(float(r.stdout), 2)
    except ValueError: return 0

def build():
    lib = json.loads((AUDIO / "library.json").read_text(encoding="utf-8")); index = {"sounds": {}, "music": {}, "fonts": {}}; missing = []
    for name, L in lib.items():
        for o in L:
            if not (AUDIO / o["file"]).exists(): missing.append(o["file"])
            else: index["sounds"].setdefault(name, []).append(o["file"])
    for d in MUSIC:
        for f in sorted((AUDIO / d).glob("*")):
            if f.suffix not in KINDS: continue
            s = length(f)
            if not s: missing.append(f"{d}/{f.name} (cannot be read)"); continue
            b = beat_map.beats(f); index["music"][f"{d}/{f.name}"] = {"seconds": s, "bpm": b["bpm"]}
    for f in (FONT, EMOJI):
        if Path(f).exists(): index["fonts"][Path(f).name] = round(Path(f).stat().st_size / 1e6, 2)
        else: missing.append(str(f))
    return index, missing

if __name__ == "__main__":
    index, missing = build(); (ROOT / "temp").mkdir(exist_ok=True); (ROOT / "temp/asset_index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"assets: {sum(map(len, index['sounds'].values()))} sounds, {len(index['music'])} tracks, {len(index['fonts'])} fonts" + (f"; MISSING: {', '.join(missing)}" if missing else ", all present")); sys.exit(1 if missing else 0)
