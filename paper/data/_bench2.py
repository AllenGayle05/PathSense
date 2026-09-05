"""Measures (a) pyttsx3 TTS synthesis latency and (b) temporal stability of the
guidance command stream produced by the run recorded in per_frame_latency.csv."""
import time, json, statistics as st, os, csv, tempfile
import cv2, numpy as np
from ultralytics import YOLO

# (TTS moved to a separate guarded script)
tts = {"measured_separately": True}

# ---------- (b) guidance command stability ----------
model = YOLO("backend/models/best.pt")
cap = cv2.VideoCapture("backend/videos/sample_video.mp4")
seq = []
while True:
    ok, frame = cap.read()
    if not ok: break
    h, w = frame.shape[:2]
    r = model.predict(source=np.ascontiguousarray(frame), conf=0.35, iou=0.45,
                      imgsz=640, max_det=500, agnostic_nms=False, verbose=False)
    centers = []
    for res in r:
        if res.boxes is None: continue
        for b in res.boxes:
            x1,y1,x2,y2 = map(int, b.xyxy[0])
            x1,x2 = max(0,min(w-1,x1)), max(0,min(w-1,x2))
            y1,y2 = max(0,min(h-1,y1)), max(0,min(h-1,y2))
            if x2<=x1 or y2<=y1: continue
            centers.append({"cx":(x1+x2)/2.0,"conf":float(b.conf[0])})
    if centers:
        t1_, t2_, mid = w/3.0, 2*w/3.0, w/2.0
        L = [d for d in centers if d["cx"]<t1_]; R = [d for d in centers if d["cx"]>t2_]
        sel = sorted(centers, key=lambda d:(abs(d["cx"]-mid), -d["conf"]))[0]; cx = sel["cx"]
        g = "pothole ahead" if (L and R) else ("move right" if cx<t1_ else ("move left" if cx>t2_ else "pothole detected"))
    else:
        g = "path clear"
    seq.append(g)
cap.release()

switches = sum(1 for a,b in zip(seq, seq[1:]) if a != b)
runs, cur, n = [], seq[0], 1
for s in seq[1:]:
    if s == cur: n += 1
    else: runs.append((cur,n)); cur, n = s, 1
runs.append((cur,n))
run_lens = [n for _,n in runs]
fps_src = 25.0

stability = {
  "frames": len(seq),
  "command_switches": switches,
  "switch_rate_per_frame": round(switches/(len(seq)-1), 4),
  "switch_rate_per_second_at_25fps": round(switches/(len(seq)/fps_src), 2),
  "distinct_runs": len(runs),
  "run_length_frames": {"mean": round(st.mean(run_lens),2), "median": st.median(run_lens),
                        "min": min(run_lens), "max": max(run_lens)},
  "mean_run_duration_ms_at_25fps": round(st.mean(run_lens)/fps_src*1000, 1),
  "runs_shorter_than_250ms": int(sum(1 for n in run_lens if n/fps_src*1000 < 250)),
  "pct_runs_shorter_than_250ms": round(100*sum(1 for n in run_lens if n/fps_src*1000 < 250)/len(runs), 1),
}
out = {"tts": tts, "guidance_stability": stability}
with open("paper/data/audio_and_stability.json","w") as f: json.dump(out, f, indent=2)
with open("paper/data/guidance_sequence.csv","w",newline="") as f:
    wtr = csv.writer(f); wtr.writerow(["frame","guidance"])
    for i,g in enumerate(seq,1): wtr.writerow([i,g])
print(json.dumps(out, indent=2))
