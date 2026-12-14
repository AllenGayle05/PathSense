# NOVELTY_AND_DEMO_AUDIT.md

Audit of what the conference presenter layer changed, and what it did not.

## Verdict

> **Presentation/demo layer only; core research mechanism unchanged.**

`research/experiments/demo_presenter.py` is a new file that calls the existing
public HTTP API. It adds no code to the Path Memory package, changes no
constant, and writes nothing to the database directly.

---

## 1. The research contribution (unchanged)

> Route-aware persistent hazard memory for repeated pedestrian traversals, with
> independent-visit confirmation and memory-based anticipatory warnings, while
> distinguishing persistent road-surface hazards from transient obstacles.

## 2. Algorithm components — verified untouched

| Component | File | Status |
|---|---|---|
| `REVISIT_GAP_S = 600` | `pathmemory/evidence.py` | unchanged |
| `CONFIRM_VISITS = 2` | `pathmemory/evidence.py` | unchanged |
| `P_ACTIVE = 0.65`, `P_AGING = 0.35` | `pathmemory/evidence.py` | unchanged |
| `L_MAX / L_MIN = ±6.0`, LLR clamps | `pathmemory/evidence.py` | unchanged |
| `classify()` lifecycle | `pathmemory/evidence.py` | unchanged |
| Positive / negative evidence, decay toward ignorance | `pathmemory/evidence.py` | unchanged |
| Association, Mahalanobis gate, Hungarian assignment | `pathmemory/association.py` | unchanged |
| Pass-level GNSS alignment | `pathmemory/alignment.py` | unchanged |
| STATIC vs RECURRENT taxonomy | `pathmemory/taxonomy.py` | unchanged |
| GPS write ceilings (35 m live / 200 m verification) | `pathmemory/service.py` | unchanged |
| `MIN_TRACK_LEN_FOR_MEMORY = 4` | `pathmemory/service.py` | unchanged |
| Live-vs-memory arbitration | `backend/app.py` `/detect` | unchanged |
| Detector `best.pt`, conf 0.35, NMS IoU 0.45 | `backend/models`, `utils/detector.py` | unchanged |

The presenter uses only: `POST /detect`, `POST /api/memory/session/{id}/end`,
`GET /api/memory/hazards`, `GET /api/memory/hazards/{id}`, `POST /api/memory/query`.

## 3. What the presenter adds

Two modes over the existing API:

* `--seed` — replays real road video along a scripted route, ends the session so
  in-flight tracks flush, and reports what memory did. Run twice, more than
  `REVISIT_GAP_S` apart. **It waits out the real interval; it does not shorten
  it.** If the two runs are too close, nothing is promoted and it says so.
* `--live` — reads back what the algorithm decided: the active hazard, its
  observation timestamps and the gap between them, the evidence trail
  (per-observation LLR and running log-odds), anticipatory retrieval with the
  camera off, a fresh provisional record written live, a transient obstacle that
  stays non-anticipatable, and the vision/memory arbitration.

**Explicitly not done:** no direct database writes, no setting `visits`, no
injected `active` status, no fabricated warning, no shortened interval, no
threshold change.

## 4. What the controlled replay validates

Real in this setup: road video frames, the detector, the tracker, association,
Bayesian evidence, the lifecycle state machine, the SQLite database, and **the
wall-clock timestamps that decide whether two observations are one visit or two**.

It therefore demonstrates:

1. A first sighting opens a **provisional** record; one visit cannot promote it.
2. Repeated frames **within one traversal** do not inflate the visit count.
3. A second visit past the interval promotes to **active** — by
   `evidence.classify()`, from real timestamps.
4. Static hazards become **anticipatable**; recurrent ones never do.
5. Memory retrieves and ranks a hazard **with the camera off**.
6. Live warnings outrank memory; memory speaks only into an idle channel.
7. The evidence trail explains **why** a hazard was promoted.

## 5. What it does NOT validate

1. **No real-world field validation.** Nobody walked a route.
2. **GPS is scripted, and this is the sharpest gap.** The association layer is
   *designed around correlated GNSS error* — that is what `alignment.py` and the
   Mahalanobis gate exist for. A clean scripted track does not exercise any of
   it. **That component is implemented but unvalidated.**
3. **No blind or visually impaired participants**, and no user study.
4. **Detector performance is unchanged, and its cross-road generalisation is
   unmeasured.** `best.pt` has *no valid cross-road number*: the shipped dataset
   contains only 12 drive-disjoint images (see `MODEL_EXPERIMENTS.md` §2). The
   only clean cross-road measurements come from models retrained on
   drive-disjoint splits, which reach mAP@0.5 0.0417-0.0801 and recall 0.169 at
   conf 0.35 (`recall_threshold_v2_default_crossroad.json`, model
   `runs/v2_default`) - **those figures belong to a retrained model, not to the
   deployed detector.** Memory is an additional knowledge source, not a recall
   fix.
5. **One route, one video, one operator, one machine.**
6. Indoor GPS is genuinely ~92 m; the demo uses the documented verification
   ceiling. Records are tagged `source="stationary_test"` so they can never be
   confused with field data.

## 6. Claims that are safe

* "We implement route-aware persistent hazard memory with independent-visit
  confirmation, and demonstrate its specified behaviour end to end through the
  deployed HTTP interface against a real database."
* "A hazard is promoted only after observations separated by more than the
  revisit interval; repeated frames within a single traversal do not promote."
* "Persistent road-surface hazards and transient obstacles are separated by
  class, and only the former can produce anticipatory warnings."
* "Live detection outranks memory; the anticipatory channel is used only when
  the live channel is idle."
* "Evaluation is controlled indoor replay of recorded road video along a
  scripted coordinate track. This is a functional demonstration, not a field
  study."

## 7. Claims that must NOT be made

* ✘ first-ever / novel persistent hazard memory
* ✘ state-of-the-art detection, or any improvement in detector mAP/recall
* ✘ real-world field validation, or that a route was physically traversed
* ✘ validated for blind or visually impaired users
* ✘ any safety guarantee, or that the system is a mobility aid
* ✘ that the GNSS association layer is validated
* ✘ statistical significance from one route

## 8. Suggested limitations paragraph

> Path Memory is evaluated by controlled indoor replay: recorded road video is
> processed by the unmodified detection and memory pipeline against a scripted
> coordinate track, with visits separated by real elapsed time so that the
> independent-visit rule operates unmodified. This validates the mechanism's
> specified behaviour but is not a field study. In particular, the scripted
> track does not reproduce the correlated GNSS error the association layer is
> designed to absorb, so that component remains implemented but unvalidated. No
> blind or visually impaired participants were involved. The deployed
> detector's cross-road generalisation is unmeasured rather than measured-poor:
> the dataset holds too little drive-disjoint data to compute it, and the
> cross-road figures that do exist (mAP@0.5 0.0417-0.0801) belong to models
> retrained on drive-disjoint splits, not to the deployed checkpoint. That is a
> limitation of the perception stage rather than of the memory mechanism. Field
> validation is future work.
