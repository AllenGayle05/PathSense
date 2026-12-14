# SYSTEM_VALIDATION.md — real-time pipeline audit

Phase 5. Measurements come from the **application** environment (CPU torch
2.9.1, no CUDA), which is what the deployed system runs; quoting GPU numbers
would overstate real-world speed.

---

## 1. Stage latency — and an unresolved 3.4x spread

Real video, 375 frames, 1280x720, deployed thresholds (conf 0.35, iou 0.45,
imgsz 640), CPU torch 2.9.1.

**The same quantity has been measured three times with very different results,
and this must be reported rather than resolved by choosing the convenient one:**

| Measurement | Detector mean | Conditions | Artefact |
|---|---|---|---|
| A | **31.9 ms** (31.4 FPS) | GPU idle, 5 warm-up frames discarded | `latency_model_compare.json` |
| B | **48.8 ms** (19.3 FPS end-to-end 51.8) | earlier run, conditions not fully recorded | `paper/data/benchmark_results.json` |
| C | **107.2 ms** | **concurrent GPU training job** — flagged in its own output | `latency.json` |

C is explained: `concurrent_gpu_training: true` is recorded in the artefact
precisely so the inflated number cannot be quoted by accident. **The A/B gap of
1.5x is not explained.** Plausible causes are CPU thermal/turbo state on a
laptop, background load, or a methodology difference in what the timer
encloses. Until a controlled repeat is run under identical conditions, **the
paper must quote a range, not a point estimate**, and must state that the
measurement varies with machine load.

Other stages, all sub-millisecond and load-insensitive:

| Stage | Mean | Median | p95 |
|---|---|---|---|
| Stabiliser (association + hold) | 0.93 ms | 0.92 | 1.55 |
| Guidance rule | 0.03 ms | 0.03 | 0.04 |
| Speech governor | 0.01 ms | 0.01 | 0.01 |

**Outstanding action:** re-measure A and B under identical, recorded conditions
(no GPU job, fixed power plan, repeated cold and warm) before the paper quotes
any single latency figure.

## 2. The finding that matters — and it survives the spread

| | |
|---|---|
| Whole compute chain | 33–52 ms depending on load |
| Speaking one sentence | **1631 ms** |
| Playing one earcon | **167 ms** |

**Computation costs a few percent of what it costs to say the result — between
about 3% and 6% depending on which latency measurement is used.** The
conclusion is unchanged across the entire measured range, which is why the
unresolved spread above weakens reproducibility but not the argument. Every
stage after the detector is sub-millisecond, so optimising them is pointless.

## 3. Command dynamics (`research/results/jitter.json`)

| Quantity | Baseline rule | Urgency rule |
|---|---|---|
| Command changes /s @25 fps | **5.73** | 6.00 |
| Median command run | **80 ms** | 80 ms |
| A→B→A reversals within 80 ms | 26 (1.73/s) | 30 (2.00/s) |
| Change rate @ 600 ms sampling | 0.87 /s | 1.00 /s |

Ground truth, measured separately on 25 labelled sequences, changes the command
**0.16 times/s**. The gap is perception jitter: the change rate collapses
monotonically as the sampling interval grows, and reversals complete far faster
than any real hazard geometry can change.

## 4. Functional test suites — all passing

Run against a live server (`uvicorn backend.app:app`).

| Suite | Result |
|---|---|
| `backend/eval/test_guidance_matrix.py` | **44 / 44 pass** |
| `backend/eval/test_end_to_end.py` | **62 / 62 pass** |

These cover the scenarios listed for this phase: empty road, pothole present,
pothole left / centre / right, person, bus/vehicle, multiple hazards, the
general detector running alongside the pothole model, and Path Memory record
creation, matching, decay, export and maintenance.

### Root cause found and fixed: R3 "pothole centre"

Two checks were failing. Investigation showed **the system was right and the
test was wrong**, so the test was fixed and the guidance rule left alone.

The test pasted a photograph of road surface at the centre of the frame and
asserted the result must be *"pothole ahead"*. But pasting the **patch**
centrally does not put the **pothole** centrally — the pothole sits wherever it
was in the source photograph. Probing the live endpoint showed the detected box
at x = 537–596 in a 1280-wide frame, centre **566 = 44.3% of width**, which is
genuinely left of the centre line at 640. The guidance rule assigns a zone by
whether the box straddles the camera centre (`backend/utils/guidance.py`), so
*"Pothole on the left. Move right."* was the correct instruction.

The fix calibrates the placement: the centre case now detects the pothole,
shifts the patch by the measured offset so the hazard actually straddles the
centre line, and re-tests. With the hazard genuinely centred the system returns
*"Pothole ahead. Stop."* — confirming the rule was correct throughout.

**No detection threshold was changed and no rule was loosened to make a test
pass.**

## 5. Previously reported symptoms — status

| Symptom | Status |
|---|---|
| Missed potholes / late detection | Explained by detector recall, and it is worse than previously stated. **Within-road** recall (unseen frames, roads seen in training) is 0.4279. **Cross-road** recall — new roads — is **0.1392** (`v2_default` on 1,079 drive-disjoint images). On an unfamiliar road the detector misses roughly six of every seven pothole instances. This is a model and data-domain limitation, not a pipeline bug, and it is the single most important caveat on the whole system. |
| Stale pothole boxes | The stabiliser holds tracks past their last observation by design (`HOLD_SECONDS`); this trades staleness for flicker suppression, and §3 shows the flicker it suppresses is real and severe. |
| Command instability / rushed speech | **Root-caused in §3**: 5.73 command changes/s against a world rate of 0.16/s. §6 shows which mechanism fixes it. |
| Person / dog / clothing misclassification | The general detector (`yolo11n.pt`) is loaded on demand; `/status` reports `coco_loaded: false` until first use. Case 7 of the guidance matrix passes: a street scene yields `['bus','person']` with no spurious pothole. **Not further investigated — no labelled data for these classes exists in this project, so any claim about their accuracy would be unmeasured.** |

## 6. What actually fixes the instability (factorial ablation)

`research/results/ablation.json`, baseline rule, real video. Each mechanism
varied independently rather than in a fixed cumulative order.

| stabiliser | governor | encoding | cmd changes | utt/s | completed | coverage |
|---|---|---|---|---|---|---|
| raw | none | sentence | 86 | 5.80 | 1.1% | 100% |
| raw | none | earcon | 86 | 5.80 | 23.0% | 100% |
| raw | governor | sentence | 86 | 0.07 | 100% | **12.6%** |
| raw | governor | earcon | 86 | 0.80 | 100% | 79.3% |
| stabilised | none | sentence | 28 | 1.93 | 6.9% | 100% |
| stabilised | none | earcon | 28 | 1.93 | **79.3%** | **100%** |
| stabilised | governor | sentence | 28 | 0.20 | 100% | **41.4%** |
| **stabilised** | **governor** | **earcon** | 28 | 1.40 | **100%** | **100%** |

**The stabiliser is the dominant mechanism** — it cuts command changes 86 → 28
and lengthens the median stable command from 80 ms to 360 ms (4.5x). The
encoding makes scheduling affordable. The governor supplies only the last
increment: stabiliser + earcon alone already reach 79.3% completion at full
coverage.

The rule that explains every row (`research/results/dwell_rule.json`): the
governor gates on a dwell requirement `D = alpha * tau`, so it is free only when
`alpha * tau` is shorter than the typical stable command lifetime. At
alpha = 0.75 against a 360 ms median: sentence `D/run = 3.40`, word 2.71,
earcon 0.35 — exactly the rows where coverage collapses to 41.4% and 12.6%
versus the one where it costs nothing.

## 7. Honest scope of this phase

* All latency figures are single-machine, CPU, one video.
* Detector recall is measured on dashcam stills, not on pedestrian-height video.
* No measurement of end-to-end latency including browser audio playback start;
  τ is the *file* duration of the rendered token, which bounds delivery but
  does not include client-side scheduling jitter in the browser.
