"""Free, offline transcript with word times.
   python tools/transcribe.py source/video.mp4 [--model base|small|tiny] [--lang en]
Writes work/<name>.json (word times) and work/<name>.txt (easy to read)."""
import argparse, json, sys, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
import common; common.cpp_runtime()

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("--model", default="base"); ap.add_argument("--lang")
a = ap.parse_args()
LOCAL = ROOT / f"tools/models/whisper-{a.model}"      # already downloaded: works offline (GitHub Actions downloads it once and caches it)
t0 = time.time()
raw = common.pcm(a.video, ["-ac", "1", "-ar", "16000"]); sound = np.frombuffer(raw[:len(raw) // 4 * 4], np.float32)
heard, language, duration, out, lines, failed = (None, 0.0), a.lang, len(sound) / 16000, [], [], ""
def listen(**how):
    """Fills out and lines. how: what is different from the usual way."""
    global heard, language
    from faster_whisper import WhisperModel
    m = WhisperModel(str(LOCAL) if (LOCAL / "model.bin").exists() else a.model, download_root=str(ROOT / "tools/models/hub"), device="cpu", compute_type="int8", cpu_threads=4)
    heard = m.detect_language(sound, vad_filter=how.get("vad_filter", True))[:2] if len(sound) > 16000 else (None, 0.0)      # what is really spoken, also when --lang says what to write down
    segs, info = m.transcribe(sound, **{"language": a.lang, "word_timestamps": True, "vad_filter": True, "beam_size": 1, "condition_on_previous_text": False, **how}); language = info.language; out.clear(); lines.clear()
    for s in segs:
        out.append({"start": s.start, "end": s.end, "text": s.text.strip(),
                    "words": [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 2)} for w in s.words or []]})
        lines.append(f"[{s.start:8.2f} - {s.end:8.2f}] {s.text.strip()}")
        print(lines[-1], flush=True)
if len(sound) < 4800 or float(np.abs(np.nan_to_num(sound)).max()) < 1e-3: print("no sound, so no words")      # nothing to listen to: no track, silence, or under 0.3 s
else:
    sound = np.nan_to_num(sound)
    for how in ({}, {"vad_filter": False}):                                # once more without the filter that looks for voices, when the first way breaks
        try: listen(**how); failed = ""; break
        except Exception as x: failed = type(x).__name__; out.clear(); lines.clear(); heard = (None, 0.0); print(f"listening failed ({failed})", file=sys.stderr)      # noqa: BLE001 - the clip goes on without words
name = Path(a.video).stem
(ROOT / "work").mkdir(exist_ok=True)
(ROOT / f"work/{name}.json").write_text(json.dumps({"language": language, "duration": duration, "heard": [heard[0], round(float(heard[1]), 2)], "segments": out, **({"failed": True} if failed else {})}, ensure_ascii=False), encoding="utf-8")
(ROOT / f"work/{name}.txt").write_text("\n".join(lines), encoding="utf-8")
print(f"DONE {duration:.0f}s of video in {time.time()-t0:.0f}s, language {language}")
if failed: sys.exit(3)                                                      # common.hear goes on without words; where the words decide the cut, the scene is passed over
