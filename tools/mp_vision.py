"""Loads MediaPipe with what is already on this PC (it was installed without its large extras)."""
import importlib, importlib.util, os, sys, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("GLOG_minloglevel", "2")
import common; common.cpp_runtime()
if importlib.util.find_spec("certifi") is None:
    sys.modules["certifi"] = importlib.import_module("pip._vendor.certifi")
if importlib.util.find_spec("matplotlib") is None:                        # only used for drawing charts
    sys.modules["matplotlib"] = types.ModuleType("matplotlib"); sys.modules["matplotlib.pyplot"] = sys.modules["matplotlib"].pyplot = types.ModuleType("matplotlib.pyplot")
if importlib.util.find_spec("sounddevice") is None: sys.modules["sounddevice"] = types.ModuleType("sounddevice")    # microphones
import mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions

def _model(n): return BaseOptions(model_asset_buffer=(ROOT / "tools/models" / n).read_bytes())
def face_landmarker(video=False, faces=1):
    return vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=_model("face_landmarker.task"), num_faces=faces,
        running_mode=vision.RunningMode.VIDEO if video else vision.RunningMode.IMAGE, output_face_blendshapes=True))
def segmenter(): return vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(base_options=_model("selfie_segmenter.tflite"), output_confidence_masks=True, output_category_mask=False))
def image(rgb): return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
