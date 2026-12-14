# UNIFIED_DETECTOR_EXPERIMENT.md

Answering the reviewer question **"Why two detectors instead of one?"** with
evidence rather than assertion.

**Status: U1 is DONE. U2 and U3 are DESIGNED, NOT RUN.** No training has been
started for this. Nothing here may be cited as a result until it is run.

---

## The question, stated fairly

A reviewer is right to ask. Two models means two forward passes, two sets of
weights, and a fusion rule. If one model could do both jobs, the two-model
design would be unjustified complexity. **The honest position is that this must
be measured, and the measurement could go against us.**

---

## U1 — Capability matrix (DONE, no training required)

`research/experiments/detector_roles.py` → `research/results/detector_roles.json`

| Finding | Value |
|---|---|
| Pothole model classes | **1** — `['pothole']` |
| General model classes | **80** (COCO) |
| Class overlap between them | **NONE** |
| COCO classes that are road-surface defects | **NONE** |
| Potholes reported by the general model over 133 images containing **307** annotated potholes | **0** |
| What it reported on those same images instead | person 159, car 113, motorcycle 49, truck 26, bicycle 14, bus 6, … |
| Pothole model on a street scene (bus + 4 people) | **no detections** — it cannot name them |

**What U1 settles.** Neither model can be deleted. This is a property of the
**label spaces**, not of thresholds or tuning: the general detector cannot emit
a pothole at any confidence, because no such class exists in it, and the
pothole detector cannot emit `person` for the same reason.

**What U1 does NOT settle.** It does not show that a *third, unified* model
would be worse. That requires training, and that is U2.

---

## U2 — Train a genuinely unified multi-class detector (DESIGNED, NOT RUN)

### Why the obvious blocker is not actually a blocker

The usual answer — "no dataset labels both potholes and people" — is true but
incomplete, and a good reviewer will push past it. The pothole images **are**
real street scenes that contain people and vehicles; they simply are not
annotated for them. Those annotations can be generated.

### Method

1. **Build a unified label set by pseudo-labelling.** Run the COCO model over
   all 6,988 dataset images and keep the classes PathSense actually announces
   (`person, bicycle, car, motorcycle, bus, truck, dog, cat, bench,
   traffic light, stop sign`). Merge those boxes with the **human** pothole
   labels into one multi-class annotation set (`pothole` = class 0, objects =
   classes 1..N).
2. **Reuse the v2 31/7/7 drive split unchanged**, so the comparison is not
   confounded by a different split.
3. **Train YOLOv8n** with the winning configuration from the Phase B ablation,
   identical seed, epochs and patience.
4. **Compare three systems** on the same untouched v2 test split.

### The measurement that actually decides it

Pseudo-labels are **not ground truth**. Scoring the unified model's object
classes against labels produced by the general model measures agreement with
the teacher, not correctness — that comparison is circular and must not be
presented as an object-detection result.

**So the decisive, non-circular question is:**

> Does adding ~11 extra classes degrade pothole detection, measured against the
> **real human** pothole labels?

This is measurable, honest, and directly answers the reviewer. YOLOv8n has only
3.01 M parameters; asking it to carry 12 classes instead of 1 is a real capacity
question, not a rhetorical one.

### Comparison table to produce

| System | Pothole mAP@0.5 (real labels, v2 test) | Object capability | Latency / frame (CPU) | Weights |
|---|---|---|---|---|
| A. Pothole-only (current) | *from Phase C* | none | ~32 ms | 6.2 MB |
| B. Two models (deployed) | same as A | COCO 80-class | ~32 ms + ~32 ms when general runs | 6.2 + 5.6 MB |
| C. Unified multi-class | **to be measured** | 11 pseudo-labelled classes | one pass, ~32 ms | one file |

### Decision rule, fixed in advance

* **If C's pothole mAP is materially lower than A** → the two-model design is
  *justified by capacity dilution*, and we say so with the number.
* **If C matches A and halves latency** → **the reviewer is right**, and the
  paper must say the two-model split is a legacy engineering choice, not a
  justified one. We report that outcome honestly rather than suppressing U2.

Writing the rule down now is what stops this becoming a post-hoc justification.

### Cost

One training run (~1–1.5 h on the RTX 4050) plus ~10 min of pseudo-labelling.
It is the cheapest remaining experiment with a direct reviewer payoff.

---

## U3 — Fusion-cost measurement (DESIGNED, NOT RUN, cheap)

Independently of U2, measure what the two-model design actually costs at
runtime:

* per-frame latency with the general detector **off** vs **on**;
* how often the deployed system actually invokes the general detector (it is
  loaded on demand — `/status` reports `coco_loaded: false` until first use), so
  the amortised cost may be far below 2x;
* whether running both changes pothole detections at all (it should not — they
  are independent forward passes; this is a control).

Cost: minutes, CPU only.

---

## The answer to give a reviewer *today*, before U2 runs

> The two detectors have **disjoint label spaces** — one class versus the COCO
> 80, with zero overlap and no road-surface-defect class in COCO. We verified
> empirically that the general detector reports **none** of 307 annotated
> potholes while correctly reporting the people and vehicles in the same frames.
> A unified model is therefore not a matter of thresholds but would require
> multi-class annotation that no public dataset provides for this domain.
> Detection architecture is not this paper's contribution; the two-detector
> arrangement is an implementation detail of the system under measurement.

That is defensible **and true today**. U2 would upgrade it from "we did not do
this" to "we tried it and here is the number", which is strictly stronger.
