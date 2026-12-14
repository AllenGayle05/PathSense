# Path Memory

Persistent, evidence-weighted spatial memory of road hazards for PathSense.

---

## 1. What the contribution actually is

PathSense already established, by measurement, that the **audio channel is the
binding constraint** on a speech-based walking aid: the detector emits a new
guidance command every 172 ms while a spoken sentence occupies 1631 ms, and
only 2.6 % of utterances survive to completion. Utterances are a budgeted
resource.

That reframes what a hazard memory is for. It is not a map with pothole markers.
It is a **prior that changes how the scarce audio budget is spent**, in three
ways that a detector alone cannot provide:

1. **Anticipation.** A camera resolves a ground-level hazard at a few metres —
   roughly 5 s of walking. A remembered hazard is known tens of metres out. The
   warning can therefore be *scheduled while the channel is idle* instead of
   contending for it during the emergency. Measured: **6.5 s → 23.0 s of lead
   time, a 3.5× gain**.

2. **Coverage.** The detector has finite recall, so it misses hazards on any
   given pass. Memory does not depend on this pass. Measured: **75.4 % → 100 %
   hazard coverage**.

3. **Selectivity.** Knowing *where* a hazard is allows the system to ask whether
   the user will actually walk into it, rather than whether it is nearby.
   Measured: **21.7 s of lead time at 3.3 % wasted utterances**, where a radius
   rule reaching the same lead time wastes **11.2× more**.

The differentiator against ordinary pothole-mapping work is that every design
decision is driven by the audio budget rather than by cartography, and that the
two hardest sub-problems — cross-visit identity and context-aware relevance —
are solved with real estimation machinery rather than radius thresholds.

---

## 2. Architecture

```
 camera frame ─┐
               ├─► DetectorStack ──► SortTracker ──► localise ──┐
 GPS fix ──────┘   (best.pt +        (frames →       (box+fix →  │
                    yolo11n)          tracks)         position   │
                                                      + covar)   │
                                                                 ▼
                                            PassAlignment ──► associate
                                            (shared GNSS      (gate, LLR,
                                             bias removed)     Hungarian,
                                                               ambiguity)
                                                                 │
                                          ┌──────────────────────┤
                                          ▼                      ▼
                                   evidence update         create record
                                   (log-odds, decay,       (provisional)
                                    negative evidence)
                                          │
                                          ▼
                                   HazardStore (SQLite + geohash index)
                                          │
                                          ▼
                                   relevance (corridor, TTE, deadline)
                                          │
                                          ▼
                                   warning ──► arbitration with live guidance
                                                ──► SpeechGovernor ──► audio
```

**Arbitration rule.** A hazard in view outranks a hazard in memory: sight is
evidence, memory is a prior. The memory warning is offered to the audio channel
only when the live guidance rule has nothing to say — which is precisely when
the channel is idle and an utterance has time to finish.

---

## 3. Files created

### Backend — `backend/pathmemory/` (new package)

| File | Purpose |
|---|---|
| `geo.py` | WGS84 geodesy; along/cross-track projection; geohash spatial index |
| `taxonomy.py` | Hazard types; static vs recurrent split; COCO→hazard mapping |
| `localise.py` | Detection box + GPS fix → position with explicit covariance |
| `tracker.py` | SORT tracker (Kalman + Hungarian on IoU); frames → tracks |
| `alignment.py` | Pass-level constellation alignment; removes shared GNSS bias |
| `association.py` | Mahalanobis gate, likelihood-ratio score, Hungarian, ambiguity test |
| `evidence.py` | Log-odds belief; decay; negative evidence; lifecycle |
| `relevance.py` | Corridor geometry, time-to-encounter, announcement deadline |
| `store.py` | SQLite persistence, geohash queries, consolidation, statistics |
| `session.py` | Per-walk state: tracker, motion, alert ledger (in memory only) |
| `service.py` | The pipeline that connects all of the above |
| `api.py` | FastAPI router, all routes under `/api/memory` |
| `schema.sql` | Database schema |
| `__init__.py` | Package exports |

### Backend — other

| File | Purpose |
|---|---|
| `backend/utils/detector.py` | Dual-model ensemble + cross-model conflict resolution |
| `backend/utils/guidance.py` | Class-aware guidance: corridor geometry, priority, speech |
| `backend/utils/stabiliser.py` | Temporal stabilisation: smoothing, hysteresis, stable confidence |
| `backend/models/yolo11n.pt` | YOLO11n COCO weights (downloaded) |

### Evaluation — `backend/eval/` (new)

| File | Purpose |
|---|---|
| `simulate.py` | Walk simulator with timescale-decomposed GNSS error model |
| `eval_tracker.py` | **Real video, real inference**: duplicate suppression, cost |
| `eval_association.py` | Re-identification (B-cubed), ablation, GNSS robustness |
| `eval_relevance.py` | Corridor vs radius; lead time vs wasted budget |
| `eval_anticipation.py` | Warning lead time and deliverability |
| `test_end_to_end.py` | 61-check acceptance + regression test over HTTP |
| `test_guidance_matrix.py` | 32-check detection/guidance/voice matrix (cases A-N) |
| `test_memory_demo.py` | 14-check Path Memory demonstration (cases I/J/K + durability) |
| `run_all.py` | Runs everything, prints a consolidated table |

### Frontend

| File | Purpose |
|---|---|
| `src/pages/PathMemory.jsx` | The Path Memory page |
| `src/components/HazardMap.jsx` | Leaflet map with uncertainty rings |
| `src/hooks/useGeolocation.js` | Position, derived heading, graceful fallback |
| `src/components/MemoryVerification.jsx` | Live verification panel (real pipeline, real DB) |
| `src/api/memoryApi.js` | API client |

---

## 4. Files modified

| File | Change | Existing behaviour |
|---|---|---|
| `backend/app.py` | Imports; service init; router mount; `/detect` gains **optional** memory fields; `/status` gains a `path_memory` block; `/start-video` bug fix | **Preserved.** `/detect` with no new fields returns exactly the previous response |
| `frontend/src/App.jsx` | Added `/path-memory` route | Untouched |
| `frontend/src/components/Navbar.jsx` | Added "Path Memory" **before** "Civic Connect" | Untouched |
| `frontend/src/pages/LiveWebcam.jsx` | Opt-in Path Memory panel; rear-camera request at 720p; mirroring tied to the actual camera; class-aware overlay colours and labels; class-aware speech | **Preserved.** With Path Memory off the workflow is unchanged; the response keys it relied on are all still present |
| `frontend/src/pages/PathMemory.jsx` | Status legend, verification panel, real empty state | New page, extended |
| `backend/utils/video.py` | Output path derived from the module rather than `os.getcwd()` | Pre-existing bug fix |
| `frontend/package.json` | Added `leaflet@1.9.4` | — |

**Two pre-existing bugs fixed.** `/start-video` passed `None` as the input
path, so it always failed and left the global status at `error`; it now runs the
sample video its own docstring describes. And `utils/video.py` built its output
directory from `os.getcwd()` plus a literal `backend`, so the destination
depended on where uvicorn was launched from and a stray `backend/backend/` tree
appeared when it was launched from inside `backend/`. Both predate Path Memory
(confirmed against `git show HEAD:backend/app.py`).

**Zero new backend dependencies.** Everything uses numpy, scipy, OpenCV,
Ultralytics and stdlib `sqlite3`, all already in `requirements.txt`.

---

## 5. Model: what changed and why

**Kept:** `backend/models/best.pt` — your fine-tuned YOLOv8n, `nc=1`, class
`pothole`. Unchanged, so every pothole number already in the paper stays valid.

**Added:** `backend/models/yolo11n.pt` — YOLO11n COCO weights, filtered to 23
pedestrian-relevant classes.

**Why an ensemble rather than a retrain.** The dataset behind `best.pt` is not
on this machine — your own `paper/paper_inputs.md` records it as unrecoverable.
Retraining a multi-class model would mean discarding the one detector whose
accuracy the paper reports, in exchange for one that cannot be compared against
it. The ensemble adds classes with **published COCO accuracy and zero new
training data**. The label spaces are disjoint, so the merge is a concatenation
with no cross-model NMS.

**Why YOLO11n and not YOLOv8n for the second model.** Not for being newer: at
comparable cost it reports higher COCO accuracy (39.5 vs 37.3 mAP50-95) with
fewer parameters (2.6 M vs 3.2 M).

**Cost control.** The COCO model is lazy-loaded on first multi-class use. A
pothole-only session never pays for it.

**Verified working:** on `bus.jpg`, `bus → heavy_vehicle (0.94)`,
`person → person (0.89, 0.88, 0.86, 0.62)`. On 375 frames of your rural-road
clip it correctly detected **zero** COCO objects — there are none — so the added
classes contributed no false positives.

### Hazard taxonomy

**Static** (individual identity, re-identified across visits): `pothole`,
`debris`, `barrier`, `pole`, `street_furniture`, `vegetation`.

**Recurrent** (aggregated per place, not per object): `person`, `animal`,
`cycle`, `vehicle`, `heavy_vehicle`.

The split matters. A dog seen on Monday is not the dog seen on Friday; giving
each one a persistent identity would fill the database with records that can
never be re-identified and produce warnings like "known pedestrian ahead". What
*is* stable is the place, so these accumulate an encounter rate and warn as
"vehicles often here".

---

## 6. Database design

SQLite, WAL mode. Two tables plus a metadata table.

**`hazards`** — one row of scalars per remembered hazard (~200 bytes). Position,
positional variance, four geohash prefixes (gh5–gh8), belief in log-odds, decay
timestamp, severity accumulators, a scale descriptor (Welford), history counters
(observations / confirmations / visits / misses), encounter rate, status,
announcement counters.

**`observations`** — capped at 50 per hazard. Records the estimated **hazard**
position at that sighting, detector confidence, track length, quality, the
likelihood ratio applied, resulting belief, and the association score.

**Spatial index.** A bounded-radius query becomes an indexed `IN` over at most
nine geohash cells at a precision chosen so the 3×3 block is guaranteed to cover
the radius. **Verified over 20,000 random probes: zero points within 80 m fell
outside the block.** No PostGIS, no R-tree extension, no extra service.

**Growth control:** scalars only (never frames or video); capped observation
history; expired hazards garbage-collected after a retention window.

---

## 7. Path Memory algorithm

### 7.1 Tracking — one hazard, one observation

The detector re-detects the same pothole every frame. Writing all of those to
memory would inflate belief by however long the user looked at it, and give the
association step many chances to spawn duplicates. The SORT tracker converts
frames into tracks; one approach yields one observation, whose track length is
also the best available signal for separating a real hazard from a one-frame
false positive.

**Measured on real video** (375 frames, pothole inference at imgsz 960):
1262 raw detections → **58 observations, a 21.8× duplicate suppression**, at
**0.7 % of detection cost** (0.63 ms vs 89.4 ms per frame), 11.1 FPS end to
end. The earlier figures in this document (701 → 33 at 28.4 FPS) were taken at
imgsz 640, before the recall change in §5.

*Why not the Ultralytics tracker:* the live path is stateless HTTP with no
persistent source, and `persist=True` keeps one global tracker inside the model —
which would mix frames from two users in different cities. Path Memory needs one
tracker per walking session. ByteTrack/BoT-SORT also require `lap`, which is not
installed; SORT needs only `scipy.optimize.linear_sum_assignment`, which is.

### 7.2 Localisation — honest uncertainty, not depth

Range comes from the contact row of the box, mapped linearly and clamped to
0.8–12 m. **This is not depth estimation** and does not claim to be. What matters
is that the uncertainty is computed properly, summing three independent terms:
GPS accuracy², range σ (35 % of range + 1.2 m)², and lateral σ (range × sin 12°)².

A vague position does not break association — it *widens the gate*, which is the
correct response. With no heading available the hazard is placed at the fix with
inflated variance rather than guessing a bearing, because a guessed bearing puts
a hazard on the wrong side of the street permanently.

### 7.3 Hazard association — the identity problem

This is the technical core, and it was **rebuilt once on evidence**. The first
implementation associated each sighting independently and over-merged 41 % of
its records. Diagnosis showed the over-merged hazards were a median **12.5 m
apart** while localisation error was only **3.3 m** — separable in principle, so
the fault was the model, not the data.

The cause: consumer GNSS error is **autocorrelated**. Satellite geometry and
atmospheric delay are effectively constant over a three-minute walk and redrawn
by the next visit, so the whole constellation of one walk is displaced by nearly
the same vector. Independent association must absorb that bias into each
observation's variance, which inflates the gate past 30 m — wider than the
spacing between hazards.

**Four mechanisms, in order:**

1. **Pass-level constellation alignment** (`alignment.py`). Every type-compatible
   (sighting, memory) pair votes for the translation that would align them; true
   correspondences agree, false ones scatter; the densest weighted cluster wins.
   Votes are weighted by a Gaussian prior on offset magnitude — without it, an
   evenly spaced hazard row aligns with itself under a shift of one whole
   spacing, and the estimator picks the alias. **Fixing that took offset error
   from 17–21 m down to 0.6–1.7 m.**

2. **Mahalanobis gate** at the 95th percentile of χ²(2). The 99th was tried and
   measured worse: it reaches past the true match onto its neighbour.

3. **Likelihood-ratio score** of same-hazard against a Poisson new-hazard
   hypothesis, plus a weak appearance (scale) term, assigned by **Hungarian
   matching** so several sightings cannot all claim one memory.

4. **Ambiguity test.** If the best candidate does not beat the runner-up by a
   log-margin of 0.5, the match is *refused*. The dangerous case is a sighting
   whose true match was missed on this pass and which two neighbours explain
   equally well; committing is a coin flip and losing is irreversible. The margin
   was swept over {0, 0.5, 1.0, 1.5, 2.5} and 0.5 maximises B-cubed F1.

**Association is decided in the aligned frame but written in the unaligned one**,
so per-visit biases — zero-mean across visits — average out toward the truth
instead of anchoring every hazard to whichever visit saw it first.

5. **Consolidation** (`store.consolidate`). The ambiguity test trades merges for
   splits, which is only honest if splits are recoverable — so they are made
   recoverable. Records merge when they share a type, agree within the covariance
   gate, and were **never observed at the same time**. That last test is the
   decisive one: two records seen within the same couple of minutes are two
   objects that were both physically present, and no positional agreement should
   merge them.

### 7.4 Memory and confidence evolution

One scalar per hazard: log-odds `L` that it is still present.

```
seen again                L += LLR+     (detector confidence → likelihood ratio,
                                         scaled by observation quality, clamped)
looked for and not seen   L += LLR−     (= log((1−recall)/(1−fpr)) × visibility)
time passes               L *= 2^(−Δt/T)  (T is type-specific: pothole 120 d,
                                            debris 7 d, pole 365 d)
```

Three properties worth stating:

- **Absence decays toward ignorance, not disproof.** `L → 0` is `p = 0.5`,
  "unknown". A hazard unvisited for a year is not declared repaired; the next
  visit settles it. A timestamp-and-threshold scheme cannot express that.
- **Not seeing only counts when the system actually looked.** The negative update
  is gated by a visibility factor (lateral offset, closest approach, positional
  σ) and charged **once per hazard per approach**, never per frame.
- **No single detection can dominate.** The per-observation LLR is clamped: a
  detector reporting 0.99 is scoring a box, not the existence of a hazard at a
  place. Belief is built from repetition across visits.

**Lifecycle:** `provisional` → `active` → `aging` → `expired`, recoverable in
both directions. A hazard needs two distinct visits (≥ 10 min apart) before it
leaves `provisional`, so a single false detection can never produce an announced
hazard.

### 7.5 Context-aware relevance

Not a radius. The hazard is projected into the walking frame:

- `along_m`, `cross_m` — distance along and perpendicular to the direction of travel
- corridor half-width = 1.1 m + 1.5σ (capped at 12 m), σ from fix and memory
- time to encounter = `along / speed`
- announcement deadline = `TTE − τ − 1.5 s` — the latest the utterance may *start*

A hazard 30 m away on a parallel street has a large `|cross|` and is ignored; one
30 m directly ahead is not. Priority multiplies belief × severity × timing.

**Two limits, deliberately not equal.** The spatial horizon (80 m) bounds the
*query*; `MAX_TTE_S` (25 s) bounds the *warning*. At walking pace the time limit
binds first (≈ 34 m). The larger query horizon feeds the constellation alignment
with candidates; making them equal would starve it.

**No heading, no guessing.** When direction of travel is unknown (standing still,
no compass) the system falls back to an undirected warning capped at 22 m and
phrases it without a direction.

---

## 8. Live-camera and voice integration

`/detect` gained optional fields. **With none of them the request and response
are exactly as before.** With them:

1. Camera frame + GPS fix posted in **one** round trip (splitting it would double
   per-frame latency on a channel this project has spent effort measuring)
2. Detector runs; live guidance computed **first and independently**
3. Tracker updates; retired tracks localised, aligned, associated, written
4. Nearby memory retrieved and ranked by relevance
5. Negative evidence charged where the system passed and saw nothing
6. One memory warning selected, subject to the announcement ledger
7. **Arbitration:** the memory warning is spoken only if live guidance is
   `path clear` and the governor is not already speaking

**Alert suppression** (three independent gates):
- ≥ 6 s between any two memory alerts
- 90 s per-hazard cooldown
- re-arm requires travelling 60 m away — so passing the same hazard twice in one
  walk does not produce two warnings

**Phrasing** is kept short because the budget is real: `"known pothole ahead"`,
`"known pothole on the left"`, `"vehicles often here"`. The word *known* marks
the utterance as coming from memory rather than sight — the distinction the user
needs, because it means the hazard is not visible yet.

**Graceful degradation:** no GPS → memory reports itself inactive and detection
and guidance are untouched; no HTTPS → stated plainly; permission denied →
read-only; no heading → undirected warnings; COCO weights missing → pothole-only.

---

## 9. API

All new routes are under `/api/memory`, a namespace that did not previously exist.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/memory/hazards` | List/filter, or query near a fix |
| GET | `/api/memory/hazards/{id}` | Detail + observation history + belief timeline |
| GET | `/api/memory/stats` | Aggregates, all computed from the database |
| GET | `/api/memory/config` | Every tunable parameter (reproducibility) |
| GET | `/api/memory/taxonomy` | Hazard types and statuses |
| POST | `/api/memory/query` | Relevance for a position/heading (read-only) |
| POST | `/api/memory/observe` | Submit pre-computed detections (eval/video path) |
| POST | `/api/memory/session/{id}/end` | Flush a walk, commit in-flight tracks |
| POST | `/api/memory/hazards/{id}/confirm` | User: still there |
| POST | `/api/memory/hazards/{id}/dismiss` | User: it is gone (strong negative evidence) |
| DELETE | `/api/memory/hazards/{id}` | Permanent removal |
| POST | `/api/memory/maintenance` | Decay, consolidation, garbage collection |
| GET | `/api/memory/export` | CSV/JSON export (feeds Civic Connect) |
| GET | `/api/memory/sessions` | Active sessions (diagnostic) |

**Modified:** `/detect` (optional fields, backward compatible), `/status` (added
`path_memory` and `detector` blocks; `state` and `result` unchanged).

---

## 10. Privacy

The system stores **hazards, not journeys**.

- No user table, no session table, no trajectory table, no user identifier
  anywhere in the schema — **verified by the acceptance test**, which inspects
  `sqlite_master` and `PRAGMA table_info`
- Observation rows record the estimated **hazard** position, not the observer's
- Observation history is capped at 50 rows per hazard, so history cannot
  accumulate into a movement trail
- Session state (tracker, fixes, alert ledger) is in memory only and destroyed
  on session end or TTL expiry
- The fix buffer holds a handful of seconds, used only to derive heading

---

## 11. Testing results

### End-to-end acceptance — **61 checks, 61 passed**

Run over HTTP against the real server with the real detector loaded, using real
frames from `backend/videos/sample_video.mp4`.

| Scenario | Result |
|---|---|
| Existing endpoints respond | ✅ `/status`, `/speech-budget`, all 5 earcons |
| `/detect` unchanged without memory fields | ✅ all 8 legacy keys, no `path_memory` block, labels unchanged |
| **First visit** | ✅ hazards detected, located, stored as `provisional` |
| **Second visit** | ✅ **matched, 0 duplicates**, survived an ~8 m shared GNSS offset |
| **Different road** | ✅ 0 records within 150 m of a road 5 km away |
| **GPS disabled** | ✅ detection + guidance work, memory reports inactive, 0 records written |
| **Repeated detection** | ✅ 40 identical frames → +1 record |
| Lifecycle over elapsed time | ✅ provisional → active after 2 visits |
| Relevance on-path vs off-path | ✅ on-path relevant (TTE 18.5 s, deadline 15.4 s); off-path rejected `off_path` |
| Turning around | ✅ hazard becomes `behind` |
| No heading | ✅ capped at 22 m |
| User feedback | ✅ dismiss 0.580 → 0.064, confirm → 0.455 |
| Privacy | ✅ no trajectory/user tables or columns; history capped |
| Export + maintenance | ✅ CSV, decay, consolidation |

### Existing features — regression verified

`/status` ✅ · `/speech-budget` ✅ · all earcons ✅ · `/detect-video` ✅ (375
frames, "Pothole detected") · `/start-video` ✅ (now fixed) · `/output/output.mp4`
✅ · frontend build ✅ (2309 modules) · Home, Upload, Live Webcam, Vision
Insights, Civic Connect, System Status all still routed and building.

### Experimental results

**Tracking** — real video, real inference:

| Metric | Value |
|---|---|
| Duplicate suppression | **21.76×** (1262 → 58) |
| Tracking overhead | **0.7 %** of detection time (0.63 ms vs 89.4 ms) |
| End-to-end | **11.1 FPS** at imgsz 960 |

**Association / re-identification** — simulated, B-cubed (entity-resolution standard):

| Method | B³ F1 | P | R | dup. factor |
|---|---|---|---|---|
| No association | — | — | — | 6.00 |
| Independent association | 0.757 | 0.752 | 0.778 | 1.46 |
| **+ alignment + consolidation (full)** | **0.802** | 0.776 | 0.836 | **1.27** |
| Oracle-tuned fixed radius | 0.792 | — | — | 1.11 |

Duplicate reduction vs no association: **78.8 %**. Coverage: **100 %**. Gain
from alignment and consolidation: **+0.045 F1**. Against a single deployable
fixed radius across GNSS conditions: **+0.048 F1**.

**Robustness to GNSS quality** — the comparison that matters:

| Visit bias σ | Path Memory | Oracle radius (retuned) | Fixed 20 m radius |
|---|---|---|---|
| 2 m | 0.845 | 0.851 (15 m) | 0.834 |
| 5 m | 0.802 | 0.792 (20 m) | 0.792 |
| 9 m | 0.694 | 0.710 (30 m) | 0.646 |
| 14 m | **0.627** | 0.595 (30 m) | 0.503 |

Path Memory uses **one configuration** for every row. The radius baseline needs
retuning from 15 m to 30 m, and an oracle to know which — in deployment it does
not, and the noise level changes within a single walk. Mean gain over the
deployable fixed radius: **+0.048 F1**, rising to **+0.124** at the highest
noise condition tested (visit bias sigma = 14 m).

**Relevance — lead time vs wasted audio budget:**

| Rule | Lead time | Wasted utterances | Precision |
|---|---|---|---|
| **Corridor** | **21.7 s** | **3.3 %** | 0.967 |
| Radius 15 m | 8.4 s | 6.5 % | 0.935 |
| Radius 25 m | 16.4 s | 21.6 % | 0.784 |
| Radius 40 m | 27.2 s | 37.3 % | 0.627 |

To match the corridor's lead time a radius needs 40 m and wastes **11.2× more**
of the audio budget.

**Anticipation:**

| Metric | Detection only | Memory |
|---|---|---|
| Mean lead time | 6.48 s | **22.97 s** (3.54×) |
| Hazard coverage | 75.4 % | **100 %** |

Deliverability as the camera resolves less (rain, shadow, occlusion):

| Detection range | Det. lead | Sentence deliverable | Earcon | Memory |
|---|---|---|---|---|
| 10 m | 6.48 s | 100 % | 100 % | 99.7 % |
| 6 m | 3.52 s | 87.1 % | 100 % | 99.7 % |
| **4 m** | 1.99 s | **0 %** | 84.5 % | **99.7 %** |
| 2 m | 0.57 s | 0 % | 0 % | **99.7 %** |

Below ~6 m of usable detection range a spoken sentence can never be delivered in
time. Memory is flat, because a remembered hazard is known whether or not the
camera can currently resolve it.

---

## 11a. Debugging round: detection, guidance and voice

Nine defects were found by running the system rather than reading it. Each is
recorded with the measurement that identified it and the measurement that
confirms the fix.

### 1. Uploaded-video boxes blinked

**Cause.** The video loop ran inference on every third frame and drew boxes
*only* on those frames, writing the other two out untouched. The box was
absent two frames in every three — a one-in-three duty cycle, not a detector
problem at all.

**Fix.** Inference is still strided, but the overlay is drawn on every frame
from the tracker state (`utils/stabiliser.py`), so a hazard that stays in view
keeps a continuous box. Held boxes are drawn dashed, so the annotated video
never implies the detector fired on a frame where it did not.

**Measured.** Frames carrying a drawn box: **28 % → 89 %** (105/375 → 335/375).

### 2. Live detection was too weak, then broke outright

**First cause.** Inference ran at the model's native 640, so a distant pothole
was letterboxed below what the detector resolves. Raising the pothole inference
size to 960 gave **+32 % detections** (95 → 125 on 25 frames of
`sample_video.mp4`) with **zero** false positives on non-road controls and the
confidence threshold untouched at 0.35.

**Then it stopped working entirely** — see §11c, which supersedes the imgsz
figures above. Chasing that regression produced the governing equation for this
whole problem, which is worth stating once:

> Ultralytics letterboxes a frame so its long side becomes `imgsz`. An object
> covering fraction *f* of the frame therefore occupies **`model_px = f × imgsz`**
> pixels in the tensor the model sees. **Capture resolution cancels out.**
> Sending a bigger frame does not make the object bigger to the model.

Measured floor: detection is reliable above ~290 model px, marginal from 210 to
290, and fails below. The confidence threshold is not the lever; `model_px` is.

### 3. Guidance ignored the detected class

**Cause.** The guidance rule split the frame into vertical thirds and worded
every outcome as a pothole. A confident `person 0.94` was announced as "pothole
detected", because the rule never read the class.

**Fix.** A class-aware engine, `utils/guidance.py`. It uses a
perspective-corrected walking corridor instead of fixed thirds, ranks hazards by
class severity × confidence × proximity × corridor overlap, and builds the
sentence from the actual detected class.

### 4. Priority ignored what was blocking the path

**Fix.** An in-corridor hazard gets a blocking bonus (×1.7, and a further ×1.25
for classes that cannot be safely walked around), so a person standing in the
corridor outranks a higher-severity pothole beside it. Verified:
`person CENTRE + pothole off-corridor → "Person ahead. Stop."`

### 5. Centre obstacles produced arbitrary steering

**Fix.** Explicit geometry. An obstacle occupying the corridor produces a stop;
one to the side produces a steer away from that side; and when the union of
obstacles covers 80 % of the corridor width the instruction is
**"Path blocked. Stop."**

### 6. Voice was generic and could spam

**Fix.** Speech carries the class-aware sentence. The governor is keyed on the
*meaning* of the decision (`action | hazard_type | zone`) rather than on the
sentence or the bare command, so it re-announces when a dog replaces a pothole
in the same place and stays quiet while nothing has changed.

**Measured.** Over 12 identical consecutive frames, **2 requested speech**.

### 7. A person could be reported as a pothole

**Cause.** The pothole specialist was fine-tuned on road surfaces and has never
been shown a person. Presented with one it can emit a low-confidence box, and
because that box is large and low in frame it scored as an urgent near hazard.

**Fix.** Cross-model conflict resolution in `utils/detector.py`. The models have
disjoint label spaces, so the conflict is settled by authority rather than by
comparing two incomparable scores: a pothole box overlapping a confident
(≥ 0.55) person / animal / vehicle detection is discarded. Verified to suppress
correctly, and verified **not** to over-suppress on a weak (0.45) object, a
non-overlapping object, or a static one such as a bench.

### 8. Path Memory created a duplicate on every run

**Cause, found by instrumentation.** With no heading available — the normal
case for a stationary user — `localise` correctly places every detection at the
user's own fix rather than guessing a bearing. All candidates then sit at the
same point, so the best and second-best association scores are *identical*, the
ambiguity margin can never be met, every observation is refused, and a fresh
record is created on every pass.

**Fix.** The ambiguity test now counts a runner-up as a genuine alternative only
if it is **separable** from the winner — their positions differing by more than
the combined covariance gate. Two records that no observation could tell apart
are not competing explanations, and refusing to choose between them protects
nothing while guaranteeing unbounded duplication.

**Measured**, five identical runs from an empty database at a ±91 m indoor fix:

| run | outcome | records | observations | confidence | position ± |
|---|---|---|---|---|---|
| 1 | NEW | 2 | 1 | 53.1 % | 91.3 m |
| 2 | MATCHED | 2 | 2 | 56.1 % | 64.5 m |
| 3 | MATCHED | 2 | 3 | 59.1 % | 52.7 m |
| 4 | MATCHED | 2 | 4 | 62.1 % | 45.6 m |
| 5 | MATCHED | 2 | 5 | 64.9 % | 40.8 m |

### 9. Memory confidence was pinned at 50 %

**Cause.** `observation_quality` multiplied GPS accuracy into the *existence*
belief. Positional uncertainty already flows into `pos_var_m2`, so this counted
it twice and coupled two unrelated things: how precisely the phone knows its own
position says nothing about whether the detector is looking at a pothole. On a
91 m fix the quality came out at 0.015, and a hazard seen twenty times stayed
indistinguishable from one seen once.

**Fix.** Existence is evidenced by track length and detector confidence. Range
and GPS accuracy keep a weak influence — a detection at the far edge of usable
range is genuinely a less reliable *detection* — but neither can veto.

**Measured.** Confidence climbs 53.1 % → 64.9 % over five observations (table
above) instead of remaining at 50.1 %.

### Confidence jitter

Track-averaged confidence replaces the per-frame score. Over 120 real video
frames the mean frame-to-frame confidence change fell from **0.058 to 0.0155**,
a 3.7× reduction. The raw stream visibly swings 0.85 → 0.52; the stabilised one
holds 0.79 → 0.82.

### GPS accuracy

Nothing is faked. The reported accuracy is displayed and stored unchanged, and a
fix worse than 40 m is explained on screen as WiFi or IP positioning rather than
a satellite lock. Field mode still refuses to write above 35 m — verified: a
91 m fix is rejected with `gps_accuracy_91m_exceeds_ceiling_35m`. The explicit
verification mode raises that ceiling to 200 m so the pipeline can be
demonstrated indoors, stamps its records `stationary_test` so they stay
separable from field data, and carries the real uncertainty through — which is
why the position uncertainty above starts at 91 m and shrinks only as
observations fuse.

---

## 11c. Live-detection regression, and video throughput

### The live camera stopped detecting

Raising inference to a fixed imgsz 960 was correct in isolation, but it shipped
alongside a client change that requested a 720p capture — and the two together
broke live detection completely. Two compounding effects, both measured:

1. **The webcam widened its field of view for 16:9.** Template-matching the
   640×480 view inside the 1280×720 view of the same scene locates it at
   **scale 0.75, score 0.998**. The same held-up object therefore covered only
   three quarters of the frame fraction it used to.
2. **A fixed imgsz on a wider frame shrinks the object in the tensor.** At
   imgsz 960 a 1280-wide frame gives `model_px = 0.75 × f × 1280`, where a
   640-wide frame gave `1.5 × f × 640`.

Together they cut `model_px` by half — straight through the ~290 floor. Nothing
errored; detection simply stopped, which is why it read as "completely
non-functional".

**Fix, entirely server-side so it is robust to whatever a client sends:**

- **Aspect normalisation.** A frame wider than 4:3 is centre-cropped to 4:3
  before pothole inference. On a 16:9 webcam this recovers exactly the field of
  view the 4:3 mode had and raises *f* by 4/3. Boxes are mapped back to
  full-frame coordinates, so overlay, guidance geometry and Path Memory
  localisation are unaffected. The **general** detector still sees the full
  uncropped frame, so a person approaching from the side is not lost.
- **An explicit imgsz budget.** Detection is monotonic in `imgsz`, so there is
  no interior optimum: the right size is the largest the budget allows. Live
  uses **1120**, which detects a pothole at 30 % of a 4:3 frame where 960
  detects nothing (336 vs 288 model px), at 154 ms against 121 ms. 1280 was
  rejected — a further 60 ms for identical detections on the 16:9 crop.
- The client now prefers a 4:3 capture, but nothing depends on it.

**Verified on the real laptop webcam**, pothole image held in front of it:

| held size | detections | guidance |
|---|---|---|
| 55 % | 8 | Pothole ahead. Stop. |
| 40 % | 6 | Pothole ahead. Stop. |
| 30 % | 5 | Pothole ahead. Stop. |
| 22 % | 2 | Pothole ahead. Move left. |
| nothing held | 0 | Path clear |

A regression guard is now in `test_guidance_matrix.py` (case R): a pothole at
30 % of the frame must be detected at **both** aspect ratios, so a client-side
capture change can never silently break detection again.

### Non-road objects were labelled "Pothole"

A hand, arm or body in front of the camera was sometimes boxed and labelled
"Pothole". Traced to a single line: cross-model conflict resolution — the step
that vetoes a pothole box drawn over a person — lives inside the multi-class
branch of `DetectorStack.detect`, and multi-class was **opt-in and off by
default**. The live camera therefore ran the pothole specialist alone, with
nothing able to overrule it. The same default was why guidance could not name a
person or a dog.

**Fix 1 — the general detector always runs on the live path.**
`hazard_classes` now defaults to `all`; `hazard_classes=pothole` still forces
the original single-class path explicitly.

**Fix 2 — an implausible-size guard.** Conflict resolution cannot help when the
general detector sees nothing to object to, and measured here it often does not:
a person crop zoomed 2× or more (an arm or hand filling the view) produces *no*
COCO detection, because COCO is trained on whole people. So a second,
independent guard was added from what a pothole physically is — a road-surface
defect never fills the view:

| | box area as fraction of frame |
|---|---|
| real potholes (1262 detections) | median 0.007, p99 0.079, **max 0.101** |
| a pothole photo held to fill the whole frame | **max 0.053** |
| guard | **0.25** |

The guard sits 2.4× above the largest legitimate box ever observed and rejects
**0.00 %** of real detections. It applies to the pothole class only — a person
or vehicle legitimately can fill the frame.

**Rejected on evidence:** a ground-plane gate (requiring the box bottom below
the horizon) was measured first and discarded — it would reject 9.4 % of real
potholes at 0.35 and 21.4 % at 0.42, because distant potholes sit near the
vanishing point.

### Guidance zones ignored the camera centre

Zone was decided by how much of the walking corridor a box overlapped. At the
bottom of the frame the perspective corridor is at its widest, so a large object
hard against the left edge still had most of its area inside it, scored as
"centre", and was announced as "ahead, stop" when the correct instruction was
"on the left, move right".

**Fix.** The zone is now decided by position relative to the centre of the view:
an object is in the walking path when it *straddles the centre line*, which is
exactly when stepping aside requires choosing a side. Otherwise it lies to
whichever side its own centre falls. Verified for pothole, person and dog at
left / centre / right, and under preview mirroring.

### PyTorch was running on one core

Inspected at runtime, Ultralytics had left the intra-op thread count at 1, then
8, on a 20-core host. Setting it explicitly at boot:

| threads | imgsz 960 | imgsz 1120 |
|---|---|---|
| 1 | 189 ms | 241 ms |
| 8 | 194 ms | 247 ms |
| **16** | **128 ms** | **158 ms** |

### Uploaded video was too slow

**22.0 s → 5.7 s for a 375-frame clip (3.9×)**, with box continuity *improving*
from 89 % to 95 % of frames.

The two dominant costs were not where they looked. Profiling the loop stage by
stage, then replicating it exactly offline, found:

| configuration | time |
|---|---|
| stride 6, batch 8, **write queue 64** | 16.0 s |
| stride 6, batch 8, write queue 128 | 12.2 s |
| **stride 6, batch 12, write queue 128** | **7.2 s** offline, **5.7 s** in-server |

The write queue was the single largest bottleneck: encoding costs ~7 ms a frame
while the draw loop produces frames far faster, so a shallow queue filled and
the main loop blocked on the encoder instead of starting the next chunk of
inference. Batch size mattered more than stride.

The measurement that shaped this: dropping imgsz for speed is not available.

| imgsz | stride | inference | tracked hazards |
|---|---|---|---|
| 960 | 2 | 17.6 s | 97 |
| 960 | 4 | 8.5 s | 89 |
| **640** | 2 | 7.7 s | **48** |

At 640 the number of tracked hazards collapses by half — a real loss of
detection, not a saving. So quality is held at imgsz 960 and the speed comes
from three places that do not touch it:

- **Stride 4 instead of 2**, adaptive on clip length. Consecutive frames are
  highly redundant and the tracker supplies continuity between them.
- **Batched inference** over the strided frames, amortising per-call overhead.
- **A writer thread**, so encoding overlaps inference instead of following it.

To keep a larger stride from reintroducing stepping, boxes on non-inference
frames are carried forward along the velocity the tracker has already
estimated (`DetectionStabiliser.render`). This is presentation only — a box is
drawn exactly when a confirmed track exists; extrapolation decides only *where
within its motion* it is drawn.

---

## 11b. Path Memory verification workflow

The Path Memory page carries a **Live Verification** panel
(`frontend/src/components/MemoryVerification.jsx`) that runs the real pipeline
from wherever you are sitting. It shows GPS state and real coordinates, opens
the camera, and on **Record observation** captures a burst of frames, posts each
to `/detect` with `memory=true` and `memory_source=stationary_test`, then closes
the session so tracks in flight are committed. It reports NEW / MATCHED / NO
WRITE, the hazard id, observation count, visits, confidence, severity, first and
last observed time, and position uncertainty — all read back from the database.

**Query this location** performs a read-only retrieval and reports what memory
holds there and what is relevant to the current heading.

Run it once to create a hazard, then again without moving: the second run must
report MATCHED with a rising observation count. That is the demonstration.

Scripted equivalent: `python backend/eval/test_memory_demo.py --base <url>`.

---

## 12. Known limitations

1. **The association, relevance and anticipation experiments are simulated.**
   Scoring cross-visit re-identification requires surveyed hazard positions and
   repeated traversals, which do not exist for this project. Every report labels
   this. Detection and tracking are measured on real video and real inference.
2. **No user study.** The audio-budget argument rests on measured durations, not
   on blind pedestrians' judgements of whether the warnings help. This remains
   the binding limitation on the project as a whole.
3. **Range estimation is ordinal, not metric.** No camera intrinsics, no depth
   network. The system is built to tolerate that (the gate widens with
   uncertainty) but a calibrated camera height and pitch would sharpen
   localisation considerably.
4. **`DETECTOR_RECALL = 0.70` in the evidence model is an assumption**, not a
   measurement of `best.pt`. It governs how fast negative evidence expires a
   hazard. Measuring it requires labelled ground truth on the evaluation clip,
   which the project does not have.
5. **Multi-class detection is unvalidated on your domain.** COCO accuracy for
   person/vehicle classes is published, but not measured on Indian road scenes
   with a hand-held phone. The guidance matrix confirms the classes are detected
   and correctly worded; it does not establish accuracy on your streets.

5a. **The guidance geometry is uncalibrated.** The walking corridor is a
   trapezoid in image space with hand-set constants (7 % of frame width at the
   horizon, 40 % at the feet). It is a reasonable model of a forward-facing
   camera at chest height and it behaves correctly in the position tests, but it
   has not been calibrated against a measured camera pose, and a phone held at a
   markedly different angle will shift the corridor.

5b. **Class severities are assigned, not derived.** The base severity of each
   hazard type (pothole 0.85, person 0.35, vehicle 0.90, …) encodes a judgement
   about how much harm walking into that class causes a blind pedestrian. It is
   defensible but it is not measured, and it is the parameter most worth
   revisiting with input from actual users.

5c. **imgsz 960 was chosen on one clip.** The +32 % recall and zero false
   positives were measured on 25 frames of `sample_video.mp4` plus non-road
   control images. That is a real measurement on real inference, but it is one
   scene; a larger, labelled set would be needed to state precision and recall
   rather than detection yield.
6. **Heading on desktop browsers is derived from displacement**, so it needs ≥ 3 m
   of movement and is unavailable when standing still.
7. **Recurrent-hazard encounter rates are implemented but barely exercised** — the
   evaluation clip contains no people or vehicles.
8. **Consolidation is O(n²)** over hazards in a 250 m radius. Fine at city scale
   for one user; a shared multi-user deployment would want it batched offline.
9. **Single-writer database.** SQLite suits a single-user deployment; a shared
   hazard memory across many users needs a server-side store and a merge policy.

---

## 13. How to run

### Backend

```bash
cd C:\DOW\PathSense
.venv\Scripts\activate
python -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

The database is created automatically at `backend/data/path_memory.db`.
Override with `PATHSENSE_MEMORY_DB`.

### Frontend

```bash
cd frontend
npm install        # once, for leaflet
npm run dev        # http://localhost:5173
```

### Using Path Memory

1. Open **Live Webcam**
2. Tick **Path Memory (uses location)** and allow location
3. Optionally tick **All hazard types** for the full taxonomy
4. Enable the camera and walk
5. Open **Path Memory** in the navbar to see what was remembered

> Location requires HTTPS or `localhost`. On a phone over LAN, serve over HTTPS
> or use a tunnel — the page says so plainly if the context is insecure.

### Evaluation

```bash
# everything, with the consolidated table
python backend/eval/run_all.py --base http://127.0.0.1:8000

# individually
python backend/eval/eval_tracker.py         # real video
python backend/eval/eval_association.py --trials 10 --visits 6
python backend/eval/eval_relevance.py --trials 15
python backend/eval/eval_anticipation.py --trials 20
python backend/eval/test_end_to_end.py --base http://127.0.0.1:8000
```

Results land in `backend/eval/results/*.json`.
