"""
PathSense — Phase 3: evaluate a detector checkpoint across nested evaluation
sets that differ in how contaminated they are with respect to that checkpoint.

The point of the nesting is to separate two things a single number cannot:
how well the model scores, and how much of that score is memory of frames it
was trained on.

Sets (built by --build, from the extracted original dataset and the clean
drive-level split):

  original_valid        1345 imgs  the split whose mAP50 was reported (0.4633)
  original_test          662 imgs  never scored quantitatively before
  clean_test             972 imgs  the new drive-level test split. Leakage-free
                                   for a model trained on the new train split;
                                   71.3% of it was in the ORIGINAL train split,
                                   so for the original best.pt it is NOT clean.
  clean_test_unseen      279 imgs  subset of clean_test that the original
                                   best.pt never back-propagated on
  clean_holdout           12 imgs  the only frames whose recording session
                                   never appears in the original train split

Usage:
  python research/eval/eval_detector.py --build
  python research/eval/eval_detector.py --model <path.pt> --tag <name> [--sets a,b]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ORIG = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
CLEAN = Path(r"C:\DOW\PathSense_research\dataset_clean")
EVAL_ROOT = Path(r"C:\DOW\PathSense_research\eval_sets")
RESULTS = REPO / "research" / "results"
FR = re.compile(r"^(.+)_frame_\d+_jpg\.rf\.[0-9a-f]+\.jpg$")


def _link(src_img: Path, src_lbl: Path, dst: Path) -> None:
    (dst / "images").mkdir(parents=True, exist_ok=True)
    (dst / "labels").mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_img, dst / "images" / src_img.name)
    shutil.copy2(src_lbl, dst / "labels" / src_lbl.name)


def build_sets() -> None:
    if EVAL_ROOT.exists():
        shutil.rmtree(EVAL_ROOT)

    # 1-2. the two original splits, verbatim
    for name, split in (("original_valid", "valid"), ("original_test", "test")):
        for img in sorted((ORIG / split / "images").glob("*.jpg")):
            _link(img, ORIG / split / "labels" / f"{img.stem}.txt", EVAL_ROOT / name)

    # 3. the new drive-level test split, verbatim
    for img in sorted((CLEAN / "test" / "images").glob("*.jpg")):
        _link(img, CLEAN / "test" / "labels" / f"{img.stem}.txt", EVAL_ROOT / "clean_test")

    # 4. the part of it the original best.pt never trained on
    orig_train = {f.name for f in (ORIG / "train" / "images").glob("*.jpg")}
    for img in sorted((CLEAN / "test" / "images").glob("*.jpg")):
        if img.name not in orig_train:
            _link(img, CLEAN / "test" / "labels" / f"{img.stem}.txt",
                  EVAL_ROOT / "clean_test_unseen")

    # 4b. the v2 (31/7/7 drive-balanced) valid and test splits
    CLEAN_V2 = Path(r"C:\DOW\PathSense_research\dataset_clean_v2")
    for name, sub in (("clean_v2_valid", "valid"), ("clean_v2_test", "test")):
        src = CLEAN_V2 / sub
        if src.exists():
            for img in sorted((src / "images").glob("*.jpg")):
                _link(img, src / "labels" / f"{img.stem}.txt", EVAL_ROOT / name)

    # 5. frames whose recording session never appears in the original train split
    train_sessions = {FR.match(f).group(1) for f in orig_train}
    for split in ("valid", "test"):
        for img in sorted((ORIG / split / "images").glob("*.jpg")):
            if FR.match(img.name).group(1) not in train_sessions:
                _link(img, ORIG / split / "labels" / f"{img.stem}.txt",
                      EVAL_ROOT / "clean_holdout")

    for d in sorted(EVAL_ROOT.iterdir()):
        n = len(list((d / "images").glob("*.jpg")))
        print(f"{d.name:22s} {n:5d} images")


def evaluate(model_path: Path, tag: str, set_names: list[str]) -> dict:
    from ultralytics import YOLO

    out = {}
    for name in set_names:
        path = EVAL_ROOT / name
        n_images = len(list((path / "images").glob("*.jpg")))
        yaml_path = EVAL_ROOT / f"_data_{name}.yaml"
        yaml_path.write_text(
            f"path: {path.as_posix()}\n"
            "train: images\n"        # unused by val(), required by the schema
            "val: images\n"
            "nc: 1\n"
            "names: ['pothole']\n"
        )
        model = YOLO(str(model_path))
        m = model.val(data=str(yaml_path), split="val", verbose=False, plots=True,
                      project=str(RESULTS / "val_plots"), name=f"{tag}__{name}",
                      exist_ok=True)
        r = m.results_dict
        p = float(r.get("metrics/precision(B)", float("nan")))
        rec = float(r.get("metrics/recall(B)", float("nan")))
        f1 = (2 * p * rec / (p + rec)) if (p + rec) > 0 else 0.0
        cm = m.confusion_matrix.matrix.tolist() if getattr(m, "confusion_matrix", None) is not None else None
        out[name] = {
            "n_images": n_images,
            "precision": round(p, 4),
            "recall": round(rec, 4),
            "mAP50": round(float(r.get("metrics/mAP50(B)", float("nan"))), 4),
            "mAP50_95": round(float(r.get("metrics/mAP50-95(B)", float("nan"))), 4),
            "f1": round(f1, 4),
            "confusion_matrix": cm,
            "confusion_matrix_layout": "rows=predicted, cols=actual, order=[pothole, background]",
        }
        print(f"{tag} / {name:22s} n={n_images:5d}  P={p:.4f} R={rec:.4f} "
              f"mAP50={out[name]['mAP50']:.4f} mAP50-95={out[name]['mAP50_95']:.4f} F1={f1:.4f}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--tag", default="model")
    ap.add_argument("--sets", default="original_valid,original_test,clean_test,clean_test_unseen,clean_holdout")
    args = ap.parse_args()

    if args.build:
        build_sets()
        return
    if not args.model:
        raise SystemExit("--model is required unless --build is given")

    res = evaluate(Path(args.model), args.tag, args.sets.split(","))
    RESULTS.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS / f"detector_eval_{args.tag}.json"
    payload = {"model": str(Path(args.model).resolve()), "tag": args.tag, "sets": res}
    out_path.write_text(json.dumps(payload, indent=2))
    print(f"\nSaved {out_path}")


if __name__ == "__main__":
    main()
