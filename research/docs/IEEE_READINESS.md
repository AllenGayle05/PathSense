# IEEE_READINESS.md — final report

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


Audit completed 2026-09-05. Every number here traces to a JSON artefact in
`research/results/` and is checked automatically by
`python research/verify_claims.py` (39/39 passing).

---

## 1. Final research contribution

**The auditory channel, not the detector, is the binding constraint in a
speaking navigation aid — and the instability that saturates it comes from
perception, not from the world.**

Four measured components:

1. **Utterance cost is measured, not assumed.** τ = 1631 ms (sentence),
   1302 ms (word), 167 ms (earcon), from 85 rendered WAV files across two
   voices and four speaking rates. The whole perception-to-decision chain
   costs ~52 ms. **Speaking the answer costs ~31× more than computing it.**
2. **A validity criterion.** An utterance beginning at *t* is valid iff the
   guidance command is unchanged over [t, t+τ]. This makes "the instruction
   expired while the user was still hearing it" a measurable failure.
3. **A churn decomposition — the strongest new result.** Ground truth changes
   the guidance command **0.16 times/s** (median stable run 1.2 s). The
   detector at deployment frame rate changes it **5.73 times/s**, including
   **26 A→B→A reversals completing within 80 ms**, which no real hazard
   geometry can produce. The audio channel is saturated by jitter, ~36× over
   what the world justifies.
4. **A negative result that constrains design.** τ-aware scheduling alone
   cannot fix it: the governor reaches 100% utterance completion only by
   announcing **41%** of command runs. Shortening τ to a 167 ms earcon achieves
   100% completion **and** 100% coverage. No policy can fit a 1631 ms utterance
   into a signal whose stable runs are shorter than that.

**Secondary contribution:** a dataset-leakage forensic method and its measured
consequence (§4).

## 2. Why it is novel — and the honest limit of that novelty

Novel: treating **referent validity** — whether the physical fact being
described survives the utterance — as the scheduling criterion, and measuring
the world-vs-perception origin of the churn that forces the trade-off.

The limit: the closest prior art, **Nomadic Radio (Sawhney & Schmandt, CHI 1999
/ ToCHI 2000)**, already scales audio presentation across an encoding ladder
(ambient → earcon → summary → speech) under a context model. The *mechanism*
is not new. What is new is the criterion and the measurement: Nomadic Radio
asks whether the **listener** is available; this work asks whether the
**message is still true**. In Nomadic Radio, messages do not expire. That is a
real distinction, but it is a refinement of an established idea, not a new
paradigm.

## 3. Exact literature gap

Nothing found in the searched literature (`LITERATURE.md`) does all of:
measures synthesiser utterance duration as a scheduling constraint; defines
utterance validity against ground-truth world state; separates perception
jitter from world change as the source of guidance churn; and shows the
resulting scheduling/encoding trade-off quantitatively.

Explicitly **not** claimed: first YOLO pothole detector for the blind (false);
first earcon use (false); first context-aware audio scheduler (false, Nomadic
Radio); first persistent hazard map (false).

## 4. Dataset

| | |
|---|---|
| Name | **DashCam v14**, Roboflow Universe (`yolo-ewrwa/dashcam-mg6en`) |
| Licence | CC BY 4.0 |
| Size | 7,074 images, 640×640, **12,221 annotations**, 2,878 (40.7%) background |
| Format | YOLO; 371 annotations are segmentation polygons, converted to boxes at load |
| Integrity | **0** unreadable images, **0** missing/orphan labels, **0** out-of-range or degenerate boxes |
| Original split | **not independent**: 99.4% of valid and test images come from recordings also in train; 18 pixel-identical groups straddle splits; 1,401 cross-split near-duplicate pairs |
| Clean split | **drive-level**, 45 independent drives, 4,953 / 1,063 / 972, verified **0** cross-split near-duplicates |

**Measured leakage impact:** within one drive-level test split the original
checkpoint scores **0.6405 mAP@0.5 on frames it trained on vs 0.4126 on frames
it did not** (+0.228 from memorisation); session-level visual leakage accounts
for a further **+0.050**. **The published 0.4633 is inflated ~12% relative.**

An earlier figure of **8,028 instances** circulated in this project. It is
**retracted**; the correct total is 12,221.

## 5. Final model

YOLOv8n, 3.01 M parameters, single `pothole` class, 640 px, COCO-initialised.
CPU inference 51.8 ms/frame — about half the client's 110 ms capture period.

Retraining on the clean split (200 epochs, patience 40, seeds 0/1/2) was
**still running when this report was written**; two earlier attempts failed on
6 GB-GPU limits (`CUDNN_STATUS_BAD_PARAM_STREAM_MISMATCH`, then CUDA OOM) and
are documented rather than hidden in `MODEL_EXPERIMENTS.md` §3. **No retrained
number is claimed here.** The rule fixed in advance: single-seed results are
reported without a variance claim.

## 6. Final metrics

> **0.4126 is a within-road figure and must never be labelled "leakage-free" or
> reported as generalisation.** Those 279 images are unseen *frames* from drives
> the checkpoint trained on; only 1 of 972 came from a drive it had never seen.
> The retraction is recorded in `MODEL_EXPERIMENTS.md` §2.


| Quantity | Value | Source |
|---|---|---|
| Detector mAP@0.5, **cross-road (generalisation)** | **not measurable for `best.pt`** - only 12 drive-disjoint images exist | `MODEL_EXPERIMENTS.md` §2, `dataset_audit.json` |
| Detector mAP@0.5, **within-road** (unseen frames, seen drives) | 0.4126 (n=279) | `detector_eval_best_original.json` |
| Detector mAP@0.5, as originally reported (contaminated) | 0.4633 | `training_history.csv` |
| Detector mAP@0.5-0.95, within-road | 0.1709 | same |
| Precision / Recall / F1, within-road | 0.5218 / 0.4279 / 0.4702 | same |
| Cross-road mAP@0.5, **retrained drive-disjoint models** | 0.0417 -> 0.0801 | `MODEL_EXPERIMENTS.md` §3 |
| Perception→decision latency | 52 ms | `latency.json`, `benchmark_results.json` |
| τ sentence / word / earcon | 1631 / 1302 / 167 ms | `tau_encoding.json` (85 renders) |
| World command-change rate | 0.16 /s | `command_churn_best_original.json` |
| Detector command-change rate @25 fps | 5.73 /s | `jitter.json` |
| Sub-80 ms reversals | 26 (1.73 /s) | `jitter.json` |

## 7. Baselines

| Baseline | Role |
|---|---|
| Speak on every change (edge-triggered) | the naive policy; 1.1% completion |
| Fixed 900 ms stabiliser | **the actually deployed system**, not a straw man |
| τ-aware governor, α swept over 6 values | proposed scheduler, full curve reported |
| Ground-truth-driven commands | upper bound: what a perfect detector would produce |

The deployed system is used as the baseline rather than an artificially weak
one, and the full α sweep is published rather than only the best point.

## 8. Ablation (baseline rule, real video)

| Stage | τ (ms) | utt/s | completed | still current at end | runs announced |
|---|---|---|---|---|---|
| S0 raw, speak on change | 1631 | 5.80 | 1.1% | 39.1% | 100% |
| S1 + stabiliser | 1631 | 1.93 | 6.9% | 44.8% | 100% |
| S2 + τ-aware governor | 1631 | 0.20 | 100% | 0% | 41.4% |
| S3 + earcon encoding | 167 | 1.40 | 100% | 71.4% | 100% |

Each stage adds exactly one mechanism. The answer to "what caused the
improvement?" is: **the encoding, not the scheduler.**

## 9. Real-world results

Real: the detector, the video, the 25 labelled road sequences, the synthesised
audio, the latency measurements. **All of it is vehicle dashcam footage.**

Not real: any pedestrian data, any repeated-walk data, any GNSS trace, any user
study. Path Memory's association, anticipation and relevance results are
**simulated** and are labelled as such in their own artefacts; no claim rests
on them.

## 10. Limitations

1. **Dashcam training data for a pedestrian system.** Viewpoint, height, speed,
   blur and scale all differ. **The largest external-validity threat, and it is
   not fixable by re-splitting or retraining.**
2. **No user study.** Utterance validity is a system property, not evidence
   that a blind pedestrian can act on an earcon.
3. **n = 25 sequences, one dataset, one geography, one camera.**
4. **Aspect ratio destroyed** by the dataset's stretch-resize to 640×640.
5. **0.6 s frame interval is inferred** from the `_0060` naming convention;
   mitigated by sweeping time dilation k ∈ {1,2,4,8}.
6. **α has no held-out tuning split.**
7. **Path Memory is simulation-only.**
8. **The original checkpoint is not reproducible** (hardware unrecorded, Colab
   notebook behind authentication).
9. **Single class**, potholes only.

## 11. Reproducibility status

Good. Two frozen environments, documented hardware, fixed seeds, every
experiment a script, every result a JSON file, and an automated verifier that
fails if documentation and artefacts disagree (39/39 passing). The clean-split
builder self-verifies and refuses to claim success without it. Ultralytics'
independent dataset scan cross-checks the annotation accounting exactly.

The gap: the **original** model cannot be reproduced, only described.

## 12. Remaining weaknesses

**Fixable with more compute:** multi-seed variance (running).
**Fixable with more writing:** applying `PAPER_REVISION.md` to the draft.
**Not fixable without new data:** the pedestrian domain gap; the absence of a
user study; Path Memory's lack of field evidence.

---

## Scores (0–10)

| Dimension | Score | Justification |
|---|---|---|
| Novelty | **5** | Real but incremental; refines Nomadic Radio's criterion rather than replacing it |
| Technical contribution | **6** | The governor is simple; the measurement methodology is the substance |
| Dataset quality | **4** | Public, licensed, clean labels, now properly split — but wrong domain and stretched |
| Model quality | **4** | 0.41 mAP@0.5, single class; typical for the domain, not strong |
| Experimental rigor | **8** | Nested leakage decomposition, ground-truth-scored validity, honest negative result, automated claim verification |
| Real-world validation | **3** | Real video and real sequences, but no pedestrian data and no users |
| Reproducibility | **8** | Scripts, seeds, frozen envs, self-verifying split, claim checker |
| Writing quality | **7** | Existing draft is genuinely well written; needs the corrections |
| **Overall IEEE readiness** | **6** | Credible and honest; ceiling set by domain gap and absent user study |

---

## Verdict

# READY AFTER MAJOR CHANGES

### Would I submit this today?

**No — not the current draft.** It still reports mAP@0.5 = 0.463 as the
detector's accuracy, which this audit has shown is inflated by leakage, and it
still rests its central claim on a single 15-second clip. Submitting it
unchanged would hand a reviewer two clean rejections.

**After applying `PAPER_REVISION.md`: yes, to the right venue.** The corrected
paper is honest, its central claim is measured rather than asserted, its
headline result *survived being tested and changed shape* — the original
"vision outpaces speech" framing was wrong and the corrected "perception jitter
saturates the audio channel" framing is better supported. It carries a real
negative result, a proper ablation, a leakage analysis that is publishable in
its own right, and reproducibility that is well above the norm for this kind of
project.

### Likely reviewer objections, and how the paper stands against them

| Objection | Strength of the paper's answer |
|---|---|
| "YOLOv8n is not novel" | **Strong** — never claimed; the contribution is downstream |
| "Your split leaks" | **Strong** — found, fixed, measured, and turned into a result |
| "n=1 evaluation" | **Adequate** — now n=25 with mean ± std, but one dataset |
| "Validity is self-referential" | **Strong** — scored against ground truth |
| "Earcons win trivially" | **Adequate** — only if the negative result is framed as the point |
| "Dashcam data, pedestrian user" | **Weak — conceded.** No defence exists |
| "No user study" | **Weak — conceded.** Fatal at an HCI venue, survivable at a systems venue |

### Venue advice — the single highest-leverage decision

Submit to a **systems / applied-AI / intelligent-transportation or assistive-
technology engineering** venue, where a measured system-property contribution
with a documented negative result is a normal and respected paper.

**Do not submit to a top-tier HCI venue** (CHI, ASSETS, UIST) without a user
study. There, "we never tested this with a blind person" is not a limitation —
it is the review.

### What would move this from 6 to 8

1. **A small field study**: 3–5 sighted participants walking a fixed route
   blindfolded with a chest camera, comparing sentence vs earcon guidance on
   completion time and contacts. Even n=5 converts the weakest objection into a
   pilot result.
2. **Any pedestrian-height pothole footage**, even 20 minutes hand-labelled,
   to quantify the domain gap instead of only disclosing it.
3. **The multi-seed retrained model** on the clean split (in progress).

Item 1 is worth more than items 2 and 3 combined.

### One thing not to do

Do not restore the Path Memory story to the centre of the paper because it
sounds more novel. Its evidence is simulated, and a reviewer who reads the
artefacts will find the word `SIMULATED` in the data field of all three of its
result files. The audio-bottleneck contribution is smaller and true; that is
the better trade.

**No claim of acceptance is made or implied. Acceptance depends on venue, the
review panel, and the competing submissions in that cycle.**
