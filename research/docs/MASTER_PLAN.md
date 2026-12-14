# MASTER_PLAN.md — PathSense research and implementation plan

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


Written as: lead research scientist / senior ML engineer / adversarial IEEE reviewer / PM.
Evidence-driven. Every claim below is tagged.

**Tags used throughout:**
`[MEASURED]` = a number that exists in this repository today.
`[INFERRED]` = a conclusion drawn from measured data, with the reasoning stated.
`[HYPOTHESIS]` = untested belief.
`[PROPOSED]` = an experiment not yet run.

---

# PART 0 — THREE FINDINGS THAT CHANGE THE PROJECT

These came out of auditing the artifacts, not the summaries. Read these before anything else.

## FINDING 1 — The central novelty claim rests on a confounded comparison. It does not survive.

`CONTRIBUTION_DECISION.md` and `IEEE_READINESS.md` both build the contribution on this table:

| Source of command change | Rate | Source file |
|---|---|---|
| Ground-truth world change | 0.16 /s | `command_churn_best_original.json`, 25 sequences |
| Detector at deployment frame rate | 5.73 /s | `jitter.json`, `sample_video.mp4` |

and conclude *"roughly a 36× inflation over what the world justifies."*

**That comparison is invalid.** The two rows differ in three ways simultaneously:

1. **Different data.** Row 1 is 25 dashcam sequences. Row 2 is one 15 s clip (`sample_video.mp4`).
2. **Different sampling interval.** Row 1 is sampled at 600 ms. Row 2 at 40 ms — **15× finer**.
3. **Different signal source.** Row 1 is ground-truth boxes. Row 2 is detector output.

Only #3 is the effect of interest. #1 and #2 are confounds.

**The project's own data shows command-change rate is dominated by sampling interval.**
From `jitter.json → change_rate_vs_sampling` on the *same* video, *same* detector: `[MEASURED]`

| Sampling interval | Changes/s |
|---|---|
| 40 ms | 5.73 |
| 120 ms | 2.67 |
| 200 ms | 2.00 |
| 600 ms | ~0.87 (interpolated) |
| 1000 ms | 0.47 |

A 12× swing from sampling alone, with no change in detector or scene.

**The matched comparison already exists in the repository, and it refutes the claim.**
`command_churn_best_original.json` compares detector vs ground truth on *the same 25 sequences at the same 600 ms rate*: `[MEASURED]`

| | ground truth | detector | ratio |
|---|---|---|---|
| baseline rule | 0.16 /s | 0.14 /s | **0.86** |
| urgency rule | 0.17 /s | 0.14 /s | **0.83** |

`excess_change_factor` is **below 1**. On the only apples-to-apples comparison in the project,
**the detector changes commands slightly less often than the world does.** There is no measured excess churn.

**Verdict:** the "perception jitter dominates world change" claim is **not currently supported**.
A competent reviewer who opens the JSON will find `excess_change_factor: 0.86` and the paper is finished.
This must be fixed before anything else is written. See **E1 (mandatory)**.

**What is salvageable:** the A→B→A reversal analysis is a *within-measurement* argument that does
not require cross-dataset comparison — 26 reversals completing within 80 ms on `sample_video`
`[MEASURED]`. A real hazard geometry cannot reverse in 80 ms `[INFERRED]`. That reasoning is sound.
It is simply not the same claim as "36× inflation", and it has never been measured against ground truth.

## FINDING 2 — The 600 ms frame interval is an assumption, and the whole temporal analysis rests on it.

`audio_scheduling.json → meta.frame_interval_basis`: `[MEASURED — as a quoted field]`

> `"INFERENCE: session ids carry a _0060 (60 s) suffix and full sessions index frames 0..99, i.e. 100 samples of a 60 s clip"`

Every τ-vs-command-lifetime conclusion, the dwell rule `D = α·τ`, and the
`scheduler_is_free` determination all scale linearly with this number. It is inferred from
**filename conventions**. `REVIEWER_ATTACK.md` R14 calls it "mitigated" — it is not; it is
unverified. If the true interval is 100 ms rather than 600 ms, every temporal conclusion moves by 6×.

## FINDING 3 — The clean evaluation has an effective sample size of ~2, not 7.

From `dataset_split_v2.json`: `[MEASURED]`

- valid: 7 drives, sizes `[529, 148, 120, 84, 76, 62, …]` → **one drive is 49% of validation**
- test: 7 drives, sizes `[379, 316, 140, 89, 32, 24, …]` → **top two drives are 71% of test**

This explains a discrepancy nobody has reconciled: the same model `n_clean_s1` scores
**mAP50 0.0417 on clean_valid and 0.1092 on clean_test** `[MEASURED]` — a 2.6× gap between two
supposedly equivalent clean splits. That is not a model property. That is drive lottery.

**Consequence:** no single-number mAP on these splits is defensible, and no A/B comparison between
`v2_default` and `v2_antioverfit` is interpretable without per-drive variance. The split methodology
is *correct*; the statistical power is *absent*.

---

# PART 1 — ANSWERS TO A–X

## A. What is actually novel enough to build the paper around?

**Honest ranking after literature check.**

Literature checked this session: detection-stability metrics are an established field
("On The Stability of Video Detection and Tracking", arXiv 1611.06467, defines temporal and spatial
detection stability); alert-quality literature already defines *"alert jitter … number of fragmented
alerts produced per ground-truth event"*; the ICU alarm-fatigue field has studied
perception-driven alert churn versus real events for decades (reported false-alarm rates 72–99%);
blind-navigation systems already ship suppression durations, concurrent-announcement caps and
priority queues.

| Candidate | Novel? | Verdict |
|---|---|---|
| "We measured detector command jitter" | **No** | Detection-stability metrics are prior art |
| "We added a stabiliser / cooldown / earcons" | **No** | The user's own brief already concedes this |
| "Perception jitter ≫ world change, so schedule audio" | **No, and currently unsupported** | See Finding 1. Also = alarm-fatigue literature in a new domain |
| "Dwell rule D = α·τ" | **Weak** | A design heuristic, not a result. α was chosen, not derived |
| **τ/coverage impossibility result** | **Yes, narrowly** | See below — this is the strongest defensible claim |
| **Leakage-corrected re-evaluation of a public dataset** | **Yes, and underrated** | See below |

### A1. The strongest defensible technical claim — the τ/coverage impossibility result

From `ablation.json`, baseline arm `[MEASURED]`:

| Config | utterances/s | completion | coverage (runs announced) |
|---|---|---|---|
| raw, no governor, sentence | 5.80 | **1.1%** | 100% |
| stabiliser, no governor, sentence | 1.93 | 6.9% | 100% |
| raw, **governor**, sentence | 0.07 | 100% | **12.6%** |
| stabiliser, governor, sentence | 0.20 | 100% | **41.4%** |
| stabiliser, governor, **earcon** | 1.40 | **100%** | **100%** |

This is a clean, internally consistent, single-source result: **no scheduling policy recovers both
completion and coverage for a 1631 ms utterance. Only shortening τ does.** Scheduling trades one for
the other; encoding removes the trade. That is a real finding, it is measured on one consistent
dataset, and it does not depend on the broken cross-dataset comparison.

Its limit: it is close to obvious once stated, and it is measured on one 15 s clip.

### A2. The most publishable asset in the project — and it is not the audio work

The dataset audit. `[MEASURED]`

- DashCam / Roboflow Universe v14, 7,074 images, a **public** dataset other people train on
- 99.4% of valid/test images come from recordings also present in train
- 18 pixel-identical groups straddle splits; 1,401 cross-split near-duplicate pairs
- Leakage-corrected performance: **mAP50 0.4633 → 0.0801**, a **5.8× collapse**

That is a concrete, reproducible, community-useful negative result about a dataset that is
actively used. It is more valuable and far harder to attack than the audio framing, because it
requires no user study, no field data, and no contested novelty argument.

**Recommendation:** make the paper primarily an **evaluation-integrity + deployment-constraint
study**, with the τ/coverage result as the second contribution. Do not lead with jitter.

## B. Weak enough to threaten acceptance

1. Cross-road detector performance: mAP50 **0.0801**, recall **0.1392** `[MEASURED]`
2. The confounded jitter comparison (Finding 1)
3. Effective n≈2 on the clean splits (Finding 3)
4. Unverified 600 ms frame interval (Finding 2)
5. Dashcam (vehicle) data for a pedestrian system — domain mismatch, acknowledged and unfixed
6. No user study
7. One seed
8. α chosen post hoc (`REVIEWER_ATTACK.md` R6, self-assessed "partially standing")

## C. Fatal vs acceptable

**Fatal if unfixed:**
- The confounded jitter claim (B2) — it is checkable in 60 seconds from a JSON file
- Statistical invalidity of split comparisons (B3)
- Presenting a 0.08 mAP50 detector as a working assistive aid (B1 *framed as success*)

**Acceptable as honest limitations:**
- No user study — if the paper claims no usability result
- Dashcam domain gap — if scoped explicitly and not generalised
- One seed — if variance is reported some other way (per-drive bootstrap)
- Weak detector — **only** if the paper's thesis is *"this is why it is weak"*, not *"it works"*

**The single framing decision that determines survival:** a 0.08 mAP50 pothole detector cannot be
presented as a deployable aid for blind users. It can be presented as *evidence that the current
public-dataset pipeline does not produce deployable detectors*. The first framing gets rejected on
safety grounds; the second is a legitimate contribution.

## D. Mandatory experiments

**E1. Matched-rate churn re-measurement.** *Blocks the entire audio contribution.*
- **Question:** at identical sampling rate on identical sequences, does detector command churn exceed ground-truth churn?
- **Hypothesis:** yes at fine sampling (≤120 ms), converging to parity at 600 ms.
- **Setup:** run the detector over the 25 labelled sequences. Score detector churn and GT churn at the *same* interval. Sweep interval ∈ {40, 80, 120, 200, 400, 600} ms. Report `excess_change_factor` per interval with per-sequence variance.
- **Metrics:** changes/s (GT vs detector), excess factor, A→B→A reversals/s within 2–3 sample windows, all with n=25 mean ± std and a paired test.
- **Interpretation:** if excess > 1 at fine sampling with CI excluding 1 → the jitter claim is rescued, correctly scoped. If excess ≈ 1 at all intervals → **delete the jitter contribution entirely** and pivot to A1 + A2.
- **Objection addressed:** "your 36× is a sampling artefact."
- **Blocker:** the 25 sequences are at an inferred 600 ms. If they cannot be resampled finer, E1 is impossible on this data and you need E2.

**E2. Verify the frame interval.** *Blocks E1 and all τ conclusions.*
- Recover true capture rate from source video/EXIF/Roboflow export metadata, or obtain any continuous clip with known fps and per-frame guidance labels.
- If unverifiable: every temporal claim must carry an explicit sensitivity analysis over interval ∈ [100 ms, 1 s].

**E3. Per-drive metrics with bootstrap CIs.** *Blocks every model comparison.*
- Report mAP50 **per drive** (7 values), plus bootstrap-over-drives 95% CI.
- **Pass/fail for any model A vs B claim:** CIs must not overlap. Given drive sizes `[529,148,…]`, expect very wide CIs — that is the honest result.

**E4. Grouped 5-fold CV over drives.** The only way to get usable power from 45 drives.
- 45 drives → 5 folds of 9. Report mean ± std across folds.
- This replaces the single 7-drive test set as the headline number.

**E5. Untouched final test.** One evaluation, after model selection is frozen. Pre-register the model choice in writing before running it.

**E6. Controlled latency benchmark.** Resolves the 31.9 / 48.8 / 107.2 / 155–195 / 255 ms spread.
- Fixed hardware, GPU idle (`latency.json` is contaminated — its own metadata says `concurrent_gpu_training: true`), 3 repeats, report median + p95 + across-run range.
- `latency_model_compare.json` already has the clean protocol: 31.88 ms, GPU idle `[MEASURED]`. Extend it to the dual-model path.

## E. Useful but optional

- **E7. Unified vs dual detector** (already designed). Answers a real architecture question, but does not address any fatal weakness. Run only if Phase 1 finishes early.
- **E8. Larger backbone sweep** (YOLOv8s/m). Only meaningful if it moves cross-drive mAP materially.
- **E9. Earcon listening test** (does a listener decode the earcon correctly?). Cheap, adds real human data without a full blind-user study.

## F. Implementation improvements worth making

- Fix the runner: `>` → `>>` for logs, and remove `rm -rf` on failure (it destroyed the epoch-92 run and its evidence). **Do not touch while training is live.**
- Checkpoint archival: copy `best.pt` + `results.csv` to a timestamped path on every improvement.
- Single deterministic evaluation entry point that emits per-drive metrics by default.

## G. Stop working on

- Path Memory experiments (simulated; see T)
- Frontend/UI polish — zero scientific value
- Any further single-video audio analysis — `sample_video.mp4` is exhausted and cannot support the claim
- Tuning α further — post-hoc tuning is already a standing objection

## H. Remove from the paper

- The 0.16 vs 5.73 "36×" table — **the highest-risk object in the project**
- Any use of the deleted batch-16 0.1036 result
- Contaminated metrics presented without the word "leaked" adjacent
- Path Memory from the contribution list (keep in system description only)
- Any claim of "first" anything

## I. Future work

Path Memory; blind-user field study; pedestrian-height dataset; on-device deployment.

## J. Must be measured from scratch

Matched-rate churn (E1); true frame interval (E2); per-drive variance (E3); clean latency incl. dual-model (E6); τ for the actual deployed TTS voice on the actual device.

## K. Metrics to report

- **Detector:** per-drive mAP50, mAP50-95, precision, recall, F1; bootstrap CI over drives; grouped-CV mean ± std; PR curve at the deployed operating point (conf 0.35).
- **Both** leaked-split and clean-split numbers, side by side, with the ratio — this is a contribution, not an embarrassment.
- **System:** per-stage latency median/p95/range, GPU idle, 3 repeats.
- **Audio:** utterances/s, completion %, coverage %, staleness %, and validity vs ground truth.

## L. Baselines

Detector: YOLOv8n on leaked split (to quantify inflation); YOLOv8n on clean split; a larger backbone; the general YOLO11n (to show it reports zero potholes — `detector_roles.json` already has this, 307 GT potholes → 0 reported `[MEASURED]`).
Audio: speak-on-every-change; fixed cooldown; stabiliser only; governor only; stabiliser+governor+earcon.

## M. Ablations

Already have the 2×2×2 factorial `[MEASURED]`. Add: sampling-interval sweep (E1), α sweep reported as a *curve* not a chosen point, and encoding ladder (tone/word/sentence).

## N. Statistical validation

Bootstrap over drives for all detector claims; paired test across the 25 sequences for audio claims; report n, mean, std everywhere; no single-number comparisons.

## O. Real-time validation

E6, plus an end-to-end wall-clock trace from frame capture to audio onset on the real deployment, not a replay harness.

## P. Audio mechanism validation

E1 first. If E1 fails, the audio contribution reduces to A1 (the τ/coverage impossibility), which is
still defensible but must be scoped to "on this clip, under this rule".

## Q. Addressing poor cross-road generalization

Ranked by expected value:
1. **More training drives.** Already evidenced: 0.0417 → 0.0801 by adding drives `[MEASURED]`. Strongest known lever. Get more drives — other public pothole sets, merged with drive-level dedup.
2. **Larger backbone.** Cheap to test, unknown payoff.
3. **Stronger augmentation.** `v2_antioverfit` is testing exactly this. Wait for it.
4. **Accept and reframe.** See C.

## R. Keep YOLOv8n, go larger, or redesign?

Keep YOLOv8n **as the deployed model** — latency is not the bottleneck (31.9 ms CPU `[MEASURED]`;
audio is 167–1631 ms). Test YOLOv8s once for the paper to show capacity is not the limiting factor.
`[HYPOTHESIS]` The bottleneck is data diversity (45 drives, one city, vehicle viewpoint), not
architecture. A redesign is unjustified until that is tested.

## S. Two detectors or unified?

**Keep two, for now.** `detector_roles.json` establishes the label spaces are disjoint and the
general model reports 0/307 potholes `[MEASURED]` — so two models is *justified*, though not proven
*optimal*. Run E7 if time permits. This is not a fatal issue either way; do not let it consume Phase 1.

## T. Path Memory — future work?

**Yes.** Its three headline experiments declare `"data": "SIMULATED"` in their own metadata.
Keeping it as a contribution invites a reviewer to find that string. Describe it as an implemented
component, evaluate nothing, claim nothing.

## U. What a reviewer attacks first

In order: (1) opens `command_churn_*.json`, sees `excess_change_factor: 0.86`, and rejects;
(2) sees mAP50 0.08 and asks how this is an assistive aid; (3) sees n=7 drives with one at 49%;
(4) sees "INFERENCE" on the frame interval; (5) asks where the blind users are.

## V. Evidence that neutralizes each

(1) E1 with matched sampling, or removal of the claim. (2) Reframe as evaluation-integrity study.
(3) E3 + E4. (4) E2 or explicit sensitivity analysis. (5) Scope the claim; state no usability result.

## W. Minimum defensible submission

E1, E2, E3, E5, E6 + honest reframing + removal of the 36× table. Target: workshop or regional
IEEE track. This is achievable in ~2 weeks.

## X. Strongest version

Add E4, E7, E9, more training drives (Q1), and a small sighted-listener study. ~5–6 weeks.

---

# PART 2 — DEPENDENCY GRAPH

```
   [current v2_antioverfit training  — DO NOT TOUCH]
                    |
                    v
   E2 (verify frame interval) ------> E1 (matched-rate churn)
                    |                        |
                    |                   PASS | FAIL
                    |                        |     \
                    |                        v      v
                    |            keep jitter    DELETE jitter claim
                    |            (scoped)       pivot to A1 + A2
                    v                        \      /
   E3 (per-drive CI) -> E4 (grouped CV) ------> model frozen
                    |                              |
                    v                              v
   E6 (clean latency)                        E5 (untouched test, ONCE)
                    \                              /
                     ------------> PAPER ---------
```

Hard rule: **E5 runs exactly once, after the model is frozen in writing.**

---

# PART 3 — PHASES

## PHASE 0 — DO NOT TOUCH CURRENT TRAINING

**Objective:** let `v2_antioverfit` (batch 8) finish uncorrupted.
**Tasks:** none. Do not edit `run_training_v2.sh`, the runs dir, or the trainer while PID 18188 lives.
**Pass/fail:** run reaches natural termination (rc=0) or early-stop; `train_meta_v2_antioverfit.json` is written.
**Note:** if it crashes again, the runner will `rm -rf` it — the evidence will be destroyed a second time. Accept this for now; fix in Phase 2.
**Dependencies:** none. Blocks Phase 1.

## PHASE 1 — MODEL / DATA

**Objective:** produce a statistically defensible detector number, whatever it turns out to be.
**Tasks:** E3 (per-drive + bootstrap), E4 (grouped 5-fold CV), compare `v2_default` vs `v2_antioverfit` *with CIs*, optionally E8/E7.
**Files:** `research/eval/eval_detector.py` (add per-drive output), `research/training/cross_validate.py`.
**Metrics:** per-drive mAP50/50-95/P/R; bootstrap 95% CI; CV mean ± std.
**Pass/fail:**
- GO for "working detector" framing: CV mAP50 ≥ 0.30 **and** recall ≥ 0.40. `[HYPOTHESIS: unlikely]`
- Otherwise → mandatory reframe to evaluation-integrity study.
**Dependencies:** Phase 0.

## PHASE 2 — REAL-TIME SYSTEM

**Objective:** one latency number that survives scrutiny.
**Tasks:** E6; fix the runner (`>>`, remove `rm -rf`, archive checkpoints).
**Files:** `research/experiments/latency.py`, `run_training_v2.sh`.
**Metrics:** per-stage median/p95, across-run range, GPU idle, n=3.
**Pass/fail:** across-run spread < 20% of median; contaminated `latency.json` retired.
**Dependencies:** Phase 0 (GPU must be idle).

## PHASE 3 — AUDIO RESEARCH

**Objective:** settle whether the jitter claim exists.
**Tasks:** E2 then E1. Report `excess_change_factor` as a *function of sampling interval*, n=25, mean ± std, paired test.
**Files:** `research/experiments/command_churn.py`, `jitter.py`.
**Pass/fail:** excess factor > 1 with CI excluding 1 at ≤120 ms → keep, scoped. Otherwise → delete claim, pivot to A1.
**Dependencies:** Phase 2 (clean timing).

## PHASE 4 — NOVELTY VALIDATION

**Objective:** confirm the surviving contribution is not prior art.
**Tasks:** targeted search on the *final* claim wording; write a positioning paragraph naming the closest 3 works and the exact delta.
**Pass/fail:** you can state the delta in one sentence that a reviewer cannot answer with "that is just X".
**Dependencies:** Phase 3.

## PHASE 5 — INTEGRATION

**Objective:** freeze. Pre-register model + claims in writing. Then E5, once.
**Pass/fail:** `REPRODUCIBILITY.md` lets a third party regenerate every number.
**Dependencies:** Phases 1–4.

## PHASE 6 — PAPER

**Objective:** write to the evidence that exists.
**Tasks:** new title matching findings; remove the 36× table; present leaked and clean metrics side by side; limitations unsoftened.
**Pass/fail:** every number traces to a JSON in `research/results/`; zero `[[NEEDS INPUT]]` markers.
**Dependencies:** Phase 5.

## PHASE 7 — FINAL REVIEW

**Objective:** adversarial pass.
**Tasks:** re-run `REVIEWER_ATTACK.md` against the final draft; verify every citation by opening it; confirm no contaminated metric is unlabelled.
**Pass/fail:** no attack in the list is rated "fatal, standing".

---

# THE 10 THINGS THAT COULD STILL GET THIS PAPER REJECTED

1. **`excess_change_factor: 0.86` sits in a committed JSON and contradicts the paper's central claim.** A reviewer needs one `grep`.
2. **Cross-road mAP50 0.0801, recall 0.1392** presented as an assistive aid for blind users — a safety-critical framing failure.
3. **Effective n≈2** on the clean splits; one drive is 49% of validation. No model comparison is currently significant.
4. **The 600 ms frame interval is labelled `"INFERENCE"`** in the project's own metadata; all temporal conclusions scale with it.
5. **Dashcam/vehicle data for a pedestrian system** — acknowledged, unfixable with current data.
6. **No user study**, in a field where reviewers expect one.
7. **α = 0.75 chosen after seeing results**; the dwell rule is a heuristic presented as a derivation.
8. **One seed**, and the second arm's best checkpoint was destroyed by the runner.
9. **Novelty is prior art** — detection-stability metrics and alarm-fatigue literature already cover the framing.
10. **`latency.json` is self-declared contaminated** (`concurrent_gpu_training: true`) yet its numbers circulate.

# THE 10 PIECES OF EVIDENCE THAT WOULD MAKE THE PAPER HARD TO ATTACK

1. **Matched-rate churn curve** (E1): excess factor vs sampling interval, n=25, mean ± std — kills the confound whichever way it resolves.
2. **Leakage quantification on a public dataset**: 0.4633 → 0.0801, 5.8×, with the audit reproducible. Community-useful and unattackable.
3. **Grouped 5-fold CV over 45 drives** with mean ± std, replacing the 7-drive point estimate.
4. **Per-drive metrics with bootstrap CIs**, including the honest admission that CIs are wide.
5. **Verified frame interval**, or an explicit sensitivity analysis over [100 ms, 1 s].
6. **Clean latency protocol**: GPU idle, n=3, median + p95 + range, dual-model path included.
7. **The τ/coverage impossibility table** — internally consistent, single-source, and it shows scheduling *fails* where encoding succeeds.
8. **`detector_roles.json`**: 307 ground-truth potholes, 0 reported by the general model — a crisp, unarguable architecture justification.
9. **Pre-registered model selection** with a single untouched test evaluation.
10. **A limitations section that states the detector is not deployable** — this converts the largest attack into a stated scope.

---

# READINESS ESTIMATES

Not predictions of acceptance. Estimates of defensibility.

| State | Readiness | Reasoning |
|---|---|---|
| **Today** | **3 / 10** | Central claim is confounded and refuted by the project's own matched data; model comparisons lack power |
| **After minimum plan (W)** | **6 / 10** | Honest, internally consistent, statistically valid. Novelty modest. Workshop / regional track |
| **After strongest plan (X)** | **7.5 / 10** | Adds power and human data. Ceiling still set by the domain gap and the absent blind-user study |

I will not estimate above 7.5 without pedestrian-viewpoint data and a user study. Those two gaps are
structural, not writing problems.

---

# THE ONE DECISION THAT MATTERS MOST

The project currently claims *"we built an assistive navigation system and discovered perception
jitter saturates the audio channel."* The evidence supports neither half: the detector does not
generalize (0.08 mAP50) and the jitter claim is confounded (0.86 excess factor).

The evidence *does* support: *"leakage-corrected evaluation shows public pothole datasets do not
yield road-generalizing detectors, and the audio channel imposes a τ/coverage trade that encoding —
not scheduling — resolves."*

That is a smaller paper. It is also true, and it is the one that survives review.
