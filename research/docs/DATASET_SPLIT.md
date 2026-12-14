# DATASET_SPLIT.md — leakage-free drive-level splits

Companion to `DATASET_AUDIT.md`, which establishes *why* the shipped split
cannot measure generalisation.

**The original archive and the original split are never modified.** Each split
is written to its own tree, and the verbatim extraction is kept alongside for
reference.

Two splits exist. **v2 is the current one.** v1 is retained because a model was
trained on it and its failure is part of the evidence.

| | v1 (`dataset_clean`) | **v2 (`dataset_clean_v2`) — current** |
|---|---|---|
| Balanced on | images, annotations, positive images | images, annotations, positive images |
| Drive counts | **15 / 20 / 10** (uncontrolled) | **31 / 7 / 7** (hard constraint) |
| Built by | `research/dataset/build_clean_split.py` | `research/dataset/build_grouped_split.py` |
| Result JSON | `research/results/dataset_split.json` | `research/results/dataset_split_v2.json` |

---

## Why v2 exists

A model trained on v1 scored **0.0417 mAP@0.5 on unseen drives** while scoring
0.4117 on its own training drives — a total failure to generalise across roads.
But v1 gave training only **15 of 45 drives**, which confounds two explanations:

* **(a)** the detector cannot generalise across roads, or
* **(b)** 15 road environments is simply too few to learn from.

v2 fixes the drive budget at **31 / 7 / 7** so that (b) is controlled and (a)
can actually be tested. **Drive independence and the drive-count quota are hard
constraints; numerical balance is the objective, not the other way round.**

## Method (v2)

**Split unit: the drive.** Sessions are chained into a drive when consecutive
start times fall within **600 s**. The recorder wrote continuous 60-second
clips, so clips a few minutes apart are the same stretch of road
(`DATASET_AUDIT.md` §5). The 162 sessions collapse to **45 drives**, and no
drive is ever divided.

**Exact-duplicate removal.** Images are deduplicated globally on the MD5 of
decoded pixels, collapsing Roboflow re-exports of one frame. **86 files are
dropped**, leaving 6,988 of 7,074.

**Assignment.** A seeded random search (`SEED = 20260905`, 60,000 restarts) over
partitions that already satisfy the 31/7/7 drive quota, keeping the one that
minimises the worst relative deviation of image, annotation and positive-image
fractions from 70/15/15. Achieved: **9.8%**.

**Selection integrity.** Candidate partitions are scored **only** on
distributional balance. No model is trained during selection, and no split was
ever chosen because it produced a better score afterwards.

## Result (v2)

| Split | Drives | Sessions | Images | img % | Annotations | ann % | Positive images | pos % | Empty % |
|---|---|---|---|---|---|---|---|---|---|
| train | **31** | 125 | 4,928 | 70.52 | 8,180 | 70.89 | 2,779 | 67.62 | 43.61 |
| valid | **7** | 19 | 1,079 | 15.44 | 1,798 | 15.58 | 667 | 16.23 | 38.18 |
| test | **7** | 18 | **981** | 14.04 | 1,561 | 13.53 | 664 | 16.16 | 32.31 |
| **Total** | **45** | 162 | 6,988 | 100 | 11,539 | 100 | 4,110 | 100 | 41.2 |

## Result (v1, retained for reference)

The split a model was actually trained on before the drive-count confound was
identified. Its numerical balance is good; its **drive** balance is not, which
is the whole reason v2 exists.

| Split | Drives | Sessions | Images | Annotations | Positive images | Empty % |
|---|---|---|---|---|---|---|
| train | **15** | 85 | 4,953 | 8,367 | 2,913 | 41.2 |
| valid | **20** | 48 | 1,063 | 1,579 | 566 | 46.8 |
| test | **10** | 29 | **972** | 1,593 | 631 | 35.1 |

v1 also passes every leakage check (0 drives, 0 sessions and 0 near-duplicate
pairs spanning splits). Its defect is diversity, not contamination.

## Verification (v2) — all checks pass

Computed by the build script over the tree it just wrote:

| Check | Result |
|---|---|
| Drives appearing in more than one split | **0** |
| Sessions appearing in more than one split | **0** |
| Cross-split near-duplicate pairs (dHash Hamming ≤ 3) | **0** |
| Unreadable images / corrupt labels (Ultralytics scan) | **0** |

The near-duplicate check is the meaningful one: it is an *empirical* test of the
600-second drive-grouping rule, not an assumption. The shipped split has 1,401
such pairs; this split has none.

## A structural caveat that no split can remove

Drive sizes are extremely skewed: **the largest drive holds 14.5% of all images,
the 14 largest hold 81%, and ten drives hold three images or fewer.** Fixing the
drive *count* at 31/7/7 therefore does not equalise how much road each split
covers, and "a drive" is not a constant unit of environmental diversity.

This is reported rather than engineered away, and it limits how strong any
cross-drive claim can be: 7 test drives is 7 road environments, and some of
them are very small.

## Caveat about the original `best.pt`

Both splits are leakage-free **for a model trained on their own train split**.
Neither is clean for the original `backend/models/best.pt`, which was trained on
the original frame-shuffled train set that overlaps both. For v1, **71.3% of the
test split was in best.pt's training data.**

This is why `DATASET_AUDIT.md` §6 evaluates best.pt on nested subsets instead of
quoting one number, and why the **retrained** model — not best.pt — provides the
first genuinely drive-disjoint measurement of this architecture on this data.

## Files

| Path | Contents |
|---|---|
| `research/dataset/audit_dataset.py` | forensics → `research/results/dataset_audit.json` |
| `research/dataset/build_clean_split.py` | v1 split → `dataset_split.json` |
| `research/dataset/build_grouped_split.py` | **v2 split** → `dataset_split_v2.json` |
| `research/training/cross_validate.py` | grouped K-fold over all 45 drives |
| `research/eval/eval_detector.py` | nested evaluation sets and checkpoint scoring |
| `C:\DOW\PathSense_research\dataset_original\` | verbatim archive extraction (reference) |
| `C:\DOW\PathSense_research\dataset_clean\` | v1 tree |
| `C:\DOW\PathSense_research\dataset_clean_v2\` | **v2 tree, with `data.yaml`** |
