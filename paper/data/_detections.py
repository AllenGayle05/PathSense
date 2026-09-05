"""Caches every detection the deployed configuration produces on the evaluation
clip, so that the guidance-rule, governor and encoding experiments all replay
from one identical perception pass rather than re-running the detector each time.

Inference settings are copied verbatim from backend/app.py::detect_frame
(conf=0.35, iou=0.45, imgsz=640, max_det=500, agnostic_nms=False).

Output: paper/data/detections_per_frame.json
"""
import json
import os
import sys

import cv2
import numpy as np
from ultralytics import YOLO

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

VIDEO = os.path.join(ROOT, "backend", "videos", "sample_video.mp4")
WEIGHTS = os.path.join(ROOT, "backend", "models", "best.pt")
OUT = os.path.join(HERE, "detections_per_frame.json")

model = YOLO(WEIGHTS)

warm = np.zeros((720, 1280, 3), dtype=np.uint8)
for _ in range(3):
    model.predict(source=warm, conf=0.35, iou=0.45, imgsz=640, max_det=500,
                  agnostic_nms=False, verbose=False)

cap = cv2.VideoCapture(VIDEO)
src_fps = cap.get(cv2.CAP_PROP_FPS)
frames = []
idx = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    idx += 1
    h, w = frame.shape[:2]
    res = model.predict(source=np.ascontiguousarray(frame), conf=0.35, iou=0.45,
                        imgsz=640, max_det=500, agnostic_nms=False, verbose=False)
    dets = []
    for r in res:
        if r.boxes is None:
            continue
        for b in r.boxes:
            if "pothole" not in str(model.names.get(int(b.cls[0]), "")).lower():
                continue
            x1, y1, x2, y2 = map(int, b.xyxy[0])
            x1, x2 = max(0, min(w - 1, x1)), max(0, min(w - 1, x2))
            y1, y2 = max(0, min(h - 1, y1)), max(0, min(h - 1, y2))
            if x2 <= x1 or y2 <= y1:
                continue
            dets.append({"box": [x1, y1, x2, y2], "confidence": round(float(b.conf[0]), 4)})
    frames.append({"frame": idx, "w": w, "h": h, "detections": dets})
cap.release()

out = {
    "video": os.path.relpath(VIDEO, ROOT).replace("\\", "/"),
    "weights": os.path.relpath(WEIGHTS, ROOT).replace("\\", "/"),
    "source_fps": src_fps,
    "n_frames": len(frames),
    "inference_config": {"conf": 0.35, "iou": 0.45, "imgsz": 640,
                         "max_det": 500, "agnostic_nms": False},
    "total_detections": sum(len(f["detections"]) for f in frames),
    "frames": frames,
}
with open(OUT, "w") as f:
    json.dump(out, f)
print("frames=%d  detections=%d  fps=%.2f" % (
    out["n_frames"], out["total_detections"], src_fps))
print("wrote", OUT)
