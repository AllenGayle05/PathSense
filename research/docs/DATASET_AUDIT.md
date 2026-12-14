# DATASET_AUDIT.md — forensics on the PathSense pothole dataset

**Scope: investigation only.** The original archive `C:\DOW\archive.zip` and the
original `backend/models/best.pt` were opened read-only and never modified.

Every claim is labelled. `[VERIFIED]` — produced by a script in this repository
that can be re-run to reproduce the number. `[INFERENCE]` — a reading of
verified evidence, flagged as such. `[MISSING]` — genuinely unavailable.

Reproduce everything below with:

```
python research/dataset/audit_dataset.py      # -> research/results/dataset_audit.json
```

---

## 1. Identity, provenance, licence — `[VERIFIED]`

Read from `README.dataset.txt`, `README.roboflow.txt` and `data.yaml` inside the
archive.

| Field | Value |
|---|---|
| Local folder name | `BharatPotHole` |
| **Real dataset name** | **DashCam, version 14** |
| Source | Roboflow Universe, workspace `yolo-ewrwa`, project `dashcam-mg6en` |
| URL | https://universe.roboflow.com/yolo-ewrwa/dashcam-mg6en/dataset/14 |
| Licence | **CC BY 4.0** |
| Exported | 2025-07-25 17:35 GMT |
| Creator | stated only as "a Roboflow user" — no name is published |
| Classes | `nc: 1`, `names: ['pothole']` |

**"BharatPotHole" is a local rename, not the dataset's identity.** Citing it by
that name would make the work unreproducible; cite DashCam v14 at the URL above
with CC BY 4.0 attribution.

## 2. Size and composition — `[VERIFIED]`

| Split | Images | Annotations | Empty (background) images | Empty % |
|---|---|---|---|---|
| train | 5,067 | 8,795 | 2,000 | 39.5% |
| valid | 1,345 | 2,276 | 589 | 43.8% |
| test | 662 | 1,150 | 289 | 43.7% |
| **Total** | **7,074** | **12,221** | **2,878** | **40.7%** |

Ultralytics' own dataset scan independently reports the same counts when it
loads the data, which is a useful cross-check on this accounting.

> **Correction to an earlier version of this audit.** A previous pass reported
> **8,028** total pothole instances. That number was wrong. The correct total is
> **12,221** annotations. The earlier count was produced with a line-counting
> shell pipeline that silently dropped final lines lacking a trailing newline.
> The figure 8,028 should not be used anywhere.

**The ~41% background fraction is healthy** and is one of the genuinely good
properties of this dataset: it gives the detector ample negative evidence and is
not a class-imbalance problem.

### Annotation format is mixed — `[VERIFIED]`

11,850 annotations are YOLO boxes (`cls cx cy w h`). **371 are segmentation
polygons** (`cls x1 y1 x2 y2 …`, odd field count ≥ 7). Ultralytics' detection
loader converts polygons to their enclosing box and warns
`Box and segment counts should be equal … only boxes will be used`. So training
was not corrupted by this, but the dataset is a detect/segment hybrid and that
should be stated in any description of it.

## 3. Integrity — `[VERIFIED]`, and it is clean

| Check | Result |
|---|---|
| Unreadable / truncated images | **0** |
| Missing label files | **0** |
| Orphan labels with no image | **0** |
| Coordinates outside [0, 1] | **0** |
| Degenerate (zero-area) boxes | **0** |
| Boxes extending past the image border | **0** |
| Unexpected class ids | **0** |
| Resolution | **7,074 / 7,074 at exactly 640×640, all RGB** |

After correctly parsing the polygon format, the audit reports **zero** label or
image defects. This dataset's problem is not annotation quality.

## 4. The serious problem: the split is not independent — `[VERIFIED]`

Filenames encode the source recording (`20250501091922_0060_frame_00021_…`).
Grouping by that identifier:

| | Unique sessions | Sessions also in train | Images from those sessions |
|---|---|---|---|
| valid | 112 | 107 (95.5%) | **1,337 / 1,345 = 99.4%** |
| test | 93 | 89 (95.7%) | **658 / 662 = 99.4%** |

**99.4% of every validation and test image comes from a recording that also
contributed frames to training.** Only **9 of 162 sessions** are absent from
train, and they contain 12 image files that reduce to **9 unique scenes** (8
background frames plus one pothole frame exported four times under different
augmentation hashes).

Direct pixel evidence, not just filename reasoning:

* **86 exact-duplicate groups** (identical decoded pixels under different
  Roboflow hashes); **18 of these straddle splits** — the same image is in both
  train and valid/test.
* **1,401 cross-split near-duplicate pairs** at dHash Hamming ≤ 3, including
  pairs at **Hamming 0**, e.g.
  `train/20250530152709_0060_frame_00084…` and
  `valid/20250530152709_0060_frame_00084…`.

**Conclusion `[VERIFIED]`: the split was made by shuffling individual frames of
dashcam video, not by holding out recordings.** Any metric measured on the
shipped valid/test splits partly measures memorisation. Section 6 quantifies
how much.

## 5. The split unit has to be a *drive*, not a clip — `[VERIFIED]` + `[INFERENCE]`

`[VERIFIED]` Every session id carries a `_0060` suffix, and consecutive session
start times differ by exact multiples of 60 s (gap histogram: 60 s ×18, 120 s
×31, 180 s ×19, 240 s ×18, 300 s ×10 …).

`[INFERENCE]` The recorder wrote continuous **60-second clips** and the dataset
sampled some of them. Two clips one minute apart are therefore contiguous video
of the same road. This is confirmed by a cross-split near-duplicate at Hamming
0 between two *different* sessions recorded 60 s apart
(`20250503174629` / `20250503174729`).

**So holding out whole sessions is still not enough.** Sessions are chained into
**drives** — maximal runs of sessions starting within 600 s of each other —
giving **45 independent drives** across the 162 sessions. The drive is the
correct atomic unit for a split, and is what `research/dataset/build_clean_split.py`
uses. See `DATASET_SPLIT.md`.

## 6. How much the leakage was worth — `[VERIFIED]`

Measured by scoring the unmodified original `best.pt` on nested sets that differ
only in contamination (`research/results/detector_eval_best_original.json`):

| Evaluation set | n | Relationship to best.pt's training data | mAP50 |
|---|---|---|---|
| `clean_test_seen` | 693 | **was in the training set** | **0.6405** |
| `clean_test` | 972 | 71.3% was in the training set | 0.5819 |
| `original_valid` | 1,345 | not trained on, but 99.4% session-leaked | 0.4627 |
| `clean_test_unseen` | 279 | **within-road** - unseen *frames*, drives seen in training | **0.4126** |
| `original_test` | 662 | not trained on, 99.4% session-leaked | 0.3943 |

Two separate effects, cleanly separated:

1. **Memorisation.** Within one drive-level test split, best.pt scores
   **0.6405 on frames it trained on versus 0.4126 on frames it did not**:
   **+0.228 mAP50 (+55% relative)** purely from having seen the image.
2. **Session-level visual leakage.** Comparing two sets that were both never
   back-propagated on, `original_valid` (session-leaked) scores 0.4627 against
   `clean_test_unseen` (within-road) at 0.4126: **+0.050 mAP50 (+12% relative)**
   from near-duplicate frames of training recordings.

**The originally reported mAP50 = 0.4633 is inflated by roughly +0.05 (≈12%
relative)** by session-level visual leakage. **0.4126 is not a generalisation
estimate** — it is a within-road figure, since only 1 of the 972 images in this
split came from a drive the checkpoint had never seen. No cross-road figure can
be computed for `best.pt` from this dataset; see `MODEL_EXPERIMENTS.md` §2.

`original_valid` re-scored here at 0.4627 against the 0.4633 logged at epoch 50
in `training_history.csv` — a 0.0006 difference, which confirms the evaluation
pipeline reproduces the original measurement.

## 7. Other real limitations — `[VERIFIED]` unless marked

1. **Aspect ratio is destroyed.** Roboflow applied *"Resize to 640×640
   (Stretch)"*, so every non-square dashcam frame was squashed. Pothole aspect
   ratios in training do not match those of an unstretched camera feed.
2. **Domain gap: dashcam vs pedestrian.** This is **vehicle-mounted,
   forward-facing, road-surface** footage. PathSense targets a **pedestrian**
   with a body- or phone-mounted camera at walking height and walking speed.
   Viewpoint, scale, motion blur and approach rate all differ. This is the most
   serious external-validity limitation of the whole project and no amount of
   re-splitting fixes it.
3. **Single class.** `pothole` only; no kerbs, steps, poles or standing water.
4. **`[INFERENCE]` Geography.** Road and roadside appearance is consistent with
   rural/semi-rural India (plausibly the origin of the "Bharat" rename), but
   nothing in the metadata states a location. Do not assert this as fact.
5. **Collection window `[VERIFIED]`:** 2025-04-04 to 2025-07-01, from filename
   timestamps. 158 sessions use a dashcam auto-naming pattern; 4 use
   `signal-YYYY-MM-DD-HHMMSS`, `[INFERENCE]` suggesting clips shared via the
   Signal app, possibly a different device or contributor.
6. **No augmentation at export.** `README.roboflow.txt` states *"No image
   augmentation techniques were applied"*; all augmentation seen in `best.pt`'s
   `train_args` was applied by Ultralytics during training.

## 8. Still missing — `[MISSING]`

* **Training hardware for the original run.** `best.pt`'s `train_args['device']`
  is `None` and nothing in the archive records the machine. Unrecoverable.
* **Camera make/model, mounting height, vehicle speed, weather labels,
  per-image GPS.** Not published with the dataset.
* **Whether `backend/videos/sample_video.mp4` shares footage with this
  dataset.** Not established; it should not be assumed independent.

---

## What this audit changes

* The dataset can now be **cited properly** (name, URL, version, licence).
* The reported detector metric is **known to be inflated**, by a measured amount.
* A **leakage-free split** is now defined and built (`DATASET_SPLIT.md`).
* One previously published number in this repository (**8,028 instances**) is
  **retracted and corrected to 12,221**.
