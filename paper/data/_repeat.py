"""Repeatability check at imgsz=640: three independent passes, cold-warmed each time."""
import cv2, time, statistics as st, numpy as np, json
from ultralytics import YOLO
model = YOLO("backend/models/best.pt")
runs=[]
for trial in range(3):
    warm=np.zeros((720,1280,3),dtype=np.uint8)
    for _ in range(5):
        model.predict(source=warm, conf=0.35, iou=0.45, imgsz=640, max_det=500, verbose=False)
    cap=cv2.VideoCapture("backend/videos/sample_video.mp4"); lat=[]; infr=[]
    while True:
        ok,f=cap.read()
        if not ok: break
        t0=time.perf_counter()
        r=model.predict(source=np.ascontiguousarray(f), conf=0.35, iou=0.45,
                        imgsz=640, max_det=500, agnostic_nms=False, verbose=False)
        lat.append((time.perf_counter()-t0)*1000.0); infr.append(r[0].speed["inference"])
    cap.release()
    runs.append({"trial":trial+1,"e2e_mean_ms":round(st.mean(lat),2),
                 "e2e_median_ms":round(st.median(lat),2),
                 "inference_mean_ms":round(st.mean(infr),2)})
    print(runs[-1], flush=True)
m=[r["e2e_mean_ms"] for r in runs]
summary={"trials":runs,"across_trial_mean_ms":round(st.mean(m),2),
         "across_trial_std_ms":round(st.pstdev(m),2),
         "min_ms":round(min(m),2),"max_ms":round(max(m),2)}
print("SUMMARY:", summary)
json.dump(summary, open("paper/data/repeatability_640.json","w"), indent=2)
