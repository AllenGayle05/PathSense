# PHASE2_EVAL.md — superseded

This file recorded the first pass of the leakage-free evaluation. Its findings
were correct but incomplete, and it has been **superseded** by the full audit.
It is kept only so the sequence of work stays legible.

Read these instead:

| Document | Contents |
|---|---|
| [DATASET_AUDIT.md](DATASET_AUDIT.md) | dataset forensics, leakage quantification, and the measured inflation of the reported metric |
| [DATASET_SPLIT.md](DATASET_SPLIT.md) | the drive-level leakage-free split and its verification |
| [MODEL_EXPERIMENTS.md](MODEL_EXPERIMENTS.md) | training configurations and detector results |
| `research/results/detector_eval_best_original.json` | canonical detector metrics |

## What changed since this file was written

1. **The clean holdout was the wrong instrument.** This file's best available
   leakage-free set was 12 images (9 unique scenes, 1 positive). The audit
   replaced it with `clean_test_unseen`, **279 images** the original checkpoint
   never trained on, which is what now carries the claim.
2. **The annotation count was wrong.** This file inherited a total of 8,028
   pothole instances. The correct figure is **12,221** annotations
   (11,850 boxes + 371 segmentation polygons). The 8,028 figure is retracted.
3. **Session-level splitting was not sufficient.** Recording sessions are
   60-second clips of continuous drives, so adjacent sessions are contiguous
   video. The split unit became the *drive*, not the session.
4. **The leakage magnitude is now measured, not just asserted:**
   within one drive-level test split the original checkpoint scores
   **0.640 mAP@0.5 on frames it trained on versus 0.413 on frames it did not.**
5. **The superseded result files were removed** (`backend/eval/dataset_leakage/`
   and `backend/eval/results/dataset_leakage_eval.json`) so that no two
   artefacts in this repository report different numbers for the same
   measurement. Their mAP50 values agreed with the canonical ones to four
   decimal places; precision differed by <0.01 because Ultralytics reports
   P/R at the max-F1 operating point, which shifts slightly between runs.
