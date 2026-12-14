"""
PathSense — what recall is actually achievable, and at what cost?

The deployed system runs the pothole detector at confidence 0.35, which is
roughly the max-F1 operating point. Max-F1 is the right choice when a false
positive and a false negative cost the same. **In a hazard warning system for a
walking user they do not.** A missed pothole can mean stepping into it; a false
warning is an unnecessary sound. The operating point should therefore be chosen
from the application's cost asymmetry, not from F1.

This script runs inference ONCE at a very low threshold and then sweeps the
score cutoff offline, so the full recall/precision trade-off is measured rather
than assumed. It answers a concrete question: if we accept more false alarms,
how many more real potholes do we catch?

Matching is greedy by IoU >= 0.5 against ground-truth boxes, per image.

CPU only, no training. Usage:  python research/experiments/recall_threshold.py
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
import os
MODEL = Path(os.environ.get("PS_MODEL", str(REPO / "backend" / "models" / "best.pt")))
IMAGES = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\images")
LABELS = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\labels")
OUT = REPO / "research" / "results" / ("recall_threshold_%s.json" % os.environ.get("PS_TAG","best"))
BASE_CONF = 0.02          # inference floor; cutoffs are applied afterwards
IOU_MATCH = 0.5
CUTOFFS = [0.02, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50, 0.60]


def load_gt(stem: str, w: int, h: int):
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


def main() -> None:
    from ultralytics import YOLO

    imgs = sorted(IMAGES.glob("*.jpg"))
    model = YOLO(str(MODEL))
    # Chunked: handing Ultralytics the whole list at once exhausts a 6 GB GPU
    # at this low a confidence floor, because every image keeps many boxes.
    per_image = []
    CHUNK = 32
    for i in range(0, len(imgs), CHUNK):
        batch = imgs[i:i + CHUNK]
        for img, r in zip(batch, model.predict([str(p) for p in batch],
                                               conf=BASE_CONF, iou=0.45,
                                               imgsz=640, verbose=False,
                                               stream=True)):
            h, w = r.orig_shape
            preds = sorted(zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist()),
                           key=lambda x: -x[1])
            per_image.append({"gt": load_gt(img.stem, w, h), "preds": preds})

    total_gt = sum(len(d["gt"]) for d in per_image)
    rows = []
    for cut in CUTOFFS:
        tp = fp = 0
        matched_total = 0
        for d in per_image:
            gt = d["gt"]
            used = [False] * len(gt)
            for box, conf in d["preds"]:
                if conf < cut:
                    continue
                best, best_i = 0.0, -1
                for i, g in enumerate(gt):
                    if used[i]:
                        continue
                    v = iou(box, g)
                    if v > best:
                        best, best_i = v, i
                if best >= IOU_MATCH:
                    used[best_i] = True
                    tp += 1
                else:
                    fp += 1
            matched_total += sum(used)
        recall = matched_total / total_gt if total_gt else 0.0
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        rows.append({"conf": cut, "recall": round(recall, 4),
                     "precision": round(precision, 4), "f1": round(f1, 4),
                     "true_positives": tp, "false_positives": fp,
                     "false_alarms_per_image": round(fp / len(per_image), 3)})

    out = {
        "meta": {"model": str(MODEL), "images": len(per_image),
                 "ground_truth_instances": total_gt,
                 "test_split": "dataset_clean_v2/test (7 unseen drives)",
                 "iou_match": IOU_MATCH, "inference_conf_floor": BASE_CONF,
                 "note": "single inference pass; cutoffs applied offline"},
        "sweep": rows,
    }
    OUT.write_text(json.dumps(out, indent=2))

    print(f"{len(per_image)} images, {total_gt} ground-truth potholes "
          f"(unseen drives)\n")
    print(f"{'conf':>6s} {'recall':>8s} {'precision':>10s} {'F1':>7s} "
          f"{'false alarms/image':>19s}")
    for r in rows:
        mark = "  <-- deployed" if abs(r["conf"] - 0.35) < 1e-9 else ""
        print(f"{r['conf']:6.2f} {r['recall']:8.4f} {r['precision']:10.4f} "
              f"{r['f1']:7.4f} {r['false_alarms_per_image']:19.2f}{mark}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
