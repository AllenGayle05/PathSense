"""
PathSense — Move 1 (encounter-level recall) and Move 2 (IoU sweep).

Both are SUPPLEMENTARY analyses. The standard frame-level, IoU=0.50 metric is
computed unchanged and reported first; nothing here replaces it.

MOVE 1 — encounter-level recall
    Frame-level recall asks "was this pothole found in this frame?". A walking
    or driving user approaches a pothole over several frames, so the question
    that matters operationally is "was this pothole found at least once during
    its approach?". Ground-truth boxes are chained across consecutive frames of
    the same recording session into ENCOUNTER TRACKS, and a track counts as
    detected if any one of its frames produced a matching detection.

    The track-length distribution is reported alongside, because if ground-truth
    potholes only ever appear in one frame then encounter-level recall is
    arithmetically identical to frame-level recall and this analysis says
    nothing. That outcome is reported honestly rather than suppressed.

MOVE 2 — IoU sweep
    Recall and precision at IoU 0.50 / 0.30 / 0.10, at several confidence
    cutoffs. IoU 0.50 remains the headline; the lower thresholds are reported
    as application-oriented supplementary analysis only.

No training. No model modification. Existing result files are not touched.

Usage:
  PS_MODEL=<weights> PS_TAG=<name> python research/experiments/encounter_recall.py
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODEL = Path(os.environ.get("PS_MODEL", str(REPO / "backend" / "models" / "best.pt")))
TAG = os.environ.get("PS_TAG", "best")
IMAGES = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\images")
LABELS = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\labels")
OUT = REPO / "research" / "results" / f"encounter_recall_{TAG}.json"

BASE_CONF = 0.02
CONF_CUTOFFS = [0.35, 0.20, 0.15, 0.10]
IOU_MATCH_LEVELS = [0.50, 0.30, 0.10]
TRACK_LINK_IOU = 0.10      # chaining GT boxes across consecutive frames
FRAME_RE = re.compile(r"^(?P<session>.+)_frame_(?P<frame>\d+)_jpg\.rf\.[0-9a-f]+\.jpg$")


def load_gt(stem, w, h):
    p = LABELS / f"{stem}.txt"
    out = []
    t = p.read_text().strip() if p.exists() else ""
    for line in (t.splitlines() if t else []):
        f = line.split()
        if len(f) == 5:
            _, cx, cy, bw, bh = (float(v) for v in f)
        elif len(f) >= 7 and len(f) % 2 == 1:
            c = [float(v) for v in f[1:]]
            xs, ys = c[0::2], c[1::2]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            bw, bh = max(xs) - min(xs), max(ys) - min(ys)
        else:
            continue
        out.append([(cx - bw / 2) * w, (cy - bh / 2) * h,
                    (cx + bw / 2) * w, (cy + bh / 2) * h])
    return out


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def frame_level(per_image, cut, match_iou):
    """Standard per-frame matching. Returns recall, precision, counts."""
    tp = fp = matched = 0
    for d in per_image:
        gt, used = d["gt"], [False] * len(d["gt"])
        for box, conf in d["preds"]:
            if conf < cut:
                continue
            best, bi = 0.0, -1
            for i, g in enumerate(gt):
                if used[i]:
                    continue
                v = iou(box, g)
                if v > best:
                    best, bi = v, i
            if best >= match_iou:
                used[bi] = True
                tp += 1
            else:
                fp += 1
        matched += sum(used)
    total_gt = sum(len(d["gt"]) for d in per_image)
    return {
        "recall": round(matched / total_gt, 4) if total_gt else 0.0,
        "precision": round(tp / (tp + fp), 4) if (tp + fp) else 0.0,
        "true_positives": tp, "false_positives": fp,
        "gt_instances": total_gt,
        "false_positives_per_image": round(fp / len(per_image), 3),
    }


def build_gt_tracks(by_session):
    """Chain ground-truth boxes across consecutive frames into encounters."""
    tracks = []
    for session, frames in by_session.items():
        order = sorted(frames)
        open_tracks = []           # list of dict(last_frame, last_box, members)
        for fi in order:
            gt = frames[fi]["gt"]
            # Only tracks that existed BEFORE this frame are match candidates;
            # tracks opened by this frame's own boxes must not be matched to
            # another box of the same frame.
            n_candidates = len(open_tracks)
            claimed = [False] * n_candidates
            for gi, g in enumerate(gt):
                best, bt = 0.0, -1
                for ti in range(n_candidates):
                    t = open_tracks[ti]
                    if claimed[ti] or t["last_frame"] != fi - 1:
                        continue
                    v = iou(g, t["last_box"])
                    if v > best:
                        best, bt = v, ti
                if best >= TRACK_LINK_IOU:
                    t = open_tracks[bt]
                    claimed[bt] = True
                    t["last_frame"], t["last_box"] = fi, g
                    t["members"].append((fi, gi))
                else:
                    open_tracks.append({"session": session, "last_frame": fi,
                                        "last_box": g, "members": [(fi, gi)]})
            # A track that did not extend into this frame is finished. It must
            # be RETAINED, not discarded - dropping it here silently deleted
            # almost every encounter in an earlier version of this script.
            still_open = []
            for t in open_tracks:
                if t["last_frame"] >= fi - 1:
                    still_open.append(t)
                else:
                    tracks.append(t)
            open_tracks = still_open
        tracks.extend(open_tracks)
    return tracks


def encounter_level(by_session, tracks, cut, match_iou):
    """A track counts as detected if ANY of its frames yields a match."""
    detected = 0
    for t in tracks:
        hit = False
        for (fi, gi) in t["members"]:
            rec = by_session[t["session"]][fi]
            g = rec["gt"][gi]
            for box, conf in rec["preds"]:
                if conf >= cut and iou(box, g) >= match_iou:
                    hit = True
                    break
            if hit:
                break
        detected += 1 if hit else 0
    return {
        "encounters": len(tracks),
        "encounters_detected": detected,
        "encounter_recall": round(detected / len(tracks), 4) if tracks else 0.0,
    }


def main() -> None:
    from ultralytics import YOLO

    imgs = sorted(IMAGES.glob("*.jpg"))
    model = YOLO(str(MODEL))
    per_image, by_session = [], defaultdict(dict)
    CHUNK = 32
    for i in range(0, len(imgs), CHUNK):
        batch = imgs[i:i + CHUNK]
        for img, r in zip(batch, model.predict([str(p) for p in batch],
                                               conf=BASE_CONF, iou=0.45,
                                               imgsz=640, verbose=False,
                                               stream=True)):
            h, w = r.orig_shape
            m = FRAME_RE.match(img.name)
            rec = {"gt": load_gt(img.stem, w, h),
                   "preds": sorted(zip(r.boxes.xyxy.tolist(),
                                       r.boxes.conf.tolist()), key=lambda x: -x[1])}
            per_image.append(rec)
            # Encounter tracks are a statement about TIME, so the unit must be
            # the source frame. The split contains several augmented exports of
            # the same source frame (223 of 557 source frames in this split),
            # which survived pixel-level dedup because they are not identical.
            # Two exports of frame 47 are one time step, not two, so one
            # deterministic representative per (session, frame) is kept.
            if m:
                key = int(m.group("frame"))
                sess = by_session[m.group("session")]
                if key not in sess or img.name < sess[key]["_name"]:
                    rec["_name"] = img.name
                    sess[key] = rec

    tracks = build_gt_tracks(by_session)
    lens = Counter(len(t["members"]) for t in tracks)

    out = {
        "meta": {
            "model": str(MODEL), "tag": TAG,
            "evaluation_split": "dataset_clean_v2/test  (7 held-out drives, "
                                "recording-grouped)",
            "images": len(per_image),
            "gt_instances": sum(len(d["gt"]) for d in per_image),
            "sessions": len(by_session),
            "inference_conf_floor": BASE_CONF,
            "track_link_iou": TRACK_LINK_IOU,
            "note": "IoU 0.50 frame-level is the standard metric and is "
                    "reported unchanged; lower IoU and encounter-level are "
                    "supplementary application-oriented analyses",
        },
        "gt_encounter_tracks": {
            "unit": "unique source frame; duplicate augmented exports of the "
                    "same (session, frame) collapsed to one representative",
            "unique_source_frames": sum(len(v) for v in by_session.values()),
            "gt_instances_in_tracks": sum(len(t["members"]) for t in tracks),
            "n_tracks": len(tracks),
            "track_length_distribution": dict(sorted(lens.items())),
            "mean_track_length": round(
                sum(len(t["members"]) for t in tracks) / len(tracks), 3) if tracks else 0,
            "pct_single_frame_tracks": round(
                100.0 * lens.get(1, 0) / len(tracks), 1) if tracks else 0.0,
        },
        "frame_level": {}, "encounter_level": {},
    }

    for miou in IOU_MATCH_LEVELS:
        for cut in CONF_CUTOFFS:
            k = f"iou{miou:.2f}_conf{cut:.2f}"
            out["frame_level"][k] = frame_level(per_image, cut, miou)
            out["encounter_level"][k] = encounter_level(by_session, tracks, cut, miou)

    OUT.write_text(json.dumps(out, indent=2))

    g = out["gt_encounter_tracks"]
    print(f"model: {MODEL.name}   split: {out['meta']['evaluation_split']}")
    print(f"{out['meta']['images']} images, {out['meta']['gt_instances']} GT instances, "
          f"{out['meta']['sessions']} sessions")
    print(f"\nGT encounter tracks: {g['n_tracks']}  mean length {g['mean_track_length']} "
          f"frames  single-frame {g['pct_single_frame_tracks']}%")
    print(f"track length distribution: {g['track_length_distribution']}")

    print(f"\n{'IoU':>5s} {'conf':>5s} | {'frame recall':>12s} {'frame prec':>11s} "
          f"| {'enc recall':>11s} {'encounters':>11s}")
    print("-" * 74)
    for miou in IOU_MATCH_LEVELS:
        for cut in CONF_CUTOFFS:
            k = f"iou{miou:.2f}_conf{cut:.2f}"
            f_, e_ = out["frame_level"][k], out["encounter_level"][k]
            star = " *" if (miou == 0.50 and cut == 0.35) else ""
            print(f"{miou:5.2f} {cut:5.2f} | {f_['recall']:12.4f} {f_['precision']:11.4f} "
                  f"| {e_['encounter_recall']:11.4f} {e_['encounters']:11d}{star}")
    print("\n* = standard operating point (frame-level, IoU 0.50, conf 0.35)")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
