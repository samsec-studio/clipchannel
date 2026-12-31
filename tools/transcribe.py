"""Free, offline transcript with word times.
   python tools/transcribe.py source/video.mp4 [--model base|small|tiny] [--lang en]
Writes work/<name>.json (word times) and work/<name>.txt (easy to read)."""
import argparse, json, subprocess, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
import common; common.cpp_runtime()
from faster_whisper import WhisperModel

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("--model", default="base"); ap.add_argument("--lang")
a = ap.parse_args()
LOCAL = ROOT / f"tools/models/whisper-{a.model}"      # already downloaded: works offline (GitHub Actions downloads it once and caches it)
t0 = time.time()
m = WhisperModel(str(LOCAL) if (LOCAL / "model.bin").exists() else a.model, download_root=str(ROOT / "tools/models/hub"), device="cpu", compute_type="int8", cpu_threads=4)
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout
sound = np.frombuffer(raw, np.float32)
heard = m.detect_language(sound, vad_filter=True)[:2] if len(sound) > 16000 else (None, 0.0)      # what is really spoken, also when --lang says what to write down
segs, info = m.transcribe(sound, language=a.lang, word_timestamps=True, vad_filter=True, beam_size=1,
                          condition_on_previous_text=False)
out, lines = [], []
for s in segs:
    out.append({"start": s.start, "end": s.end, "text": s.text.strip(),
                "words": [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 2)} for w in s.words]})
    lines.append(f"[{s.start:8.2f} - {s.end:8.2f}] {s.text.strip()}")
    print(lines[-1], flush=True)
name = Path(a.video).stem
(ROOT / "work").mkdir(exist_ok=True)
(ROOT / f"work/{name}.json").write_text(json.dumps({"language": info.language, "duration": info.duration, "heard": [heard[0], round(float(heard[1]), 2)], "segments": out}, ensure_ascii=False), encoding="utf-8")
(ROOT / f"work/{name}.txt").write_text("\n".join(lines), encoding="utf-8")
print(f"DONE {info.duration:.0f}s of video in {time.time()-t0:.0f}s, language {info.language}")
