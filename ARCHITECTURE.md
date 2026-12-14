# ARCHITECTURE.md — the system as measured

The architecture the paper describes. Every latency is measured, not estimated;
sources are named per stage.

---

## Pipeline

```
                       camera frame (1280x720, client polls every 110 ms)
                                        |
        +-------------------------------+-------------------------------+
        |                    PERCEPTION LAYER                           |
        |                                                               |
        |   +---------------------------+   +-----------------------+   |
        |   | Pothole detector          |   | General detector      |   |
        |   | YOLOv8n, 3.01 M params    |   | YOLO11n, COCO 80-class|   |
        |   | 1 class: pothole          |   | person/vehicle/animal |   |
        |   | fine-tuned, always on     |   | loaded on demand      |   |
        |   | ~31.9 ms/frame (CPU)      |   | ~31.5 ms/frame (CPU)  |   |
        |   +-------------+-------------+   +-----------+-----------+   |
        |                 |          disjoint label     |               |
        |                 |          spaces, no overlap |               |
        |                 +------------+----------------+               |
        +------------------------------|--------------------------------+
                                       v
        +-------------------------------------------------------------+
        | STABILISATION       backend/utils/stabiliser.py   0.93 ms    |
        | IoU association across frames + hold                        |
        | *** dominant mechanism: 86 -> 28 command changes,            |
        |     median stable command 80 ms -> 360 ms (4.5x) ***         |
        +-------------------------------|-----------------------------+
                                        v
        +-------------------------------------------------------------+
        | GUIDANCE LAYER                                    0.03 ms    |
        |  urgency.py   proximity proxy: sqrt(area) + contact row      |
        |  guidance.py  zone by straddling the camera centre line      |
        |               -> command in {path clear, pothole ahead,      |
        |                  move left, move right, ...}                 |
        +-------------------------------|-----------------------------+
                                        v
        +-------------------------------------------------------------+
        | AUDIO LAYER                                                  |
        |  governor.py   dwell gate D = alpha * tau         0.01 ms    |
        |                admits a command only once it has held for D  |
        |  encoding      sentence tau=1631 ms | word 1302 | earcon 167 |
        +-------------------------------|-----------------------------+
                                        v
                              speaker  (tau ms of channel time)

        [ Path Memory: persistent GNSS-associated hazard store.
          Implemented, evaluated in SIMULATION ONLY, not a paper claim. ]
```

## The cost asymmetry the paper is about

| | Time |
|---|---|
| Whole perception → decision chain | **33–52 ms** (load-dependent) |
| Speaking one sentence | **1631 ms** |
| Playing one earcon | **167 ms** |

**Computation is 3–6% of the cost of saying the result.** Every stage after the
detector is sub-millisecond, so optimising them cannot matter. This is the
architectural fact the contribution rests on.

## Why two detectors (verified, not asserted)

`research/results/detector_roles.json`:

* class overlap between the two models: **none**;
* COCO contains **no** road-surface-defect class;
* over 133 images containing **307 annotated potholes**, the general detector
  reported **0** potholes, while correctly reporting 159 people, 113 cars,
  49 motorcycles in the same frames;
* the pothole detector on a street scene with a bus and 4 people: **no
  detections** — it cannot name them.

Neither can be deleted. Whether a *third, unified* model would be better is an
open question with a written experiment plan (`UNIFIED_DETECTOR_EXPERIMENT.md`
U2) and a decision rule fixed in advance.

## Layer ownership of the contribution

| Layer | Role in the paper |
|---|---|
| Perception | **not a contribution** — standard YOLO, reported honestly, cross-road mAP@0.5 ≈ 0.08–0.10 |
| Stabilisation | prior art (ADAS warning suppression), but **measured** here as the dominant mechanism |
| Guidance | implementation detail |
| **Audio** | **the contribution**: measuring the channel, the world-vs-perception decomposition, and the dwell rule `alpha·tau < stable command lifetime` |
| Path Memory | future work, simulation-only |

## Measurement sources

| Quantity | Artefact |
|---|---|
| Per-stage latency | `research/results/latency.json`, `latency_model_compare.json` |
| Detector roles / label spaces | `research/results/detector_roles.json` |
| Command churn, world vs perception | `jitter.json`, `command_churn_best_original.json` |
| Stabiliser effect, dwell rule | `dwell_rule.json` |
| Factorial ablation | `ablation.json` |
| tau per encoding | `paper/data/tau_encoding.json` (85 rendered WAVs) |
