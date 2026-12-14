"""
PathSense — isolating perception jitter from real world change.

Why this script exists
----------------------
research/results/command_churn_best_original.json measures guidance-command
churn on dataset sequences sampled at 0.6 s. At that spacing the detector
appears no less stable than ground truth. That is a property of the sampling
interval, not of the detector: any flicker faster than 0.6 s is invisible.
The deployed system runs the detector at ~19 FPS (52 ms/frame), where such
flicker is exactly what the user hears.

Ground-truth labels do not exist for the deployed sample video, so validity
cannot be scored there. But jitter can be isolated without labels, using a
physical argument: between two frames 40 ms apart, a pothole's real position
relative to a walking or driving camera cannot change enough to legitimately
flip the guidance command and then flip it back. So:

  reversal  A -> B -> A within `window` frames is counted as jitter, because
            a genuine world change does not undo itself that fast.

We also report how the observed command-change rate varies with the sampling
interval. If churn is genuinely driven by the world, sub-sampling should
scale the observed rate roughly linearly with the time step. If it is driven
by high-frequency flicker, the change rate per second collapses as soon as
the sampling interval exceeds the flicker period.

Usage:  python research/experiments/jitter.py
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

import cv2

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.utils.urgency import guidance_baseline, guidance_urgency  # noqa: E402

VIDEO = REPO / "backend" / "videos" / "sample_video.mp4"
MODEL = REPO / "backend" / "models" / "best.pt"
OUT = REPO / "research" / "results" / "jitter.json"
CONF, IOU = 0.35, 0.45
REVERSAL_WINDOWS = [2, 3, 5, 10]


def cmd_from(dets, rule, w, h):
    if not dets:
        return "path clear"
    if rule == "baseline":
        c, _ = guidance_baseline([dict(d) for d in dets], w)
        return c
    c, _s, _u = guidance_urgency([dict(d) for d in dets], w, h, floor=0.35)
    return c


def main() -> None:
    from ultralytics import YOLO

    cap = cv2.VideoCapture(str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    h, w = frames[0].shape[:2]
    dt_ms = 1000.0 / fps
    print(f"{VIDEO.name}: {len(frames)} frames @ {fps} fps ({w}x{h}), "
          f"frame interval {dt_ms:.1f} ms")

    model = YOLO(str(MODEL))
    per_frame = []
    for r in model.predict(frames, conf=CONF, iou=IOU, imgsz=640,
                           verbose=False, stream=True):
        per_frame.append([{"box": b, "confidence": c}
                          for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist())])

    out = {
        "meta": {
            "video": str(VIDEO), "frames": len(frames), "fps": fps,
            "resolution": [w, h], "model": str(MODEL), "conf": CONF,
            "frame_interval_ms": round(dt_ms, 2),
            "jitter_definition": "a command reversal A->B->A completed within "
                                 "`window` frames; the world cannot undo a real "
                                 "change that fast, so such reversals are "
                                 "attributed to perception",
        },
        "rules": {},
    }

    for rule in ("baseline", "urgency"):
        cmds = [cmd_from(d, rule, w, h) for d in per_frame]
        changes = sum(1 for a, b in zip(cmds, cmds[1:]) if a != b)
        dur_s = len(cmds) / fps

        # run lengths
        runs, r = [], 1
        for a, b in zip(cmds, cmds[1:]):
            if a == b:
                r += 1
            else:
                runs.append(r * dt_ms)
                r = 1
        runs.append(r * dt_ms)

        # reversals within a window
        reversals = {}
        for wnd in REVERSAL_WINDOWS:
            n = 0
            for i in range(len(cmds)):
                for j in range(i + 2, min(i + wnd + 1, len(cmds))):
                    if cmds[i] == cmds[j] and any(cmds[m] != cmds[i] for m in range(i + 1, j)):
                        n += 1
                        break
            reversals[f"within_{wnd}_frames"] = {
                "count": n,
                "per_second": round(n / dur_s, 2),
                "window_ms": round(wnd * dt_ms, 1),
            }

        # change rate as a function of sampling interval
        sub = {}
        for step in (1, 2, 3, 5, 8, 15, 25):
            s = cmds[::step]
            ch = sum(1 for a, b in zip(s, s[1:]) if a != b)
            sub[f"every_{step}_frames"] = {
                "interval_ms": round(step * dt_ms, 1),
                "changes": ch,
                "changes_per_second": round(ch / dur_s, 2),
            }

        out["rules"][rule] = {
            "duration_s": round(dur_s, 2),
            "command_changes": changes,
            "changes_per_second": round(changes / dur_s, 2),
            "run_length_ms": {
                "mean": round(statistics.mean(runs), 1),
                "median": round(statistics.median(runs), 1),
                "min": round(min(runs), 1), "max": round(max(runs), 1),
                "n": len(runs),
            },
            "reversals": reversals,
            "change_rate_vs_sampling": sub,
            "command_distribution": {c: cmds.count(c) for c in sorted(set(cmds))},
        }
        print(f"\n[{rule}] {changes} command changes in {dur_s:.1f}s "
              f"= {changes/dur_s:.2f}/s;  run median {statistics.median(runs):.0f} ms")
        for k, v in reversals.items():
            print(f"    reversals {k:20s} ({v['window_ms']:6.0f} ms): {v['count']:4d} "
                  f"= {v['per_second']}/s")
        print("    change rate vs sampling interval:")
        for k, v in sub.items():
            print(f"      {v['interval_ms']:7.1f} ms -> {v['changes_per_second']:6.2f} changes/s")

    OUT.write_text(json.dumps(out, indent=2))
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
