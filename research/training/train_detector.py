"""
PathSense — Phase 4: train a pothole detector on the leakage-free
drive-level split (research/results/dataset_split.json).

Defaults deliberately mirror the original best.pt run (recorded in its
train_args: yolov8n.pt, imgsz 640, batch 16, optimizer auto, lr0 0.01,
Ultralytics' default augmentation) so that any measured difference comes
from the data split and the epoch budget, not from a hyperparameter sweep.

Two things are changed on purpose, both justified by Phase 1/3 findings:
  * epochs 50 -> 300 with patience 50: the original run's mAP50 was still
    rising (+0.048 over its last 10 epochs), i.e. it stopped before
    convergence rather than because it had converged.
  * the data is the clean split, so validation actually measures
    generalisation instead of partly measuring memorisation.

Usage:
  python research/training/train_detector.py --arch yolov8n --seed 0 --tag n_s0
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DATA_YAML_DEFAULT = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\data.yaml")
RUNS = Path(r"C:\DOW\PathSense_research\runs")
RESULTS = REPO / "research" / "results"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arch", default="yolov8n")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--patience", type=int, default=50)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--device", default="0")
    ap.add_argument("--data", default=str(DATA_YAML_DEFAULT))
    ap.add_argument("--config", default="default",
                    choices=["default", "antioverfit"],
                    help="'default' reproduces the original best.pt augmentation "
                         "exactly; 'antioverfit' is the documented variant")
    args = ap.parse_args()

    # Augmentation / schedule variants. 'default' is byte-for-byte the setting
    # recorded in the original best.pt train_args, so a run using it isolates
    # the effect of the DATA SPLIT alone. 'antioverfit' changes only the knobs
    # that address the observed failure mode -- the model memorised the
    # appearance of particular roads and lighting -- and each change is
    # justified rather than swept.
    AUG = {
        "default": dict(
            hsv_h=0.015, hsv_s=0.7, hsv_v=0.4, degrees=0.0, translate=0.1,
            scale=0.5, fliplr=0.5, flipud=0.0, mosaic=1.0, mixup=0.0,
            erasing=0.4, close_mosaic=10, cos_lr=False, lr0=0.01,
            weight_decay=0.0005,
        ),
        "antioverfit": dict(
            # wider scale + translate: the same pothole must be learned at many
            # apparent sizes and positions, which is also the dashcam->pedestrian
            # viewpoint gap
            hsv_h=0.015, hsv_s=0.7, hsv_v=0.5, degrees=5.0, translate=0.2,
            scale=0.9, fliplr=0.5, flipud=0.0, mosaic=1.0, mixup=0.1,
            erasing=0.4, close_mosaic=10, cos_lr=True, lr0=0.005,
            weight_decay=0.001,
        ),
    }[args.config]

    import torch
    from ultralytics import YOLO

    model = YOLO(f"{args.arch}.pt")
    t0 = time.time()
    model.train(
        data=str(args.data),
        epochs=args.epochs,
        patience=args.patience,
        batch=args.batch,
        imgsz=args.imgsz,
        seed=args.seed,
        device=args.device,
        project=str(RUNS),
        name=args.tag,
        exist_ok=True,
        deterministic=True,
        val=True,
        plots=True,
        # everything below is the Ultralytics default the original run used;
        # stated explicitly so the configuration is self-documenting.
        optimizer="auto", lrf=0.01, momentum=0.937,
        warmup_epochs=3.0, amp=True, **AUG,
    )
    train_seconds = time.time() - t0

    run_dir = RUNS / args.tag
    meta = {
        "tag": args.tag,
        "arch": args.arch,
        "seed": args.seed,
        "epochs_requested": args.epochs,
        "patience": args.patience,
        "batch": args.batch,
        "imgsz": args.imgsz,
        "data": str(args.data),
        "config": args.config,
        "augmentation": AUG,
        "train_seconds": round(train_seconds, 1),
        "train_hours": round(train_seconds / 3600, 3),
        "torch": torch.__version__,
        "cuda": torch.cuda.is_available(),
        "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "weights_best": str(run_dir / "weights" / "best.pt"),
        "weights_last": str(run_dir / "weights" / "last.pt"),
    }
    csv = run_dir / "results.csv"
    if csv.exists():
        lines = [l for l in csv.read_text().strip().splitlines() if l.strip()]
        meta["epochs_completed"] = len(lines) - 1
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"train_meta_{args.tag}.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
