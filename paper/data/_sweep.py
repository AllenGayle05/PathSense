"""Latency / detection-yield sweep over inference resolution, CPU only.
Same weights and thresholds as the deployed /detect endpoint."""
import cv2, json, time, statistics as st, numpy as np
from ultralytics import YOLO
model = YOLO("backend/models/best.pt")
rows=[]
for imgsz in [320, 416, 512, 640]:
    warm=np.zeros((720,1280,3),dtype=np.uint8)
    for _ in range(3):
        model.predict(source=warm, conf=0.35, iou=0.45, imgsz=imgsz, max_det=500, verbose=False)
    cap=cv2.VideoCapture("backend/videos/sample_video.mp4"); lat=[]; dets=0; fr=0
    while True:
        ok,f=cap.read()
        if not ok: break
        fr+=1
        t0=time.perf_counter()
        r=model.predict(source=np.ascontiguousarray(f), conf=0.35, iou=0.45,
                        imgsz=imgsz, max_det=500, agnostic_nms=False, verbose=False)
        lat.append((time.perf_counter()-t0)*1000.0)
        dets+=sum(0 if x.boxes is None else len(x.boxes) for x in r)
    cap.release()
    s=sorted(lat)
    rows.append({"imgsz":imgsz,"frames":fr,
                 "mean_ms":round(st.mean(lat),2),"median_ms":round(st.median(lat),2),
                 "p95_ms":round(s[int(0.95*len(s))-1],2),
                 "fps_every_frame":round(1000/st.mean(lat),2),
                 "fps_one_in_three":round(3000/st.mean(lat),2),
                 "total_detections":dets,
                 "mean_det_per_frame":round(dets/fr,3)})
    print(rows[-1], flush=True)
json.dump({"device":"CPU i7-12650HX","weights":"best.pt (YOLOv8n, 3.01M params)",
           "conf":0.35,"iou":0.45,"sweep":rows},
          open("paper/data/resolution_sweep.json","w"), indent=2)
