"""
PathSense — Phase D: grouped K-fold cross-validation with the drive as the
grouping unit.

Why grouped CV rather than one split
------------------------------------
There are only 45 independent recording drives. A single 31/7/7 split puts just
7 drives in test, so the reported number depends heavily on which 7 roads
happened to land there. Grouped K-fold rotates every drive through the test
position exactly once, which turns "the score on one arbitrary set of roads"
into a mean and a spread over all of them.

Why not leave-one-drive-out
---------------------------
LODO would require 45 training runs. At the measured ~1.5-2 h per run on this
hardware that is 70-90 hours, which is computationally excessive for the value
it adds over K-fold. K=5 is used instead and the trade-off is documented rather
than hidden.

Design, fixed before any run
----------------------------
* 45 drives are partitioned into K folds, balanced jointly on image count and
  annotation count by a seeded search. Balance is computed from the data alone;
  no model is involved, so no fold is chosen because it scores well.
  Note that the number of DRIVES per fold still varies widely (3 to 17 for K=5)
  because drive sizes are extremely skewed - two folds are dominated by a few
  very large drives while another contains many small ones. Per-fold results are
  reported individually so this is visible rather than hidden in the mean.
* For fold k: the fold's drives are TEST. The remaining drives are split into
  train and an inner VALIDATION set (also whole drives), so early stopping and
  checkpoint selection never see the fold's test data.
* The epoch budget is fixed once for all folds from the validation behaviour of
  the main Phase B runs. It is NOT tuned per fold.
* Test drives of a fold are never used for anything except the final score of
  that fold.

Usage:
  python research/training/cross_validate.py --plan          # print folds only
  python research/training/cross_validate.py --run --folds 5 --epochs 60
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
SRC = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
CV_ROOT = Path(r"C:\DOW\PathSense_research\cv")
RESULTS = REPO / "research" / "results"
PY_TRAIN = REPO / ".venv-train" / "Scripts" / "python.exe"
DRIVE_GAP_S = 600
SEED = 20260905
FRAME_RE = re.compile(r"^(?P<session>.+)_frame_\d+_jpg\.rf\.[0-9a-f]+\.jpg$")


def parse_ts(s: str):
    m = re.match(r"^(\d{14})_\d+$", s)
    if m:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    m = re.match(r"^signal-(\d{4})-(\d{2})-(\d{2})-(\d{6})", s)
    if m:
        return datetime.strptime("".join(m.groups()), "%Y%m%d%H%M%S")
    return None


def n_inst(p: Path) -> int:
    t = p.read_text().strip()
    return len([l for l in t.splitlines() if l.strip()]) if t else 0


def inventory():
    """All images with their drive id (exact-duplicate deduped as elsewhere)."""
    import hashlib
    from PIL import Image

    items, seen = [], set()
    for split in ("train", "valid", "test"):
        for img in sorted((SRC / split / "images").glob("*.jpg")):
            with Image.open(img) as im:
                im.load()
                md5 = hashlib.md5(np.asarray(im.convert("RGB")).tobytes()).hexdigest()
            if md5 in seen:
                continue
            seen.add(md5)
            lbl = SRC / split / "labels" / f"{img.stem}.txt"
            items.append({"img": img, "lbl": lbl,
                          "session": FRAME_RE.match(img.name).group("session"),
                          "inst": n_inst(lbl)})
    sessions = sorted({i["session"] for i in items},
                      key=lambda s: (parse_ts(s) or datetime.min, s))
    drive_of, d = {}, 0
    for i, s in enumerate(sessions):
        if i > 0:
            a, b = parse_ts(sessions[i - 1]), parse_ts(s)
            if ((b - a).total_seconds() if (a and b) else 1e9) > DRIVE_GAP_S:
                d += 1
        drive_of[s] = d
    for it in items:
        it["drive"] = drive_of[it["session"]]
    return items, d + 1


def make_folds(items, n_drives, k):
    """Partition drives into k folds balanced on BOTH image and annotation count.

    Balancing on images alone produced folds whose annotation counts ranged from
    522 to 3040, so some folds would have scored mAP on very few positives and
    contributed mostly noise to the mean. Drives differ enormously in pothole
    density, so both quantities have to be balanced.
    """
    by_drive = defaultdict(list)
    for it in items:
        by_drive[it["drive"]].append(it)
    sizes = {dr: len(v) for dr, v in by_drive.items()}
    insts = {dr: sum(i["inst"] for i in v) for dr, v in by_drive.items()}
    T_img, T_ins = sum(sizes.values()), sum(insts.values())

    # Seeded search: assign drives largest-annotation-first to whichever fold is
    # furthest below quota on the currently more-violated quantity, then keep the
    # best of many restarts by worst relative deviation across both.
    rng = np.random.default_rng(SEED)
    best, best_score = None, float("inf")
    drives = sorted(sizes)
    for restart in range(4000):
        order = (sorted(drives, key=lambda d: -insts[d]) if restart == 0
                 else [int(d) for d in rng.permutation(drives)])
        folds = [[] for _ in range(k)]
        li = [0] * k
        ln = [0] * k
        for dr in order:
            cost = [max((li[j] + sizes[dr]) / T_img - 1.0 / k,
                        (ln[j] + insts[dr]) / T_ins - 1.0 / k) for j in range(k)]
            j = int(np.argmin(cost))
            folds[j].append(dr)
            li[j] += sizes[dr]
            ln[j] += insts[dr]
        score = max(max(abs(li[j] / T_img - 1.0 / k) * k,
                        abs(ln[j] / T_ins - 1.0 / k) * k) for j in range(k))
        if score < best_score:
            best, best_score = folds, score
    print(f"fold balance: worst relative deviation {best_score:.4f} "
          f"(images and annotations jointly)")
    return best, by_drive, sizes


def build_fold_dataset(fold_idx, test_drives, by_drive, all_drives, rng):
    """Materialise train/valid/test trees for one fold."""
    root = CV_ROOT / f"fold{fold_idx}"
    if root.exists():
        shutil.rmtree(root)
    rest = [d for d in all_drives if d not in set(test_drives)]
    # inner validation: whole drives, ~15% of the remaining images
    total_rest = sum(len(by_drive[d]) for d in rest)
    order = list(rng.permutation(rest))
    val, acc = [], 0
    for d in order:
        if acc >= 0.15 * total_rest:
            break
        val.append(d)
        acc += len(by_drive[d])
    train = [d for d in rest if d not in set(val)]

    for name, drives in (("train", train), ("valid", val), ("test", test_drives)):
        (root / name / "images").mkdir(parents=True, exist_ok=True)
        (root / name / "labels").mkdir(parents=True, exist_ok=True)
        for d in drives:
            for it in by_drive[d]:
                shutil.copy2(it["img"], root / name / "images" / it["img"].name)
                shutil.copy2(it["lbl"], root / name / "labels" / it["lbl"].name)
    (root / "data.yaml").write_text(
        f"path: {root.as_posix()}\n"
        "train: train/images\nval: valid/images\ntest: test/images\n"
        "nc: 1\nnames: ['pothole']\n"
    )
    return root, train, val, test_drives


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--patience", type=int, default=25)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--config", default="antioverfit")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--run", action="store_true")
    args = ap.parse_args()

    items, n_drives = inventory()
    folds, by_drive, sizes = make_folds(items, n_drives, args.folds)
    all_drives = sorted(by_drive)
    rng = np.random.default_rng(SEED)

    plan = []
    for i, test_drives in enumerate(folds):
        n_img = sum(sizes[d] for d in test_drives)
        n_ins = sum(it["inst"] for d in test_drives for it in by_drive[d])
        plan.append({"fold": i, "test_drives": sorted(int(d) for d in test_drives),
                     "test_images": n_img, "test_instances": n_ins})
        print(f"fold {i}: {len(test_drives):2d} test drives, {n_img:5d} images, {n_ins:5d} annotations")
    print(f"\ntotal drives {n_drives}, images {len(items)}")

    if args.plan or not args.run:
        (RESULTS / "cv_plan.json").write_text(json.dumps(
            {"folds": args.folds, "seed": SEED, "drive_gap_s": DRIVE_GAP_S,
             "plan": plan}, indent=2))
        print(f"\nSaved {RESULTS / 'cv_plan.json'}")
        return

    out = {"config": {"folds": args.folds, "epochs": args.epochs,
                      "patience": args.patience, "batch": args.batch,
                      "aug_config": args.config, "seed": SEED,
                      "grouping": "drive", "note":
                      "epoch budget fixed from Phase B validation behaviour, "
                      "not tuned per fold"},
           "plan": plan, "folds": {}}
    for i, test_drives in enumerate(folds):
        root, tr, va, te = build_fold_dataset(i, test_drives, by_drive, all_drives, rng)
        tag = f"cv{args.folds}_f{i}"
        print(f"\n=== fold {i}: train {len(tr)} drives / valid {len(va)} / test {len(te)} ===")
        subprocess.run([str(PY_TRAIN), str(REPO / "research/training/train_detector.py"),
                        "--arch", "yolov8n", "--seed", "1",
                        "--epochs", str(args.epochs), "--patience", str(args.patience),
                        "--batch", str(args.batch), "--config", args.config,
                        "--data", str(root / "data.yaml"), "--tag", tag], check=False)
        # score the fold's untouched test drives
        w = Path(rf"C:\DOW\PathSense_research\runs\{tag}\weights\best.pt")
        if not w.exists():
            out["folds"][str(i)] = {"error": "training produced no checkpoint"}
            continue
        from ultralytics import YOLO
        yml = root / "_test.yaml"
        yml.write_text(f"path: {root.as_posix()}\ntrain: test/images\nval: test/images\n"
                       "nc: 1\nnames: ['pothole']\n")
        m = YOLO(str(w)).val(data=str(yml), split="val", verbose=False)
        r = m.results_dict
        p_ = float(r.get("metrics/precision(B)", float("nan")))
        rc = float(r.get("metrics/recall(B)", float("nan")))
        out["folds"][str(i)] = {
            "test_drives": sorted(test_drives),
            "test_images": sum(sizes[d] for d in test_drives),
            "train_drives": len(tr), "valid_drives": len(va),
            "precision": round(p_, 4), "recall": round(rc, 4),
            "mAP50": round(float(r.get("metrics/mAP50(B)", float("nan"))), 4),
            "mAP50_95": round(float(r.get("metrics/mAP50-95(B)", float("nan"))), 4),
            "f1": round(2 * p_ * rc / (p_ + rc), 4) if (p_ + rc) > 0 else 0.0,
        }
        print(json.dumps(out["folds"][str(i)], indent=1))
        (RESULTS / f"cv{args.folds}_results.json").write_text(json.dumps(out, indent=2))

    vals = [v for v in out["folds"].values() if "mAP50" in v]
    if vals:
        for key in ("precision", "recall", "mAP50", "mAP50_95", "f1"):
            xs = [v[key] for v in vals]
            out.setdefault("summary", {})[key] = {
                "mean": round(float(np.mean(xs)), 4),
                "std": round(float(np.std(xs, ddof=1)), 4) if len(xs) > 1 else None,
                "min": round(min(xs), 4), "max": round(max(xs), 4), "n_folds": len(xs),
            }
        out["summary"]["note"] = ("std is across folds, n = number of folds. With "
                                  "few folds this is a spread, not a confidence "
                                  "interval; no significance is claimed.")
    (RESULTS / f"cv{args.folds}_results.json").write_text(json.dumps(out, indent=2))
    print("\n" + json.dumps(out.get("summary", {}), indent=2))


if __name__ == "__main__":
    main()
