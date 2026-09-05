"""Real measurement of the PathSense /detect pipeline on this machine.
Replicates backend/app.py::detect_frame exactly (conf=0.35, iou=0.45, imgsz=640,
max_det=500, agnostic_nms=False) plus the thirds-based guidance rule."""
import cv2, json, time, statistics as st, numpy as np
from ultralytics import YOLO

VIDEO = "backend/videos/sample_video.mp4"
model = YOLO("backend/models/best.pt")

# warm-up (excluded from all reported statistics)
warm = np.zeros((720, 1280, 3), dtype=np.uint8)
for _ in range(5):
    model.predict(source=warm, conf=0.35, iou=0.45, imgsz=640, max_det=500,
                  agnostic_nms=False, verbose=False)

cap = cv2.VideoCapture(VIDEO)
e2e, pre, inf, post = [], [], [], []
per_frame_dets, all_conf, guid_counts = [], [], {}
frames = 0

while True:
    ok, frame = cap.read()
    if not ok:
        break
    frames += 1
    h, w = frame.shape[:2]
    t0 = time.perf_counter()
    results = model.predict(source=np.ascontiguousarray(frame), conf=0.35, iou=0.45,
                            imgsz=640, max_det=500, agnostic_nms=False, verbose=False)
    centers, n = [], 0
    for res in results:
        if res.boxes is None:
            continue
        for box in res.boxes:
            conf = float(box.conf[0])
            if "pothole" not in str(model.names.get(int(box.cls[0]), "")).lower():
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            x1, x2 = max(0, min(w-1, x1)), max(0, min(w-1, x2))
            y1, y2 = max(0, min(h-1, y1)), max(0, min(h-1, y2))
            if x2 <= x1 or y2 <= y1:
                continue
            n += 1
            all_conf.append(conf)
            centers.append({"cx": (x1+x2)/2.0, "conf": conf})
    # guidance rule, verbatim from app.py
    if centers:
        one_third, two_third, mid = w/3.0, 2.0*w/3.0, w/2.0
        left  = [d for d in centers if d["cx"] < one_third]
        right = [d for d in centers if d["cx"] > two_third]
        sel = sorted(centers, key=lambda d: (abs(d["cx"]-mid), -d["conf"]))[0]
        cx = sel["cx"]
        if left and right:      g = "pothole ahead"
        elif cx < one_third:    g = "move right"
        elif cx > two_third:    g = "move left"
        else:                   g = "pothole detected"
    else:
        g = "path clear"
    t1 = time.perf_counter()
    e2e.append((t1-t0)*1000.0)
    sp = results[0].speed
    pre.append(sp["preprocess"]); inf.append(sp["inference"]); post.append(sp["postprocess"])
    per_frame_dets.append(n)
    guid_counts[g] = guid_counts.get(g, 0) + 1
cap.release()

def stats(a):
    a = sorted(a)
    return {"mean": round(st.mean(a),2), "median": round(st.median(a),2),
            "std": round(st.pstdev(a),2), "p95": round(a[int(0.95*len(a))-1],2),
            "min": round(a[0],2), "max": round(a[-1],2)}

out = {
  "hardware": {"cpu":"Intel Core i7-12650HX (12th Gen)","logical_cores":20,
               "ram_gb":15.7,"device":"CPU (torch 2.9.1+cpu, CUDA unavailable)",
               "os":"Windows 11 (10.0.26200)"},
  "video": {"path":VIDEO,"resolution":"1280x720","source_fps":25.0,"frames_processed":frames},
  "inference_config": {"conf":0.35,"iou":0.45,"imgsz":640,"max_det":500,"agnostic_nms":False},
  "latency_ms": {"end_to_end_per_frame":stats(e2e),"preprocess":stats(pre),
                 "inference":stats(inf),"postprocess":stats(post)},
  "throughput_fps": {
      "every_frame": round(1000.0/st.mean(e2e), 2),
      "one_in_three_frame_skip_effective": round(3*1000.0/st.mean(e2e), 2)},
  "detections": {
      "total": int(sum(per_frame_dets)),
      "frames_with_detection": int(sum(1 for d in per_frame_dets if d>0)),
      "frames_without_detection": int(sum(1 for d in per_frame_dets if d==0)),
      "mean_per_frame": round(float(np.mean(per_frame_dets)),3),
      "max_in_a_frame": int(max(per_frame_dets)),
      "confidence": stats(all_conf) if all_conf else None},
  "guidance_distribution": guid_counts,
}
with open("paper/data/benchmark_results.json","w") as f:
    json.dump(out, f, indent=2)
with open("paper/data/per_frame_latency.csv","w") as f:
    f.write("frame,e2e_ms,preprocess_ms,inference_ms,postprocess_ms,n_detections\n")
    for i,(a,b,c,d,e) in enumerate(zip(e2e,pre,inf,post,per_frame_dets),1):
        f.write(f"{i},{a:.3f},{b:.3f},{c:.3f},{d:.3f},{e}\n")
print(json.dumps(out, indent=2))
