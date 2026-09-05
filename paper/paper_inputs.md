# paper_inputs.md — PathSense

**Every number below was extracted from an artifact in this repository or measured on this machine. Nothing here is estimated, rounded from memory, or invented.** Provenance is given for each block. Items that genuinely do not exist yet are marked `[[NEEDS INPUT]]`.

---

## A. PAPER IDENTITY

- **Working title:** Fast Enough to See, Too Slow to Say: A Measurement Study of the Audio Bottleneck in a Real-Time Pothole-Detection Walking Aid
- **Target venue:** `[[NEEDS INPUT: exact venue name + author kit URL]]`
- **Page limit:** 6 (IEEEtran, conference, two-column, 10 pt)
- **Track:** Assistive technology / applied computer vision / edge systems
- **Author:** Allen Gayle, B.Tech Artificial Intelligence and Data Science, Karunya Institute of Technology and Sciences *(source: PathSense/README.md, "Author" section)*
- **Co-authors / supervisor:** `[[NEEDS INPUT: names, affiliations, emails]]`

---

## B. THE CONTRIBUTION

**Problem attacked.** A camera-plus-earphone walking aid that names road hazards aloud. The obvious engineering target is detector speed. We built the system, then measured every stage end to end, and the detector turned out not to be the constraint.

**What is broken.** The perception layer emits a fresh guidance decision every frame. Speech is serial and slow. Nothing in the standard pipeline reconciles those two rates, so the spoken channel saturates and the user hears fragments.

**What we built.** A complete, running client-server aid (YOLOv8n + a lateral thirds guidance rule + a two-stage temporal stabiliser + TTS), plus an instrumented characterisation of the rate mismatch between the visual and auditory stages.

**One sentence for the reviewer.** On this deployment the detector produces a new guidance command every 172 ms while a single spoken alert takes 1600 ms to utter, so the audio channel — not the network — is the binding constraint on a speech-based walking aid.

---

## C. DATASET

- **Classes:** exactly one — `pothole` (`nc = 1`, `names = {0: 'pothole'}`) *(source: `backend/models/best.pt` → `model.names`)*
- **Training data config:** `data.yaml` *(source: `best.pt` → `train_args['data']`; **the file itself is not in this repo**)*
- **Input resolution:** 640 × 640 (`imgsz = 640`)
- `[[NEEDS INPUT: dataset name, source URL, licence, and citation]]` — **see H.17: searched exhaustively on this machine 2026-09-04, not recoverable locally; the run was performed elsewhere**
- `[[NEEDS INPUT: number of train / val / test images]]`
- `[[NEEDS INPUT: number of annotated pothole instances; instances per image]]`
- `[[NEEDS INPUT: train/val split ratio and whether the split is random or by scene]]`
- `[[NEEDS INPUT: capture conditions — country, camera height, weather, lighting]]`

> **This is the single most important gap.** Section VI of the paper cannot be reproducible without it, and a reviewer will ask. Recover `data.yaml` from the training run, or re-state the dataset from where you downloaded it.

### Evaluation video (used for all runtime measurements)

- `backend/videos/sample_video.mp4` — 1280 × 720, 25.00 fps, 375 frames (15.00 s), 6.01 MB
- `[[NEEDS INPUT: provenance of this clip — is it held out from training, or unseen?]]`
- `[[NEEDS INPUT: frame-level ground truth — without it, detections on this clip cannot be scored for accuracy; they are reported only as detection *yield*]]`

---

## D. MODEL & TRAINING

*(all values read directly from `backend/models/best.pt`)*

| Field | Value |
|---|---|
| Backbone | YOLOv8n, initialised from `yolov8n.pt` (COCO-pretrained), `pretrained: True` |
| Parameters | 3,011,043 |
| Task | `detect`, single class |
| Epochs | 50 |
| Batch size | 16 |
| Image size | 640 |
| Optimizer | `auto` (Ultralytics selection) |
| lr0 / lrf | 0.01 / 0.01 |
| Momentum | 0.937 |
| Weight decay | 0.0005 |
| Warm-up | 3.0 epochs, momentum 0.8, bias lr 0.0 |
| Loss gains | box 7.5, cls 0.5, dfl 1.5 |
| Nominal batch | `nbs` 64 |
| Patience | 10 |
| Seed | 0, `deterministic: True` |
| AMP | True |
| Workers | 8 |
| Checkpoint date | 2025-12-24T16:44:03 |
| Framework | Ultralytics 8.3.241, PyTorch 2.9.1 |

**Augmentation:** mosaic 1.0 (`close_mosaic: 10` → disabled for the final 10 epochs), fliplr 0.5, flipud 0.0, hsv_h 0.015, hsv_s 0.7, hsv_v 0.4, scale 0.5, translate 0.1, degrees 0.0, shear 0.0, perspective 0.0, erasing 0.4, `auto_augment: randaugment`; mixup, cutmix and copy-paste all 0.0.

**Wall-clock training time:** 5852.12 s total = 97.5 min = 1.63 h; mean 117.0 s/epoch. *(source: `train_results['time']`, cumulative, last entry)*

**Training hardware:** `[[NEEDS INPUT: the GPU/CPU the 50-epoch run was executed on — train_args['device'] is None, so the checkpoint does not record it. 117 s/epoch is recorded but meaningless without the device.]]` — see H.17; the empty `git` block confirms the run was not performed in this repository.

---

## E. SYSTEM / DEPLOYMENT SETUP

**Server** — FastAPI 0.127.0 on Uvicorn 0.40.0, OpenCV 4.12.0, PyTorch 2.9.1+**cpu** (`torch.cuda.is_available() == False`). *(source: `backend/requirements.txt`, runtime probe)*

**Endpoints** *(source: `backend/app.py`)*

- `POST /detect` — single frame. `conf=0.35, iou=0.45, imgsz=640, max_det=500, agnostic_nms=False`. Returns detections + guidance + frame size.
- `POST /detect-video` — whole file. `conf=0.25, iou=0.5, imgsz=640`; runs inference on **every third frame** (`frame_count % 3 != 0` is passed through); writer fixed at 15 fps.
- `POST /upload`, `POST /start-video`, `GET /status`.

**Client** — React + Vite. *(source: `frontend/src/pages/LiveWebcam.jsx`)*

- `getUserMedia` → canvas → `toBlob('image/jpeg', 0.75)`
- `setInterval(processFrame, 110)` → 110 ms nominal capture period (9.09 Hz)
- single outstanding request enforced by `inFlightRef` (back-pressure)
- left/right are mirrored before speaking, because the preview is mirrored

**Guidance rule** (`/detect`, verbatim from `app.py`), on a frame of width *W*:

1. keep detections whose label contains `pothole`; clamp boxes to frame
2. if some centroid lies in the left third (*cx* < *W*/3) **and** some other lies in the right third (*cx* > 2*W*/3) → `pothole ahead`
3. otherwise pick the centroid nearest *W*/2, breaking ties by higher confidence; then *cx* < *W*/3 → `move right`; *cx* > 2*W*/3 → `move left`; else → `pothole detected`
4. no detections → `path clear`

**Two-stage stabiliser** (client) *(source: `LiveWebcam.jsx`)*

- **Stage 1 — detection hold:** `detectionHoldMs = 900`, `detectionMissFrameLimit = 7`. The last stable detection set is reused while either condition holds.
- **Stage 2 — edge-triggered speech:** speak only when the command differs from `lastSpokenRef`; `path clear` is latched and spoken once.
- `window.speechSynthesis.cancel()` is called before every `speak()` → **a new command pre-empts the utterance in progress.**
- 800 ms `cameraReady` gate suppresses speech at stream start.

**Server audio path** (`backend/utils/audio.py`): pyttsx3 2.99 (Windows SAPI5), `rate = 150` wpm, synthesised off-thread to WAV, files older than 3600 s reaped.

**An unused alternative rule** exists in `backend/utils/decision.py` (`center_threshold = 0.15W`, `close_box_width_ratio = 0.25`, emits `STOP` / `MOVE_LEFT` / `MOVE_RIGHT`). It is **not** wired into `/detect`. Do not describe it as the deployed policy.

---

## F. MEASUREMENT HARDWARE

*(runtime probe, this machine)*

Intel Core i7-12650HX (12th Gen), 20 logical cores, 15.7 GB RAM, Windows 11 (10.0.26200). **CPU-only inference — CUDA unavailable.** All runtime numbers in Section H were produced on this machine.

---

## G. METRIC DEFINITIONS

- **mAP@0.5 / mAP@0.5:0.95** — Ultralytics `metrics/mAP50(B)`, `metrics/mAP50-95(B)`.
- **Guidance-command lifetime** — length of a maximal run of identical consecutive commands in the per-frame command stream, converted to ms at the source rate (25 fps).
- **Speech event** — a call that would reach the synthesiser after the stabiliser.
- **Completed utterance** — a speech event followed by no further event for at least the measured mean utterance duration (1599.9 ms); anything sooner is pre-empted by `speechSynthesis.cancel()`.
- **Detection yield** — count of accepted boxes. **Not** accuracy: the evaluation clip has no ground truth, so yield must never be reported as precision or recall.

---

## H. RESULTS — RAW MEASURED VALUES

### H.1 Detector training (50 epochs)

`best.pt`, full history in `data/training_history.csv`

Final epoch (50): **precision 0.55623, recall 0.46573, mAP@0.5 0.46325, mAP@0.5:0.95 0.18701**; val box 1.93882, cls 1.95793, dfl 1.30725; fitness 0.18701.

- Peak mAP@0.5 = **0.47494 at epoch 49** (the stored checkpoint is epoch 50, slightly below peak)
- mAP@0.5 gain across the final 10 epochs: **+0.04846** — still rising at the cutoff
- 90 % of final mAP@0.5 first reached at **epoch 41**

### H.2 Runtime latency — 375 frames, 1280×720, imgsz 640, CPU

*(`data/benchmark_results.json`, `data/per_frame_latency.csv`)*

| Stage | Mean | Median | Std | p95 | Min | Max |
|---|---|---|---|---|---|---|
| Pre-process | 1.34 | 1.29 | 0.15 | 1.60 | 1.08 | 2.42 |
| **Inference** | **48.77** | 48.63 | 3.40 | 54.56 | 39.07 | 62.43 |
| Post-process | 0.82 | 0.78 | 0.51 | 1.30 | 0.43 | 7.95 |
| **End-to-end** | **51.81** | 51.56 | 3.51 | 57.79 | 41.81 | 67.21 |

Throughput: **19.3 FPS** every frame; **57.9 FPS** effective under the 1-in-3 skip.

### H.3 Repeatability at imgsz 640

*(`data/repeatability_640.json`)* Three further independent passes: end-to-end means **32.17, 32.34, 47.13 ms** (across-trial mean 37.21, std 7.01); inference means 30.25, 30.49, 44.11 ms.

> Across all four passes inference ranges **30.3 – 48.8 ms**, i.e. roughly ±25 % run to run on an unmanaged consumer laptop. **Report the range, not a single figure.**

### H.4 Resolution sweep

*(`data/resolution_sweep.json`)*

| imgsz | Mean ms | p95 ms | FPS | FPS (1-in-3) | Detections | Per frame |
|---|---|---|---|---|---|---|
| 320 | 16.25 | 20.54 | 61.54 | 184.63 | 861 | 2.296 |
| 416 | 29.08 | 48.72 | 34.39 | 103.17 | 847 | 2.259 |
| 512 | 31.54 | 55.60 | 31.71 | 95.12 | 1055 | 2.813 |
| 640 | 34.42 | 40.24 | 29.05 | 87.15 | 701 | 1.869 |

Detection yield is **non-monotonic** in resolution. With no ground truth on this clip we cannot say which yields are correct — state this and stop there.

### H.5 Detections on the evaluation clip

701 accepted boxes; **289 / 375 frames (77.1 %) contain at least one**; 86 (22.9 %) none; mean 1.869 per frame, max 8. Confidence: mean 0.52, median 0.49, std 0.12, p95 0.74, min 0.35, max 0.87.

### H.6 Guidance command distribution

| Command | Frames | Share |
|---|---|---|
| `pothole detected` (centre) | 153 | 40.8 % |
| `path clear` | 86 | 22.9 % |
| `move right` | 61 | 16.3 % |
| `pothole ahead` (both sides) | 61 | 16.3 % |
| `move left` | 14 | 3.7 % |

The two *actionable* lateral commands together account for 20.0 %; `move left` alone is 3.7 %.

### H.7 Guidance stability

*(`data/audio_and_stability.json`)* 375 frames, **86 command switches** = 0.2299 per frame = **5.73 switches per second**. 87 maximal runs; mean run **4.31 frames (172.4 ms)**, median 2 frames (80 ms), min 1, max 35. **72 / 87 runs (82.8 %) are shorter than 250 ms.**

### H.8 Real logged audio session

*(`data/audio_session_forensics.json`)* 16 WAV alerts written by `backend/audio/` during a live run on 2026-02-19, span 6.180 s:

- **2.59 alerts per second**
- inter-alert gap: mean **412.0 ms**, median 283.3, min 89.7, max 1450.8; 8/15 under 300 ms
- all 16 files decode, 66,608–126,138 bytes
- **mean utterance duration 1599.9 ms**

### H.9 Stabiliser ablation

*(`data/ablation_results.json`)* Replayed over the measured command stream on the client's 110 ms grid (137 polls / 15.0 s):

| Configuration | Events | Events/s | Mean gap | Completed | % completed |
|---|---|---|---|---|---|
| No stabiliser | 137 | 9.13 | 110.0 ms | 1 | 0.7 % |
| + edge-triggered de-duplication | 45 | 3.00 | 335.0 ms | 2 | 4.4 % |
| + detection hold (900 ms / 7) | 39 | 2.60 | 385.0 ms | 3 | 7.7 % |

**Independent cross-check:** the full stabiliser predicts **2.60 events/s**; the logged live session (H.8, a different input) produced **2.59 alerts/s**.

### H.10 Derived ratios

- 1599.9 / 172.4 = **9.28×** — utterance vs. command lifetime
- 1599.9 / 412.0 = **3.88×** — utterance vs. observed alert interval
- 9.13 / 2.60 = **3.51×** — rate reduction from the stabiliser
- 48.77 / 51.81 = **94.1 %** — inference share of server frame cost

### H.11 Statistical treatment — state plainly

- Detector training: **one run, seed 0.** No repeats, no std, no significance test. `[[NEEDS INPUT: 2 more seeds if you want any claim of significance]]`
- Latency: 375 frames per pass, 4 passes; range reported.
- Everything in H.5–H.9: **one 15 s clip.** Do not generalise.
- `[[NEEDS INPUT: baseline detector comparison — nothing was run against YOLOv5/v8s/Faster R-CNN, so the paper makes no comparative accuracy claim]]`

---

---

## H.12 τ AS A DISTRIBUTION — output encodings, voices and rates

*(`data/tau_encoding.json`, produced by `data/_tau.py`; every value is the decoded
duration of a rendered WAV, never inferred from word counts or speaking rates)*

**85 measurements.** Speech: 5 commands × 2 encodings × 4 rates (120/150/180/200 wpm)
× 2 SAPI5 voices (Microsoft David Desktop, Microsoft Zira Desktop) = 80 renders.
Earcons: 5, synthesised by `backend/utils/encodings.py`.

Two durations are reported and they are **not** interchangeable:

- **`tau_file_ms`** — full rendered file length. What the channel is occupied for on
  the server's WAV-playback path.
- **`tau_ms`** — silence-trimmed at −40 dBFS. The intrinsic cost of the token.

| Encoding | File (mean) | Trimmed (mean) | n |
|---|---|---|---|
| Sentence (deployed) | **1631.1 ms** | **739.6 ms** | 40 |
| Single word | 1301.8 ms | 436.2 ms | 40 |
| Earcon | 167.0 ms | 166.1 ms | 5 |

- **SAPI5 padding = 891.5 ms**, fixed regardless of content. It is why the single-word
  form saves 41 % of the token but only 20 % of the channel.
- Sentence file duration range across the sweep: 1194.4 – 2409.2 ms (std 308.0).
- Ratio sentence : earcon = **9.77×** (file), 4.45× (trimmed).

### Cross-check against the live session

Re-measuring the 16 WAVs the deployed system wrote on 2026-02-19
(`data/_wavcheck.py`) gives a mean file duration of **1599.9 ms**, against
**1631.1 ms** from the controlled sweep — **2.0 % apart**, two independent
measurements on different inputs and different days. Trimmed, the live files
average 686.5 ms.

> This is the second independent cross-check in the paper, alongside the existing
> 2.60 predicted vs 2.59 logged events/s.

---

## H.13 PROXIMITY-WEIGHTED GUIDANCE

*(`data/urgency_results.json`, produced by `data/_urgency.py`; rule in
`backend/utils/urgency.py`)*

Ordinal proximity score `u(b) = λ·√(area/WH) + (1−λ)·y₂/H`. **Not metric depth** — the
paper must never describe it as depth estimation.

Score distribution over all 701 accepted boxes: mean 0.371, median 0.350,
p25 0.275, p75 0.470, range 0.167–0.641.

| Rule | Mean run | Switch/s | Uninformative | Actionable |
|---|---|---|---|---|
| Deployed (centre-most) | 172.4 ms | 5.73 | 40.8 % | 36.3 % |
| Proximity (λ 0.5, floor 0.35) | 168.5 ms | 5.87 | 21.6 % | 45.6 % |

**Negative result, stated as such:** proximity weighting improves *what* is said
(uninformative output nearly halved) but **not** *how often it changes* — mean run
length falls slightly and switch rate rises. The content problem and the rate problem
are separable. Do not claim it stabilises the stream.

λ and floor were both swept (λ ∈ {0, 0.25, 0.5, 0.75, 1}, floor ∈ {0, 0.15, 0.25,
0.35, 0.45}); floor 0.35 was selected because it nearly halves uninformative output
while keeping run length and switch rate within 3 % of the deployed rule.

---

## H.14 SCHEDULERS — the main result

*(`data/governor_results.json`, produced by `data/_governor.py`; governor in
`backend/utils/governor.py`)*

**Two criteria, deliberately distinct:**

- **uninterrupted** — no later event begins before this one would finish.
- **valid** — Section III-A: the underlying command is *unchanged for the entire
  utterance*. Strictly stronger. An utterance can complete and still be stale.

All rows replay one cached detection pass on the client's real 110 ms grid, with τ
taken per command from H.12 (`tau_file_ms`).

| Configuration | Ev/s | Uninterr. | **Valid** | Onset | Announced |
|---|---|---|---|---|---|
| Sentence, no scheduler | 9.13 | 0.7 % | 0.7 % | 0 ms | 100 % |
| Sentence, fixed stabiliser (**deployed**) | 2.60 | 5.1 % | **2.6 %** | 189 ms | 93.3 % |
| Sentence, governor α=0 | 0.73 | 72.7 % | 9.1 % | 2240 ms | 71.4 % |
| Earcon, fixed stabiliser | 1.60 | 87.5 % | 58.3 % | 1991 ms | 92.9 % |
| **Earcon, governor α=0** | 2.40 | 100.0 % | **72.2 %** | 152 ms | 100.0 % |
| Earcon, governor α=0.75 | 1.13 | 100.0 % | **94.1 %** | 1065 ms | 83.3 % |

**The headline:** 2.6 % → 72.2 % validity, a factor of **27.8×**, while
*announcing more commands* (93.3 % → 100.0 %) and *starting sooner*
(189 ms → 152 ms). It dominates the deployed configuration on every axis —
this is not a trade. Accepting ~1 s onset latency reaches 94.1 %.

**The two mechanisms are not substitutes.** Governor alone on sentences reaches only
9.1 %; earcons alone under the fixed stabiliser reach 58.3 % but at 1991 ms
onset latency. The encoding supplies the headroom; the governor spends it well.

**Costs are always reported.** A scheduler that says nothing is trivially valid, so
onset latency and coverage appear in every row.

---

## H.15 STATISTICAL TREATMENT — unchanged and still binding

- The scheduler comparison is a **replay** over one recorded stream, not a set of live
  trials. It isolates the scheduler by holding perception fixed; it cannot capture any
  effect a different speech pattern would have on the walker or the camera.
- Still **one clip, one machine, one seed**. Nothing here carries a confidence interval.
- Speech durations are specific to **Windows SAPI5** and its two installed voices. The
  891 ms padding is a property of that synthesiser, not of speech.
- **No user study.** Validity is a timing property. It does not mean anyone understood,
  trusted, or could act on the instruction. The earcon result is the most exposed to
  this and must be presented as "the timing budget can be met", not "this is the
  encoding to meet it with".


---

## H.16 ROBUSTNESS — three checks the earlier draft asserted but did not measure

*(`data/robustness_results.json`, produced by `data/_robustness.py`)*

### H.16.1 Capture rate — the "faster detector is worse" claim, measured

The claim that making the perception stage faster makes the *delivered* result worse was
previously argued in prose. Replaying the same stream at capture periods from 55 to
880 ms:

| Capture period | 55 ms | 110 ms | 220 ms | 440 ms | 880 ms |
|---|---|---|---|---|---|
| Effective fps | 18.18 | 9.09 | 4.55 | 2.27 | 1.14 |
| Command lifetime on grid | 200.2 ms | 334.9 ms | 690.0 ms | 1283.3 ms | 2640.0 ms |
| **Deployed valid** | 0.0 % | 2.6 % | 0.0 % | 16.7 % | 20.0 % |
| **Earcon + governor valid** | 34.8 % | 72.2 % | 100.0 % | 100.0 % | 100.0 % |

- The deployed configuration **improves as the camera is slowed down** (0.0 % → 20.0 %).
  That is the inversion the paper claims, now measured.
- The proposed configuration moves the **opposite** way (34.8 % → 100 %) and saturates
  at 220 ms, converting a faster front end from a liability into unspent slack.
- **Caveat:** the 880 ms column produces few speech events, so its percentages are coarse.
  Do not over-read the exact values; the *direction* is the finding.
- **Caveat:** deployed validity is not monotone (0.0 at 220 ms vs 2.6 at 110 ms). With so
  few valid events the denominator is tiny. State the range, not a trend line.

### H.16.2 τ condition — does the result depend on one synthesiser setting?

Main comparison re-run at all **8 measured speech conditions** (2 voices × 4 rates):

- **Deployed:** 0.0 – 5.1 % valid (mean 1.9 %)
- **Earcon + governor:** 72.2 – 72.2 % valid (mean 72.2 %) — **invariant**

The earcon figure is identical at every condition because an earcon is synthesised
directly and its duration does not depend on a voice or speaking rate. This is the direct
answer to limitation #7: the proposed design does not merely score better, it **removes
the dependence on the synthesiser** that made the original 1600 ms constant fragile.

### H.16.3 Within-clip variance — NOT a confidence interval

Five disjoint segments of the **same** clip:

- Deployed: mean 17.4 %, std 17.2, range 0.0 – 50.0 %
- Earcon + governor: mean 74.7 %, std 13.2, range 62.5 – 100.0 %

> **BOUNDARY-EFFECT WARNING — do not skip this.** The last speech event in any window has
> nothing following it, so it always scores as uninterrupted. In short windows this
> inflates validity substantially: the deployed segment mean of 17.4 % is an artefact of
> this and is **NOT comparable to the whole-clip 2.6 %**. Segment values may be compared
> **between configurations under the same segmentation only**. This is a spread across
> parts of one clip and must never be presented as an across-clip interval.

The separation between configurations holds in every one of the five segments.

---

## H.17 DATASET PROVENANCE — search exhausted, 2026-09-04

`data.yaml` was searched for exhaustively on this machine and **is not recoverable here.**
What the checkpoint actually records:

- `train_args['data'] = 'data.yaml'` — a bare relative filename, no path component
- `train_args['project'] = None`, `name = 'train'` — the Ultralytics default run
  directory (`runs/detect/train`), which **does not exist anywhere on this machine**
- `git = {'root': None, 'branch': None, 'commit': None, 'origin': None}` — no repository
  context was captured
- `train_args['device'] = None` — training hardware genuinely unrecorded
- No image counts, split sizes, or dataset paths are stored anywhere in the checkpoint

Filesystem searches (bounded to `C:\Users\Allen` and `C:\DOW`) for `data.yaml`,
`runs/detect`, `results.csv`, `args.yaml`, any `*pothole*` directory or archive, and any
training notebook all returned **nothing**.

**Conclusion:** the 50-epoch run was executed off this machine — consistent with the empty
`git` block and the null `device`. Recovery requires the author's Colab/Kaggle account or
wherever the run was performed. This is no longer a vague gap; it is a located one.


## I. LIMITATIONS — do not soften these

1. **No dataset provenance.** `data.yaml` is absent; image counts, split and licence are unrecorded (Section C).
2. **Detector accuracy is modest and unconverged.** mAP@0.5 = 0.463, mAP@0.5:0.95 = 0.187, and mAP@0.5 was still climbing (+0.048 over the last 10 epochs) when training stopped at 50 epochs.
3. **One clip, one machine, one seed.** All runtime results come from a single 15 s, 1280×720 video on one laptop CPU.
4. **No ground truth at runtime.** Detection counts are yield, not accuracy.
5. **No users.** No blind or low-vision participant has used this system. Every claim about the audio channel is a claim about *timing*, not about comprehension, trust, safety, or preference.
6. **Simulated, not worn.** A laptop webcam at desk height replaces a chest- or head-mounted camera; gait, camera shake and outdoor lighting are absent.
7. **Utterance duration is from Windows SAPI5 at 150 wpm.** Another voice, rate or platform shifts the 1600 ms figure — the *mismatch* survives, the constant does not.
8. **Single hazard class.** Only `pothole`; kerbs, steps, poles, vehicles and people are invisible to the model despite `decision.py` containing labels for them.
9. **Thermal variance.** Inference latency moved ±25 % across four identical passes.
10. **Depth is unmodelled.** Guidance uses horizontal centroid position only, so a distant pothole and an imminent one produce the same command.

---

## J. REFERENCE POOL

**Verified** — title, authors and venue confirmed against the source during preparation. You must still open each one and read it before citing it.

1. J. Redmon, S. Divvala, R. Girshick, A. Farhadi, "You Only Look Once: Unified, Real-Time Object Detection," *CVPR*, 2016, pp. 779–788. DOI: 10.1109/CVPR.2016.91 — the single-stage detector family our backbone descends from.
2. T.-Y. Lin, M. Maire, S. Belongie, J. Hays, P. Perona, D. Ramanan, P. Dollár, C. L. Zitnick, "Microsoft COCO: Common Objects in Context," *ECCV*, 2014, pp. 740–755. DOI: 10.1007/978-3-319-10602-1_48 — the pretraining corpus for `yolov8n.pt`.
3. J. Terven, D.-M. Córdova-Esparza, J.-A. Romero-González, "A Comprehensive Review of YOLO Architectures in Computer Vision: From YOLOv1 to YOLOv8 and YOLO-NAS," arXiv:2304.00501, 2023 — situates the v8 variant we fine-tune.
4. M. Yurdakul, Ş. Tasdemir, "An Enhanced YOLOv8 Model for Real-Time and Accurate Pothole Detection and Measurement," arXiv:2505.04207, 2025 — pushes pothole *detection and measurement* accuracy with RGB-D; we hold the detector fixed and measure the downstream audio stage instead.
5. O. M. Khare, S. Gandhi, A. M. Rahalkar, S. Mane, "YOLOv8-Based Visual Detection of Road Hazards: Potholes, Sewer Covers, and Manholes," arXiv:2311.00073, 2023 — closest prior art on the perception task; reports mAP, not delivery latency.
6. A. Rodríguez, J. J. Yebes, P. F. Alcantarilla, L. M. Bergasa, J. Almazán, A. Cela, "Assisting the Visually Impaired: Obstacle Detection and Warning System by Acoustic Feedback," *Sensors*, vol. 12, no. 12, pp. 17476–17496, 2012. DOI: 10.3390/s121217476 — uses non-speech beeps precisely to avoid the serial cost of speech.
7. B. N. Walker, A. Nance, J. Lindsay, "Spearcons: Speech-Based Earcons Improve Navigation Performance in Auditory Menus," *ICAD*, London, 2006, pp. 63–68 — compressed speech cues; the most direct remedy for our bottleneck.
8. B. N. Walker, J. Lindsay, A. Nance, Y. Nakano, D. K. Palladino, T. Dingler, M. Jeon, "Spearcons (Speech-Based Earcons) Improve Navigation Performance in Advanced Auditory Menus," *Human Factors*, 2013. DOI: 10.1177/0018720812450587 — the fuller evaluation.
9. G. Jocher, A. Chaurasia, J. Qiu, "Ultralytics YOLO," software, v8.3.241, 2023. https://github.com/ultralytics/ultralytics — the exact version in `requirements.txt`.

**Verified 2026-09-04.** Author lists confirmed against the publisher page. The former item 11 (IEEE Xplore document 9342942, "In-door Obstacle Detection and Avoidance System for Visually Impaired People") **could not be verified** — no author list was obtainable — and has been **deleted from the paper along with the sentence citing it**, per the rule that an unverifiable reference is removed rather than guessed at.

10. Y. Safyari, M. Mahdianpari, H. Shiri, "A Review of Vision-Based Pothole Detection Methods Using Computer Vision and Machine Learning," *Sensors*, vol. 24, no. 17, art. 5652, 2024. DOI: 10.3390/s24175652 — **verified**
11. ~~"In-door Obstacle Detection and Avoidance System for Visually Impaired People," IEEE Xplore 9342942~~ — **UNVERIFIABLE, REMOVED FROM THE PAPER.**
12. M. A. H. Fauzul, N. D. H. M. Salleh, "Navigation for the Vision Impaired with Spatial Audio and Ultrasonic Obstacle Sensors," Springer, 2021. DOI: 10.1007/978-3-030-68133-3_5 — **verified**
13. M. Martínez, A. Constantinescu, B. Schauerte, D. Koester, R. Stiefelhagen, "Cognitive Evaluation of Haptic and Audio Feedback in Short Range Navigation Tasks," *ICCHP*, 2014. DOI: 10.1007/978-3-319-08599-9_20 — **verified**; reports auditory feedback carrying substantially higher cognitive load than haptic for cane users.
14. P. Kumari, R. Hammady, "Assisting blind people with AI and audio using smart glasses: system design with YOLOv8 variants comparisons," *Multimedia Systems*, vol. 32, no. 1, 2026. DOI: 10.1007/s00530-025-02139-z — **verified** (note: published 2026, not 2025 as previously recorded)
15. "RoadScan: A Novel and Robust Transfer Learning Framework for Autonomous Pothole Detection in Roads," arXiv:2308.03467.

---

## K. FILES

```
paper/
├─ paper_inputs.md              this file — the evidence trail
├─ PathSense_IEEE_Paper.docx    submission draft
├─ PathSense_IEEE_Paper.pdf     rendered
├─ figures/
│  ├─ fig1_architecture.png     pipeline + measured timings
│  ├─ fig2_convergence.png      real 50-epoch history
│  ├─ fig3_latency.png          stage cost + resolution sweep
│  └─ fig4_timescale.png        the mismatch + stabiliser ablation
└─ data/
   ├─ training_history.csv      50 epochs × 13 columns, from best.pt
   ├─ benchmark_results.json    latency, detections, command distribution
   ├─ per_frame_latency.csv     375 rows
   ├─ guidance_sequence.csv     375 rows
   ├─ repeatability_640.json    3 further passes
   ├─ resolution_sweep.json     320/416/512/640
   ├─ audio_and_stability.json  command run-length statistics
   ├─ audio_session_forensics.json  16 real WAVs
   ├─ ablation_results.json     stabiliser stages
   └─ _*.py                     the scripts that produced all of the above
```

Every script is re-runnable: `python paper/data/_bench.py`, `_bench2.py`, `_ablation.py`, `_sweep.py`, `_repeat.py`, `_figs.py`, `_fig1.py`.
