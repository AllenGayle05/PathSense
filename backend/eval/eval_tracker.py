"""Experiment: what tracking buys, measured on real video and real inference.

Everything in `eval_association.py` runs on simulated observations, because
scoring cross-visit re-identification needs ground-truth hazard positions that
do not exist for this project. This experiment does not: it runs the actual
detector over `backend/videos/sample_video.mp4` -- the same clip every runtime
number in the paper is measured on -- and reports what the tracker changes.

The claim under test is the one that connects the detector to the memory:

    without tracking, a hazard visible for N frames produces N observations;
    with tracking, it produces one.

That ratio is the duplicate-suppression factor at the perception layer, and it
matters for two reasons beyond tidiness. The evidence model in `evidence.py`
counts independent sightings, so feeding it N correlated frames of one pothole
would inflate belief by however long the user happened to look at it. And each
redundant observation is another chance for the association step to spawn a
duplicate record.

Reported alongside are the quantities needed to characterise the tracker
itself: track count, track lifetime, fragmentation, and the cost in wall-clock
time -- because a tracker that fixed the duplicate problem but broke the frame
budget would not be usable on the target hardware.
"""
import argparse
import json
import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathmemory.tracker import SortTracker
from pathmemory import taxonomy


def run(video_path, model_path, multi_class=False, conf=0.35, max_frames=None,
        min_track_len=4):
    from ultralytics import YOLO
    from utils.detector import DetectorStack

    model = YOLO(model_path)
    stack = DetectorStack(pothole_model=model)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise SystemExit("cannot open video: %s" % video_path)

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    tracker = SortTracker()

    frames = 0
    raw_detections = 0
    per_frame_counts = []
    det_ms = []
    trk_ms = []
    all_tracks = []
    by_type_raw = {}

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames += 1
        if max_frames and frames > max_frames:
            frames -= 1
            break

        t0 = time.perf_counter()
        # normalise_aspect is off here to match the uploaded-video path, which
        # keeps the full field of view of a fixed clip rather than cropping it.
        dets = stack.detect(frame, multi_class=multi_class, pothole_conf=conf,
                            normalise_aspect=False)
        t1 = time.perf_counter()
        tracker.update(dets, frames / fps)
        t2 = time.perf_counter()

        det_ms.append((t1 - t0) * 1000.0)
        trk_ms.append((t2 - t1) * 1000.0)

        raw_detections += len(dets)
        per_frame_counts.append(len(dets))
        for d in dets:
            by_type_raw[d["hazard_type"]] = by_type_raw.get(d["hazard_type"], 0) + 1

        for t in tracker.drain_finished():
            all_tracks.append(t.summary())

    for t in tracker.flush():
        all_tracks.append(t.summary())
    cap.release()

    memory_tracks = [t for t in all_tracks if t["track_len"] >= min_track_len]

    def stat(xs):
        if not xs:
            return {"n": 0}
        s = sorted(xs)
        return {
            "n": len(s),
            "mean": round(sum(s) / len(s), 2),
            "median": round(s[len(s) // 2], 2),
            "min": round(s[0], 2),
            "max": round(s[-1], 2),
        }

    lens = [t["track_len"] for t in all_tracks]
    by_type_tracks = {}
    for t in memory_tracks:
        by_type_tracks[t["hazard_type"]] = by_type_tracks.get(t["hazard_type"], 0) + 1

    return {
        "video": os.path.basename(video_path),
        "model": os.path.basename(model_path),
        "multi_class": multi_class,
        "resolution": [width, height],
        "fps": round(fps, 2),
        "frames_in_file": total,
        "frames_processed": frames,
        "detector_confidence": conf,

        "raw_detections": raw_detections,
        "raw_detections_per_frame": round(raw_detections / max(1, frames), 3),
        "raw_by_hazard_type": by_type_raw,

        "tracks_total": len(all_tracks),
        "tracks_admitted_to_memory": len(memory_tracks),
        "min_track_len_for_memory": min_track_len,
        "tracks_by_hazard_type": by_type_tracks,
        "track_length_frames": stat(lens),

        # The headline: how many raw detections one remembered observation
        # replaces.
        "observations_per_hazard_without_tracking": raw_detections,
        "observations_with_tracking": len(memory_tracks),
        "duplicate_suppression_factor": (
            round(raw_detections / len(memory_tracks), 2)
            if memory_tracks else None),
        "single_frame_detections_rejected": sum(
            1 for t in all_tracks if t["track_len"] < min_track_len),

        "detection_ms": stat(det_ms),
        "tracking_ms": stat(trk_ms),
        "tracking_overhead_pct": (
            round(100.0 * (sum(trk_ms) / max(1e-9, sum(det_ms))), 2)),
        "end_to_end_fps": round(
            1000.0 / max(1e-9, (sum(det_ms) + sum(trk_ms)) / max(1, frames)), 2),
    }


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", default=os.path.join(here, "videos",
                                                    "sample_video.mp4"))
    ap.add_argument("--model", default=os.path.join(here, "models", "best.pt"))
    ap.add_argument("--max-frames", type=int, default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    report = {
        "experiment": "tracking: duplicate suppression at the perception layer",
        "data": "REAL video and REAL inference. No simulation.",
        "runs": {},
    }

    print("single-class (pothole specialist only) ...")
    report["runs"]["pothole_only"] = run(args.video, args.model,
                                         multi_class=False,
                                         max_frames=args.max_frames)
    r = report["runs"]["pothole_only"]
    print("  raw detections %d over %d frames -> %d remembered observations "
          "(suppression %sx)"
          % (r["raw_detections"], r["frames_processed"],
             r["tracks_admitted_to_memory"], r["duplicate_suppression_factor"]))

    print("multi-class (pothole specialist + COCO) ...")
    try:
        report["runs"]["multi_class"] = run(args.video, args.model,
                                            multi_class=True,
                                            max_frames=args.max_frames)
        r = report["runs"]["multi_class"]
        print("  raw detections %d -> %d remembered observations "
              "(suppression %sx), types: %s"
              % (r["raw_detections"], r["tracks_admitted_to_memory"],
                 r["duplicate_suppression_factor"],
                 r["raw_by_hazard_type"]))
    except Exception as exc:
        report["runs"]["multi_class"] = {"error": str(exc)}
        print("  multi-class run unavailable: %s" % exc)

    p = report["runs"]["pothole_only"]
    report["summary"] = {
        "frames": p["frames_processed"],
        "raw_detections": p["raw_detections"],
        "remembered_observations": p["tracks_admitted_to_memory"],
        "duplicate_suppression_factor": p["duplicate_suppression_factor"],
        "single_frame_detections_rejected": p["single_frame_detections_rejected"],
        "detection_ms_mean": p["detection_ms"].get("mean"),
        "tracking_ms_mean": p["tracking_ms"].get("mean"),
        "tracking_overhead_pct": p["tracking_overhead_pct"],
        "end_to_end_fps": p["end_to_end_fps"],
    }
    print(json.dumps(report["summary"], indent=2))

    out = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "results", "tracker.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("written: %s" % out)


if __name__ == "__main__":
    main()
