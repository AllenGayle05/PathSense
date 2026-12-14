# MODEL_EXPERIMENTS.md — detector training and evaluation

Canonical results: `research/results/detector_eval_*.json`,
`research/results/train_meta_*.json`. Checked against this document by
`python research/verify_claims.py`.

**Vocabulary used strictly throughout.** mAP is never called "accuracy".
Three different things are reported and never merged:

| Term | Meaning |
|---|---|
| **contaminated** | evaluation set shares recordings with training |
| **within-road** | unseen *frames* from roads the model trained on |
| **cross-road** | whole recording drives the model never saw — the only figure that measures generalisation |

---

## 1. The original model (`backend/models/best.pt`) — never modified

From the checkpoint's own `train_args`:

| Field | Value |
|---|---|
| Architecture | YOLOv8n, 3.01 M parameters |
| Initialisation | `yolov8n.pt` (COCO) |
| Classes | 1 (`pothole`) |
| Epochs / patience | 50 / 10 |
| Batch / image size | 16 / 640 |
| Optimizer, lr0, lrf | auto, 0.01, 0.01 |
| Momentum / weight decay | 0.937 / 0.0005 |
| Augmentation | hsv 0.015/0.7/0.4, translate 0.1, scale 0.5, fliplr 0.5, mosaic 1.0, erasing 0.4, close_mosaic 10 |
| Seed | 0 |
| **Device** | **`None` — training hardware unrecorded, unrecoverable** |

Training stopped **before convergence**: mAP@0.5 was still rising over the final
ten epochs (+0.048), peak at epoch 49 of 50.

## 2. Evaluating the original model — the leakage decomposition

| Evaluation set | n | Relation to its training data | P | R | mAP50 | mAP50-95 | F1 |
|---|---|---|---|---|---|---|---|
| `clean_test_seen` | 693 | **trained on these frames** | 0.7706 | 0.5726 | **0.6405** | 0.3508 | 0.6570 |
| `clean_test` | 972 | 71.3% trained on | 0.7137 | 0.5335 | 0.5819 | 0.3028 | 0.6106 |
| `clean_valid` (v1) | 1,063 | 77% trained on | 0.6403 | 0.4060 | 0.4364 | 0.2120 | 0.4969 |
| `original_valid` | 1,345 | not trained on; 99.4% session-leaked | 0.5521 | 0.4644 | 0.4627 | 0.1857 | 0.5045 |
| `clean_test_unseen` | 279 | **within-road** (unseen frames, seen drives) | 0.5218 | 0.4279 | 0.4126 | 0.1709 | 0.4702 |
| `original_test` | 662 | not trained on; 99.4% session-leaked | 0.5387 | 0.4348 | 0.3943 | 0.1633 | 0.4812 |
| `clean_holdout` | 12 | 9 unique scenes, 1 positive | 0.6822 | 0.5000 | 0.5778 | 0.1667 | 0.5771 |

* **Memorisation is worth +0.228 mAP50.** Same drive-level split: 0.6405 on
  trained-on frames vs 0.4126 on unseen frames.
* **Session-level visual leakage adds +0.050** (`original_valid` 0.4627 vs
  `clean_test_unseen` 0.4126; neither was back-propagated on).
* `clean_holdout` (12 images, 9 scenes, one positive) is reported **only** to
  show how little uncontaminated data the shipped dataset contains. It is not
  an accuracy estimate.

### ⚠ Retraction

An earlier version of this document called **0.4126 the "honest generalisation"
figure. That was wrong and is retracted.** Those 279 images are unseen *frames*
from roads the checkpoint had already trained on — only 1 of 972 came from a
drive it had never seen. **0.4126 is within-road, not cross-road.** No valid
cross-road number exists for `best.pt`; the shipped dataset contains too little
drive-disjoint data to compute one (12 images).

## 3. Retraining on drive-disjoint splits

### Why

Not because 0.46 is low, but because **no honest test set exists for the
original checkpoint**. A model trained on a drive-disjoint split can be
evaluated on a properly sized, fully disjoint test set. Secondarily, the
original run was still improving when it stopped.

### Run 1 — v1 split (15 / 20 / 10 drives) — `n_clean_s1`

| | |
|---|---|
| Config | YOLOv8n, seed 1, batch 16, imgsz 640, 200 epochs, patience 50, original augmentation |
| Hardware | RTX 4050 Laptop, torch 2.5.1+cu121 |
| Outcome | **best epoch 14**, early-stopped at 57, 75 min |
| Own training drives | mAP50 **0.4117** |
| Unseen drives (`clean_valid`) | mAP50 **0.0417** |
| Unseen drives (`clean_test`) | mAP50 **0.1092** |

Train loss fell steadily (box 2.71→1.84, cls 4.87→1.27) while validation loss
rose and val mAP never left ~0.03. **Severe overfitting: it learned the training
roads and nothing transferable.** Data integrity was ruled out as a cause — the
original `best.pt` scores 0.4364 on the same `clean_valid` split.

**Confound.** v1 gave training only **15 of 45 drives**, so this result could
not distinguish "cannot generalise across roads" from "15 environments is too
few".

### Run 2 — v2 split (31 / 7 / 7 drives) — `v2_default`

Identical configuration to Run 1 in every respect except the split, so the
comparison isolates training diversity.

| | |
|---|---|
| Config | YOLOv8n, seed 1, batch 16, imgsz 640, 200 epochs, patience 50, **original augmentation verbatim** |
| Outcome | **best epoch 22**, early-stopped at 72 |
| Unseen drives (`clean_v2_valid`, 1,079 imgs) | P 0.1721, R 0.1392, **mAP50 0.0801**, mAP50-95 0.0259, F1 0.1539 |

**Confound partially resolved.** Doubling training drives from 15 to 31 raised
cross-road mAP@0.5 from **0.0417 to 0.0801** — a 92% relative improvement.
Training diversity was genuinely part of the problem.

**But it does not rescue the detector.** 0.080 is still an order of magnitude
below the contaminated 0.463, and the train/validation loss gap persisted
(train box 1.74 vs val box 2.70 at epoch 72). More roads help; they do not make
this model generalise.

### Run 3 — v2 split, anti-overfitting configuration — `v2_antioverfit`

Same split, same seed, same epoch and patience budget. Changed **only** the
knobs that address the observed failure mode, each justified rather than swept:

| Knob | default | antioverfit | Reason |
|---|---|---|---|
| `scale` | 0.5 | 0.9 | force learning at many apparent sizes — also the dashcam→pedestrian viewpoint gap |
| `translate` | 0.1 | 0.2 | same, for position |
| `degrees` | 0.0 | 5.0 | body-worn cameras tilt |
| `hsv_v` | 0.4 | 0.5 | lighting varies across drives and is a key nuisance factor |
| `mixup` | 0.0 | 0.1 | regulariser |
| `cos_lr` | False | True | smoother decay |
| `lr0` | 0.01 | 0.005 | reduce memorisation rate |
| `weight_decay` | 0.0005 | 0.001 | stronger regularisation |

### ⚠ Run 3 failed once and the evidence was destroyed by my own fallback logic

**What happened.** The `antioverfit` arm at batch 16 ran for 1 h 42 m, reached
**epoch ~91, with best mAP@0.5 = 0.1036 at epoch 81** — clearly better than
`v2_default`'s 0.0800 — and then **exited with rc=1 at 22:19:35**.

The runner script I wrote contains an automatic OOM fallback: on a non-zero exit
it deletes the run directory and retries the same seed at `batch=8`. It did
exactly that. **The consequence is that the crashed run's `results.csv`,
weights and error message were all deleted**, and because each attempt writes to
the same log path, the failure reason was overwritten by the retry.

**What this costs, stated plainly:**

1. **The 0.1036 figure is not citable.** It was observed in the live
   `results.csv` and reported at the time, but no artefact survives to verify
   it. It must be re-run before it can appear anywhere.
2. **The cause of the crash is unknown.** Most likely CUDA OOM on the 6 GB
   laptop GPU (the same failure mode as an earlier run), but that is an
   inference, not a fact, because the log was overwritten.
3. **The retry introduces a confound.** `v2_default` ran at batch 16;
   the retry runs at **batch 8**. Batch size changes optimisation dynamics, so
   the two arms would now differ in *both* augmentation and batch size, which is
   exactly what a controlled ablation must not do.

**What this means for the comparison.** The batch-8 result may still be reported,
but it **cannot** be presented as a clean augmentation ablation against
`v2_default`. To recover a controlled comparison, the `antioverfit` arm must be
re-run at **batch 16** — one additional training run, not started, awaiting
approval.

**Design lesson, worth stating in the paper's reproducibility section.** An
automatic retry that deletes the failed attempt destroys the evidence needed to
diagnose the failure. The fallback should archive the failed run and preserve a
per-attempt log, not `rm -rf` it. This is a fault in my experiment harness, not
in the model.

**Status: batch-8 retry running at the time of writing.** Results to be added,
with the batch-size difference disclosed wherever they appear.

### Selection rule, fixed in advance

The better arm is chosen on **`clean_v2_valid`**. The v2 **test** split is not
consulted until selection is final. No threshold, augmentation or epoch budget
is tuned against test.

### Deployment rule

**The deployed checkpoint remains `backend/models/best.pt`.** No retrained model
has beaten it on any operational measure, and none will be deployed on the basis
of a cross-road score that is worse in absolute terms. Latency is not a
differentiator: old 31.88 ms vs new 31.54 ms per frame on CPU (31.4 vs 31.7 FPS)
— identical, as expected for one architecture.

## 4. Inference cost — the real constraint

Measured in the deployment CPU environment, GPU idle
(`research/results/latency_model_compare.json`, `latency.json`):

| Stage | Mean |
|---|---|
| Detector (YOLOv8n, 640 px, CPU) | 31.9 ms |
| Stabiliser | 0.93 ms |
| Guidance rule | 0.03 ms |
| Speech governor | 0.01 ms |
| **Perception → decision** | **~33–52 ms** (load-dependent) |
| Speaking one sentence | **1631 ms** |
| Playing one earcon | **167 ms** |

**The entire computation costs a few percent of what it costs to say the
result.** This is why detector speed is the wrong thing to optimise, and why a
heavier architecture is not obviously desirable even if it scored better.
