# PRESENTER_VERIFICATION.md

Test evidence for the indoor conference presenter
(`research/experiments/demo_presenter.py`). Companion to
`NOVELTY_AND_DEMO_AUDIT.md`, which records *what* changed; this records *what
was verified*.

**Verdict: presentation/demo layer only; core research mechanism unchanged.**

---

## 1. Frozen components — verified at original values

| Component | File:line | Value | Git |
|---|---|---|---|
| `REVISIT_GAP_S` | `pathmemory/evidence.py:69` | `600.0` | unchanged |
| `CONFIRM_VISITS` | `pathmemory/evidence.py:68` | `2` | unchanged |
| `P_ACTIVE` / `P_AGING` | `pathmemory/evidence.py:66-67` | `0.65` / `0.35` | unchanged |
| `L_MAX` / `L_MIN` | `pathmemory/evidence.py:45-46` | `+6.0` / `-6.0` | unchanged |
| `MIN_TRACK_LEN_FOR_MEMORY` | `pathmemory/service.py:52` | `4` | unchanged |
| `MAX_GPS_ACCURACY_FOR_WRITE_M` | `pathmemory/service.py:57` | `35.0` | unchanged |
| `MAX_GPS_ACCURACY_FOR_VERIFICATION_M` | `pathmemory/service.py:74` | `200.0` | unchanged |
| `MAX_VIDEO_IMGSZ` | `utils/detector.py:234` | `960` | unchanged |
| Detector operating point | `utils/detector.py:166` | conf `0.35`, IoU `0.45` | unchanged |

Files with **zero diffs, ever**: `evidence.py`, `association.py`,
`alignment.py`, `taxonomy.py`, `tracker.py`, `localise.py`, `relevance.py`,
`session.py`.

`backend/models/best.pt` — sha256 `ad678b86fcb41d15f8158d69…`, 6 248 810 bytes,
mtime 2025-12-25, **0 git modifications**. Identical to the hash recorded in
`OVERNIGHT_COMPLETION_REPORT.md` before any of this work began.

## 2. Regression — run twice, back to back

| Suite | Run 1 | Run 2 |
|---|---|---|
| `test_guidance_matrix.py` | 44/44 | 44/44 |
| `test_memory_demo.py` | 14/14 | 14/14 |
| `test_end_to_end.py` | 62/62 | 62/62 |
| `demo_lifecycle.py` | 16/16 | 16/16 |
| `verify_claims.py` | 73/73 | 73/73 |
| **Total** | **209/209** | **209/209** |

Frontend `npm run build`: succeeds, 2309 modules, 0 errors.

## 3. Promotion by the real algorithm — not injected

Two `--seed` runs at the demo site, separated by a **real 615 s wait**:

* visit 1 → 6 records, all `provisional`, `visits=1`
* visit 2 → `{'active': 5, 'aging': 1}`; the database records a **639 s** gap
  between first and last observation

Nothing was written to the database directly. No `visits` value was set. No
`active` status was injected. The promotion came from `evidence.classify()`
reading real wall-clock timestamps.

Evidence trail read back from `GET /api/memory/hazards/{id}` — belief climbing
across observations:

```
observation 1   11:49:41   detector=0.75  llr=+0.882  -> belief 70.7%
   ...
observation N   12:00:19   detector=0.48  llr=+0.038  -> belief 94.5%
elapsed 639 s  >= REVISIT_GAP_S (600)  -> counted as two separate visits
```

## 4. Behaviours demonstrated through the deployed HTTP interface

| # | Behaviour | Result |
|---|---|---|
| 1 | First sighting opens a `provisional` record | verified |
| 2 | Repeated frames within one traversal do not inflate `visits` | verified |
| 3 | Second visit past the interval promotes to `active` | verified (5 hazards) |
| 4 | Static hazards become anticipatable; recurrent never do | verified |
| 5 | Memory retrieves and ranks a hazard with the camera off | verified |
| 6 | Live detection outranks memory | verified |
| 7 | Memory speaks only into an idle live channel | verified |

Arbitration, section 6 of `--live`:

* pothole frames → `guidance='pothole ahead'`, `warning_source=vision`
* clear frame → `memory_speak=True`, `'known pothole ahead'`,
  hazard `42d1b8e50810` at 30.33 m, `status=active`, belief 0.9971

## 5. Existing features — still working

| Check | Result |
|---|---|
| `/status`, `/speech-budget`, `/api/memory/{stats,events,taxonomy,hazards}` | all 200 |
| `pothole_loaded` / `coco_loaded` | `true` / `true`, 11 hazard types |
| `POST /detect` (image) | `guidance='pothole ahead'`, 5 detections |
| `POST /detect-video` | 375 frames, 63 inferred, stride 6, 7.16 s, 52.4 fps |
| Served video codec | `h264`, `browser_playable=true` |
| Served video decode | 375/375 frames decode, 10/10 sampled frames non-blank |

The output file's `moov` atom sits at 100 % of the file — it plays, but it is
not `faststart`-optimised for progressive streaming. Not a regression; noted.

## 6. Provenance of the current database — read before demonstrating

87 records, mixed provenance:

| `source` | n | Written by |
|---|---|---|
| `stationary_test` | 62 | the presenter — correctly tagged, as required |
| `live` | 15 | **`backend/eval/test_end_to_end.py`** — synthetic test data |
| `e2e` | 10 | `test_end_to_end.py` |

**Every record the presenter created is tagged `stationary_test`.** Verified at
the demo site: 32/32 records, `source='stationary_test'`, zero exceptions.

The 15 rows tagged `live` are **not field data**. `test_end_to_end.py` posts
observations without a `source`, and both `pathmemory/api.py:171` and
`store.py:319` default an absent source to `"live"`. They sit at the test
script's randomised site, not on any real route, and were created during the
regression runs above.

**Before the conference demo, reset the database** so nothing carries a
misleading `live` tag:

```powershell
taskkill /IM python.exe /F
python research/experiments/reset_experiment.py --reset   # backs up, never deletes
```

then re-seed with two `--seed` runs more than 600 s apart.

## 7. What this does not establish

Unchanged from `NOVELTY_AND_DEMO_AUDIT.md` §5. The sharpest gap remains: the
scripted coordinate track does not reproduce correlated GNSS error, so the
association and alignment layers are **implemented but unvalidated**. No field
study, no blind or visually impaired participants, no change to detector recall.
