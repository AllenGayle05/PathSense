"""
PathSense — Phase 8/9 centrepiece: where does guidance instability actually
come from, and what can scheduling fix?

Motivation
----------
research/results/audio_scheduling.json establishes something the project's
earlier single-video experiment could not see: when the guidance command is
derived from GROUND-TRUTH hazard geometry, it is fairly stable (median run
1.2 s) and a naive "speak on every change" policy is already ~70% valid at the
native dashcam rate and ~100% once the sequence is stretched to a walking
pace. So the world does not change faster than speech can describe it.

The deployed system nevertheless produces near-continuous, mutually
interrupting speech. That means the churn is coming from the perception layer,
not from the world. This script measures that decomposition directly, and then
asks what a scheduler can and cannot repair.

Design
------
For every frame of every sequence we compute two guidance commands:
    truth command    from the ground-truth boxes
    system command   from the detector's boxes
The scheduler is driven by the SYSTEM command (that is all a deployed system
has), but an utterance is scored VALID only if it matches the TRUTH command
for the whole of its duration tau. That is the property that actually matters
to a user: the instruction still describes the real world when it finishes.
The project's earlier experiment scored utterances against the detector's own
output, which cannot detect a confidently-wrong instruction.

Stage 1 (--detect) runs inference once and caches detections.
Stage 2 (default) is pure analysis over that cache.

Usage:
  python research/experiments/command_churn.py --detect --model backend/models/best.pt --tag best_original
  python research/experiments/command_churn.py --tag best_original
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.utils.governor import SpeechGovernor          # noqa: E402
from backend.utils.urgency import guidance_baseline, guidance_urgency  # noqa: E402
from research.experiments.audio_scheduling import (        # noqa: E402
    DATASET, FR, IMG_SIZE, MIN_SEQ_LEN, FRAME_INTERVAL_S, POLL_MS,
    ALPHAS, FIXED_STABILISER_MS, load_sequences, poll_timeline,
    run_scheduler, summarise,
)

CACHE_DIR = Path(r"C:\DOW\PathSense_research\detection_cache")
RESULTS = REPO / "research" / "results"
CONF = 0.35     # the deployed detector confidence (backend/utils/detector.py)
IOU = 0.45
DILATIONS = [1, 2, 4, 8]


def frame_path(session: str, frame: int) -> Path | None:
    for split in ("train", "valid", "test"):
        hits = list((DATASET / split / "images").glob(f"{session}_frame_{frame:05d}_jpg.rf.*.jpg"))
        if hits:
            return hits[0]
    return None


def run_detection(model_path: str, tag: str) -> None:
    from ultralytics import YOLO

    seqs = load_sequences()
    model = YOLO(model_path)
    cache = {}
    for i, (session, seq) in enumerate(sorted(seqs.items()), 1):
        frames_out = []
        paths = []
        for frame, _gt in seq:
            p = frame_path(session, frame)
            paths.append(p)
        results = model.predict([str(p) for p in paths], conf=CONF, iou=IOU,
                                imgsz=640, verbose=False, stream=True)
        for (frame, _gt), r in zip(seq, results):
            boxes = []
            for b, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()):
                boxes.append({"box": [round(v, 2) for v in b], "confidence": round(c, 4)})
            frames_out.append({"frame": frame, "dets": boxes})
        cache[session] = frames_out
        print(f"  [{i}/{len(seqs)}] {session}: {len(frames_out)} frames")

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"{tag}.json"
    out.write_text(json.dumps({"model": model_path, "conf": CONF, "iou": IOU,
                               "sequences": cache}))
    print(f"Saved {out}")


def cmd_from(dets, rule: str) -> str:
    if not dets:
        return "path clear"
    if rule == "baseline":
        c, _ = guidance_baseline([dict(d) for d in dets], IMG_SIZE)
        return c
    c, _s, _u = guidance_urgency([dict(d) for d in dets], IMG_SIZE, IMG_SIZE, floor=0.35)
    return c


def score_against_truth(events, truth, tau_ms) -> dict:
    """Validity, correctness and waste, all judged against ground truth."""
    if not events:
        return {"pct_valid": 0.0, "pct_correct_at_onset": 0.0, "n_events": 0}
    def truth_at(t):
        best = truth[0][1]
        for ts, tc in truth:
            if ts > t:
                break
            best = tc
        return best

    valid = correct = 0
    for i, (t0, cmd, tau, _r) in enumerate(events):
        nxt = events[i + 1][0] if i + 1 < len(events) else float("inf")
        if truth_at(t0) == cmd:
            correct += 1
        if nxt - t0 < tau:
            continue                        # cut off by the next utterance
        ok = True
        for ts, tc in truth:
            if ts < t0:
                continue
            if ts > t0 + tau:
                break
            if tc != cmd:
                ok = False
                break
        if ok:
            valid += 1
    n = len(events)
    return {
        "pct_valid": round(100.0 * valid / n, 1),
        "pct_correct_at_onset": round(100.0 * correct / n, 1),
        "n_events": n,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--detect", action="store_true")
    ap.add_argument("--model", default="backend/models/best.pt")
    ap.add_argument("--tag", default="best_original")
    ap.add_argument("--sessions", default="", help="comma list to restrict analysis")
    args = ap.parse_args()

    if args.detect:
        run_detection(args.model, args.tag)
        return

    cache = json.load(open(CACHE_DIR / f"{args.tag}.json"))
    seqs = load_sequences()
    restrict = {s for s in args.sessions.split(",") if s} or None
    sessions = [s for s in sorted(seqs) if (restrict is None or s in restrict)]

    tau_data = json.load(open(REPO / "paper" / "data" / "tau_encoding.json"))
    taus = {e: tau_data["tau_by_encoding_file_ms"][e]["mean"] for e in ("sentence", "word", "tone")}

    out = {
        "meta": {
            "model": cache["model"], "tag": args.tag, "conf": cache["conf"],
            "sequences": len(sessions), "tau_ms": taus,
            "validity_definition": "an utterance is valid iff the command it "
                                   "carries equals the GROUND-TRUTH command for "
                                   "the whole interval [t, t+tau]",
            "driver": "scheduler is driven by DETECTOR commands; scoring is "
                      "against GROUND-TRUTH commands",
        },
        "churn": {}, "schedulers": {},
    }

    # ---- 1. churn decomposition -------------------------------------------
    for rule in ("baseline", "urgency"):
        gt_runs, det_runs, gt_ch, det_ch = [], [], [], []
        for s in sessions:
            seq = seqs[s]
            det_by_frame = {d["frame"]: d["dets"] for d in cache["sequences"][s]}
            gt_cmds, det_cmds = [], []
            for frame, gt_boxes in seq:
                gt_cmds.append(cmd_from([{"box": b, "confidence": 1.0} for b in gt_boxes], rule))
                det_cmds.append(cmd_from(det_by_frame.get(frame, []), rule))
            dur_s = len(seq) * FRAME_INTERVAL_S
            for cmds, runs, ch in ((gt_cmds, gt_runs, gt_ch), (det_cmds, det_runs, det_ch)):
                r = 1
                n_changes = 0
                for a, b in zip(cmds, cmds[1:]):
                    if a == b:
                        r += 1
                    else:
                        runs.append(r * FRAME_INTERVAL_S * 1000.0)
                        n_changes += 1
                        r = 1
                runs.append(r * FRAME_INTERVAL_S * 1000.0)
                ch.append(n_changes / dur_s)
        out["churn"][rule] = {
            "ground_truth_run_ms": summarise(gt_runs),
            "detector_run_ms": summarise(det_runs),
            "ground_truth_changes_per_s": summarise(gt_ch),
            "detector_changes_per_s": summarise(det_ch),
            "excess_change_factor": round(
                statistics.mean(det_ch) / statistics.mean(gt_ch), 2)
            if statistics.mean(gt_ch) > 0 else None,
        }

    # ---- 2. schedulers, driven by detector, scored against truth ----------
    for rule in ("baseline", "urgency"):
        for k in DILATIONS:
            for enc, tau in taus.items():
                policies = [("none", 0.0), ("fixed", 0.0)] + [("governor", a) for a in ALPHAS]
                for sched, alpha in policies:
                    name = sched if sched != "governor" else f"governor_a{alpha:.2f}"
                    key = f"{rule}|k{k}|{enc}|{name}"
                    pv, pc, ev = [], [], []
                    for s in sessions:
                        seq = seqs[s]
                        det_by_frame = {d["frame"]: d["dets"] for d in cache["sequences"][s]}
                        gt_cmds, det_cmds = [], []
                        for frame, gt_boxes in seq:
                            gt_cmds.append(cmd_from([{"box": b, "confidence": 1.0} for b in gt_boxes], rule))
                            det_cmds.append(cmd_from(det_by_frame.get(frame, []), rule))
                        truth = poll_timeline(gt_cmds, k)
                        driver = poll_timeline(det_cmds, k)
                        g = run_scheduler(driver, sched, tau, alpha)
                        sc = score_against_truth(g.events, truth, tau)
                        dur_s = (driver[-1][0] - driver[0][0]) / 1000.0 if driver else 0
                        pv.append(sc["pct_valid"])
                        pc.append(sc["pct_correct_at_onset"])
                        ev.append(sc["n_events"] / dur_s if dur_s else 0)
                    out["schedulers"][key] = {
                        "pct_valid_vs_truth": summarise(pv),
                        "pct_correct_at_onset": summarise(pc),
                        "events_per_second": summarise(ev),
                    }

    path = RESULTS / f"command_churn_{args.tag}.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"Saved {path}")
    for rule, c in out["churn"].items():
        print(f"\n[{rule}] GT changes/s = {c['ground_truth_changes_per_s']['mean']}  "
              f"detector changes/s = {c['detector_changes_per_s']['mean']}  "
              f"excess factor = {c['excess_change_factor']}x")
        print(f"    GT run   mean={c['ground_truth_run_ms']['mean']}ms median={c['ground_truth_run_ms']['median']}ms")
        print(f"    det run  mean={c['detector_run_ms']['mean']}ms median={c['detector_run_ms']['median']}ms")


if __name__ == "__main__":
    main()
