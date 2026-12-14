# SUBMISSION_CHECKLIST.md — what is ready, what is missing

> ## ⚠ RETRACTION — read before using anything below
>
> This document contains the claim that perception jitter inflates guidance
> command changes by ~36x (0.16/s ground truth vs 5.73/s detector).
> **That claim is RETRACTED and must not be used.**
>
> The two figures were measured on **different data at different sampling
> intervals**: 0.16/s from 25 dataset sequences at 600 ms, 5.73/s from
> `sample_video.mp4` at 40 ms. The comparison is invalid.
>
> The only **matched** comparison (same 25 sequences, same 600 ms, same
> detector, `command_churn_best_original.json`) gives an excess-change factor of
> **0.86x for the baseline rule and 0.83x for the urgency rule** — the detector
> changes the command *less* often than ground truth. There is no measured
> perception-jitter excess.
>
> What survives: 26 A->B->A reversals completing within 80 ms on one video,
> which shows sub-100 ms flicker **exists** but not that it dominates
> world-driven change. See `EXECUTION_PLAN.md` §0.1 and §6.


Prepared while `v2_antioverfit` trains. Nothing here required the GPU.

---

## 1. Novelty — the three-way separation

### GENUINELY NOVEL (claimable, with evidence)

| Claim | Evidence |
|---|---|
| The guidance command's **true change rate** is measured from ground-truth hazard geometry: **0.16 /s** over 25 real sequences | `command_churn_best_original.json` |
| The **world-vs-perception decomposition**: detector changes the command **5.73 /s**, a **35.8×** inflation, with **26 A→B→A reversals completing within 80 ms** | `jitter.json` |
| The **dwell rule**: stability gating is free only when `α·τ` < typical stable command lifetime. Measured `D/run` = 3.40 (sentence), 2.71 (word), **0.35 (earcon)** | `dwell_rule.json` |
| The **factorial** showing stabilisation is dominant (86→28 changes; 80→360 ms, 4.5×) and scheduling alone collapses coverage to 12.6–41.4% | `ablation.json` |
| **Dataset leakage quantified**: 99.4% session leakage; memorisation worth +0.228 mAP@0.5; cross-road performance ≈0.08 | `dataset_audit.json`, `detector_eval_*.json` |

### ALREADY KNOWN (must cite, must not claim)

| Already established | Source |
|---|---|
| Short non-speech tokens instead of speech (50 ms tones every 500 ms) | *Sensors* 24(1):166, 2024 |
| Context-scaled audio notification ladders (ambient → earcon → summary → speech) | Nomadic Radio, CHI 1999 / ToCHI 2000 |
| Suppressing warnings until detection is temporally stable | ADAS patents US 9,467,687; 9,598,009; 9,626,867 |
| YOLO for VI obstacle/pothole detection | YOLO-OD 2024, YOLO-Extreme 2025, TFP-YOLO 2025 |
| Alert fatigue / most alarms being false | clinical alarm literature (72–99% false) |

### CANNOT BE CLAIMED (would be rejected on sight)

- "Novel pothole detector" — it is standard YOLOv8n, and cross-road mAP ≈ 0.08.
- "First to use earcons" — false.
- "First stability-gated warning system" — false, patented.
- "Novel persistent hazard memory" — contested, and simulation-only here.
- Any accuracy claim from the 0.463 or 0.413 figures.
- Any statistical significance from n=25 sequences or n=7 test drives.

**Honest overall novelty verdict:** a **measurement-and-characterisation
contribution with a quantitative design rule**. Real, narrow, defensible. Not a
new algorithm, architecture or interface.

---

## 2. Experiments still required

### Blocking (must finish before submission)

| # | Experiment | Cost | Why blocking |
|---|---|---|---|
| E1 | Finish `v2_antioverfit`; select winner **on validation** | running | Phase B incomplete |
| E2 | **Re-run `antioverfit` at batch 16** | ~1.5 h | the crashed run's retry fell back to batch 8, confounding the ablation (see `MODEL_EXPERIMENTS.md` Run 3) |
| E3 | Score both arms + `best.pt` on the **untouched v2 test split** | ~5 min | Phase C final numbers |
| E4 | **Grouped 5-fold CV** (`cross_validate.py --run`) | ~5–7 h | turns one arbitrary test set into mean ± spread over all 45 drives |
| E5 | **Controlled latency re-measurement**, no other load | ~10 min | resolves the unexplained 31.9 vs 48.8 ms spread |

### High value, not strictly blocking

| # | Experiment | Cost |
|---|---|---|
| E6 | **U2 unified multi-class detector** (`UNIFIED_DETECTOR_EXPERIMENT.md`) | ~1.5 h — directly answers the two-detector reviewer question |
| E7 | U3 fusion-cost measurement | minutes |
| E8 | Re-run audio experiments with the winning detector | ~30 min |
| E9 | **Pedestrian-height footage** (record + hand-label 15–20 min) | half a day, human — **highest value of anything on this list** |

### Explicitly ruled out

- Leave-one-drive-out CV: 45 runs ≈ 70–90 h. K=5 used instead, trade-off documented.
- Multi-seed for every arm: not affordable; single-seed reported **without** variance claims.

---

## 3. Paper sections needing revision

| Section | Action | Severity |
|---|---|---|
| **Title** | "Fast Enough to See, Too Slow to Say" now overstates — the world is *not* too fast. Retitle around perception jitter / the dwell constraint | **high** |
| **Abstract** | replace wholesale; use `PAPER_REVISION.md` §E | **high** |
| Intro ¶9 | remove "mAP@0.5 of 0.463" as accuracy; state the three-way contaminated/within-road/cross-road split | **high** |
| Intro ¶14 | the 5.1%/2.6% single-clip figures must be labelled as one sequence, not a general result | **high** |
| Related Work §II-C | **add Nomadic Radio, the ADAS suppression patents, and Sensors 2024** — currently missing, and their absence looks like an overclaim | **high** |
| §III Formulation | add the dwell rule `α·τ < stable command lifetime` as the formal statement | medium |
| §IV Setup | add real dataset identity (DashCam v14, CC BY 4.0, 12,221 annotations) and the drive-level split method | **high** |
| §V-A Detector | rewrite as a **negative result**; report cross-road 0.08 | **high** |
| §V (new) | add the leakage decomposition subsection | medium |
| §V-D Audio | replace single-clip numbers with the 25-sequence mean ± SD | **high** |
| §V (new) | add the 2×2×2 factorial + dwell rule | **high** |
| §VI Limitations | add: dashcam→pedestrian gap, no user study, n=25/one dataset, 7 test drives, inferred 0.6 s frame interval, α not tuned on held-out data, batch-size confound | **high** |
| §VII Conclusion | must not claim a working detector | medium |
| Path Memory | reduce to **one Future Work sentence** | **high** |

---

## 4. Final checklists

### Model selection
- [x] Selection on **validation only**; test untouched until final
- [x] Deployed model unchanged (`best.pt`); failed checkpoints not deployed
- [x] Decision rule written **before** results (`UNIFIED_DETECTOR_EXPERIMENT.md`)
- [ ] Winner chosen after E1/E2
- [ ] Batch-size confound resolved (E2)

### Metrics
- [x] mAP never called "accuracy"
- [x] contaminated / within-road / cross-road always distinguished
- [x] P, R, mAP50, mAP50-95, F1 reported for every model
- [x] Confusion matrices and PR curves saved (`research/results/val_plots/`)
- [ ] Final test numbers (E3)
- [ ] Mean ± spread from CV (E4)

### Real-world validation
- [x] Real video, real sequences, real synthesised audio
- [x] Field protocol designed with safety limits (`FIELD_STUDY_DESIGN.md`)
- [ ] **No human-facing evaluation performed** — disclosed, not hidden
- [ ] Pedestrian-height footage (E9)

### Ablation
- [x] Full 2×2×2 factorial, not a cumulative ladder
- [x] Baseline is the **deployed** system, not a straw man
- [x] Full α sweep published, not just the winner
- [x] Mechanism identified (stabiliser dominant) and explained by the dwell rule
- [ ] Re-run with winning detector (E8)

### Novelty evidence
- [x] Literature searched; closest prior art retrieved and read
- [x] Three-way novel / known / cannot-claim separation (§1)
- [x] Forbidden claims listed explicitly
- [ ] **Every citation opened and verified against the publisher record** — currently from search results only

### Reproducibility
- [x] Every number traces to a JSON artefact
- [x] Automated verifier, **66/66 claims passing**
- [x] Seeds, splits, environments, hardware documented
- [x] Split builder self-verifies (0 drive/session/near-dup overlap)
- [x] Failures documented, including one that destroyed its own evidence
- [ ] Fix the harness fault: archive failed runs instead of `rm -rf`
- [ ] Final `pip freeze` refresh

### IEEE submission
- [ ] Venue chosen (systems/measurement tier — **not** CHI/ASSETS without a user study)
- [ ] IEEE template, page limit, anonymisation
- [ ] Author list, affiliations, emails (`[[NEEDS INPUT]]` in the current draft)
- [ ] Dataset attribution: DashCam v14, CC BY 4.0
- [ ] Code/artefact release statement
- [ ] All figures regenerated from final artefacts

---

## 5. Immediately after `v2_antioverfit` finishes

In this order:

1. **Evaluate both arms on validation**, pick the winner (E1).
2. **Re-run antioverfit at batch 16** to remove the confound (E2) — needs approval, it is a training run.
3. **Score the winner and `best.pt` on the untouched v2 test split** (E3).
4. **Launch grouped 5-fold CV** overnight (E4).
5. While CV runs: **controlled latency re-measurement** (E5) and **U2 unified detector** (E6).
