"""Ablation of the two-stage guidance stabiliser, replayed over the guidance
stream measured on backend/videos/sample_video.mp4 (375 frames @ 25 fps).
Sampling mirrors the client: setInterval(processFrame, 110) -> 110 ms cadence.
Constants are read from LiveWebcam.jsx: detectionHoldMs=900, missLimit=7,
speech is edge-triggered on change, 'path clear' latched once."""
import csv, json, statistics as st

SRC_FPS, CLIENT_MS, HOLD_MS, MISS_LIMIT, UTTER_MS = 25.0, 110, 900, 7, 1599.9

seq = [r["guidance"] for r in csv.DictReader(open("paper/data/guidance_sequence.csv"))]
# resample the 25 fps stream onto the client's 110 ms polling grid
grid = []
t = 0.0
while t < len(seq)/SRC_FPS*1000.0:
    grid.append((t, seq[min(len(seq)-1, int(t/1000.0*SRC_FPS))]))
    t += CLIENT_MS

def utterances(events, utter_ms=UTTER_MS):
    """Given (t_ms,label) speech events, how many complete before pre-emption?"""
    done = 0
    for i, (t0, _) in enumerate(events):
        nxt = events[i+1][0] if i+1 < len(events) else float("inf")
        if nxt - t0 >= utter_ms:
            done += 1
    return done

# --- A: raw, speak on every polled frame ---
A = [(t, g) for t, g in grid]

# --- B: + edge-triggered dedup (speak only on change; 'path clear' latched) ---
B, last, pc_spoken = [], None, False
for t, g in grid:
    if g == "path clear":
        if not pc_spoken:
            B.append((t, g)); last, pc_spoken = g, True
    elif g != last:
        B.append((t, g)); last, pc_spoken = g, False

# --- C: + detection hold (900 ms / 7 misses), then edge-triggered dedup ---
held, last_det_t, misses, stable = [], None, 0, "path clear"
for t, g in grid:
    if g != "path clear":
        last_det_t, misses, stable = t, 0, g
        held.append((t, g))
    else:
        misses += 1
        if last_det_t is not None and (t - last_det_t <= HOLD_MS or misses <= MISS_LIMIT):
            held.append((t, stable))          # hold last stable command
        else:
            held.append((t, "path clear"))
C, last, pc_spoken = [], None, False
for t, g in held:
    if g == "path clear":
        if not pc_spoken:
            C.append((t, g)); last, pc_spoken = g, True
    elif g != last:
        C.append((t, g)); last, pc_spoken = g, False

dur_s = len(seq)/SRC_FPS
rows = []
for name, ev in [("No stabiliser (speak every polled frame)", A),
                 ("+ edge-triggered de-duplication", B),
                 ("+ detection hold (900 ms / 7 misses)", C)]:
    gaps = [ev[i+1][0]-ev[i][0] for i in range(len(ev)-1)]
    comp = utterances(ev)
    rows.append({
        "configuration": name,
        "speech_events": len(ev),
        "events_per_second": round(len(ev)/dur_s, 2),
        "mean_gap_ms": round(st.mean(gaps),1) if gaps else None,
        "median_gap_ms": round(st.median(gaps),1) if gaps else None,
        "utterances_completed": comp,
        "pct_completed": round(100*comp/len(ev),1) if ev else 0.0,
    })

out = {"replay": {"video":"sample_video.mp4","frames":len(seq),"duration_s":round(dur_s,2),
                  "client_poll_ms":CLIENT_MS,"polled_frames":len(grid),
                  "measured_utterance_ms":UTTER_MS},
       "ablation": rows}
json.dump(out, open("paper/data/ablation_results.json","w"), indent=2)
print(json.dumps(out, indent=2))
