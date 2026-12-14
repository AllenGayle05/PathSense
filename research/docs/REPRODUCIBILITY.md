# REPRODUCIBILITY.md

Every number this audit produced comes from a script in `research/` and lands in
a JSON file in `research/results/`. Nothing is transcribed by hand.

## Environments

Two Python environments are used deliberately, and they are **not**
interchangeable.

| | `.venv` (application) | `.venv-train` (training/eval) |
|---|---|---|
| Purpose | runs the FastAPI app; **all latency measurements** | GPU training and detector evaluation |
| torch | 2.9.1+**cpu** | 2.5.1+**cu121** |
| ultralytics | 8.3.241 | 8.3.241 |
| Python | 3.11.9 | 3.11.9 |
| Frozen list | `backend/eval/repro/pip_freeze_app_env.txt` | `backend/eval/repro/pip_freeze_train_env.txt` |

Latency is measured in the **CPU** environment on purpose: that is what the
deployed application runs, and quoting GPU inference times would overstate the
system's real-world speed. The GPU environment exists only because training
YOLOv8n for 200 epochs on a CPU is not feasible.

## Hardware

| | |
|---|---|
| CPU | Intel Core i7-12650HX, 20 logical cores |
| RAM | 16.9 GB |
| GPU | NVIDIA GeForce RTX 4050 Laptop, 6.1 GB VRAM, driver 577.05 / CUDA 12.9 |
| OS | Windows 11 (10.0.26200) |

**The original `best.pt` training hardware is unknown** (`train_args['device']`
is `None`); it cannot be reported and is not guessed.

## Data locations

Nothing writes to the original archive.

| Path | Role |
|---|---|
| `C:\DOW\archive.zip` | original DashCam v14 export — **read-only, never modified** |
| `C:\DOW\PathSense_research\dataset_original\` | verbatim extraction, reference copy |
| `C:\DOW\PathSense_research\dataset_clean\` | the drive-level leakage-free split |
| `C:\DOW\PathSense_research\eval_sets\` | nested evaluation sets (see below) |
| `C:\DOW\PathSense_research\runs\` | training runs |
| `C:\DOW\PathSense_research\detection_cache\` | cached detector output, so analysis is re-runnable without re-inferring |
| `backend/models/best.pt` | original checkpoint — **read-only, never overwritten** |

## Pipeline

```bash
# --- dataset -------------------------------------------------------------
python research/dataset/audit_dataset.py          # -> results/dataset_audit.json
python research/dataset/build_clean_split.py      # -> results/dataset_split.json
                                                  #    + dataset_clean/ on disk

# --- detector evaluation --------------------------------------------------
python research/eval/eval_detector.py --build     # build nested eval sets
./.venv-train/Scripts/python.exe research/eval/eval_detector.py \
        --model backend/models/best.pt --tag best_original
                                                  # -> results/detector_eval_best_original.json

# --- training (GPU) -------------------------------------------------------
./.venv-train/Scripts/python.exe research/training/train_detector.py \
        --arch yolov8n --seed 1 --epochs 200 --patience 40 --tag n_clean_s1
                                                  # -> results/train_meta_n_clean_s1.json

# --- audio / scheduling experiments (CPU) ---------------------------------
python research/experiments/audio_scheduling.py   # -> results/audio_scheduling.json
python research/experiments/command_churn.py --detect --model backend/models/best.pt --tag best_original
python research/experiments/command_churn.py --tag best_original
                                                  # -> results/command_churn_best_original.json
python research/experiments/jitter.py             # -> results/jitter.json
python research/experiments/ablation.py           # -> results/ablation.json
python research/experiments/latency.py            # -> results/latency.json
```

## Seeds and determinism

| Component | Seed | Notes |
|---|---|---|
| Drive assignment to splits | `SEED = 1337` | 1,000 deterministic restarts; the chosen packing is a function of the seed alone |
| Detector training | `--seed` (0, 1, 2 attempted) | passed to Ultralytics |
| Detector inference | n/a | deterministic given weights and input |
| Scheduler replay | n/a | fully deterministic |

`deterministic=True` is requested during training. Note that one run failed
with `cuDNN error: CUDNN_STATUS_BAD_PARAM_STREAM_MISMATCH` and another with
`CUDA error: out of memory` on the 6 GB laptop GPU; the runner retries a failed
seed at `batch=8`. **Any run that fell back to batch 8 is recorded in its
`research/results/train_meta_*.json` and must be reported as such**, since it
differs from the original `best.pt` configuration (batch 16).

## The evaluation sets, and what each is for

Built by `research/eval/eval_detector.py --build`. They are nested on purpose:
a single "test score" cannot separate skill from memorisation.

| Set | n | Meaning |
|---|---|---|
| `original_valid` | 1,345 | the split whose 0.4633 was reported; 99.4% session-leaked |
| `original_test` | 662 | shipped test split; 99.4% session-leaked; never scored before this audit |
| `clean_test` | 972 | new drive-level test split — clean for a model trained on the new train split |
| `clean_test_seen` | 693 | the part of `clean_test` the **original** best.pt trained on |
| `clean_test_unseen` | 279 | unseen *frames* from drives best.pt did train on (within-road) |
| `clean_holdout` | 12 | the only frames from sessions absent from the original train split (9 unique scenes) |

## Verification

* `research/dataset/build_clean_split.py` **self-verifies** its output and
  refuses to claim success without it: it re-checks that no drive and no
  session spans splits, and that zero cross-split near-duplicate pairs remain.
  The result is written as `verification.PASS` in `dataset_split.json`.
* Ultralytics' independent dataset scan reports `4953 images, 2040 backgrounds,
  0 corrupt` for the clean train split, matching this audit's own counts
  exactly — an external cross-check on the annotation accounting.
* `research/results/detector_eval_best_original.json` reproduces the historical
  `original_valid` mAP50 to within 0.0006 (0.4627 vs the logged 0.4633),
  confirming the evaluation path measures the same quantity the original
  training run measured.

## Known reproducibility gaps

1. **The original `best.pt` cannot be reproduced.** Its training hardware is
   unrecorded, its `data.yaml` path is relative and unresolvable, and it was
   trained in a Colab notebook that is behind Google authentication and could
   not be opened. Only its `train_args` survive, and they are reported verbatim
   in `MODEL_EXPERIMENTS.md`.
2. **The 0.6 s frame interval** used in the sequence experiments is an
   inference from the `_0060` naming convention, not a documented fact. Every
   result that depends on it is reported across a sweep of time-dilation
   factors so the conclusion does not rest on that one number.
3. **`sample_video.mp4` has no hazard labels**, so world-validity cannot be
   scored on it. Experiments needing ground truth use the labelled dataset
   sequences instead; the two are kept in separate result files and never mixed.
4. **No human-subject data exists.** No user study was run, and none is claimed.
