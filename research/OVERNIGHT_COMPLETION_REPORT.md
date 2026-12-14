# OVERNIGHT_COMPLETION_REPORT.md

**2026-09-06, early hours.** Work performed while you slept.

# ENGINEERING COMPLETE

No known critical engineering blockers. The five-traversal experiment can be
executed as written in `research/EXPERIMENT_PROTOCOL.md`.

---

## 1. What was implemented

| # | Component | File | Why |
|---|---|---|---|
| 1 | **Per-hazard lifecycle events** | `backend/pathmemory/service.py` | `_commit_tracks` returned aggregate counts only. It now emits one event per write: `NEW`/`MATCHED`, `status_before`→`status_after`, `visits`, `log_odds`, `promoted`, `anticipatable`. Surfaced as `mem["events"]`. **The state transition is the thing the paper claims; it was previously invisible.** |
| 2 | **Traversal logging** | `backend/utils/traversal_log.py` (new) | Per-frame JSONL, one file per session. Records GPS, detections, guidance, memory state, lifecycle events and — critically — `warning_source` as `vision`/`memory`, written at the moment the arbitration decided, not reconstructed later. Opt-in via `PATHSENSE_TRAVERSAL_LOG=1`; wrapped so it can never take the walk down. |
| 3 | **Ground-truth capture** | `POST /api/ground-truth` in `backend/app.py` | The survey walk needs a hand-entered reference independent of the detector. Writes `ground_truth.json`. |
| 4 | **Lifecycle feed API** | `store.recent_events()` + `GET /api/memory/events` | `history()` answers "what happened to this hazard"; this answers "what has the system been learning", which is what makes the mechanism legible. |
| 5 | **Lifecycle feed UI** | `frontend/src/pages/PathMemory.jsx` | `LifecycleFeed` component under the gauge: NEW/MATCHED badge, class, static/recurrent, visits, probability, ANTICIPATABLE badge, status, time. |
| 6 | **VISION / MEMORY badge** | `frontend/src/pages/LiveWebcam.jsx` | Warning source shown on the guidance banner, read from the response. Memory warnings also show distance ahead. |
| 7 | **Pass labelling** | `frontend/src/pages/LiveWebcam.jsx` | `?pass=pass1` sets the session id. **Without this the passes could not be told apart** — the id was a random UUID. This was a genuine blocker for the experiment. |
| 8 | **Catch-all route** | `frontend/src/App.jsx`, `pages/NotFound.jsx` (new) | An unknown URL rendered navbar + footer with an empty band. |
| 9 | **Experiment reset** | `research/experiments/reset_experiment.py` (new) | Backs the database aside with a timestamp, archives logs, `--restore` reverses it. **Never deletes.** Refuses with clear instructions if the backend still holds the file. |
| 10 | **Analysis pipeline** | `research/experiments/traversal_analysis.py` (new) | Logs → per-pass system metrics → JSON + CSV. Ground-truth metrics are `null` with a stated reason when no survey is supplied, never estimated. |
| 11 | **Deterministic demo** | `research/experiments/demo_lifecycle.py` (new) | 16 checks over the full lifecycle. Output labelled `"data": "SYNTHETIC_DEMO"`. |
| 12 | **Test isolation fix** | `backend/eval/test_memory_demo.py` | See §3. |

## 2. Files changed

**Modified:** `backend/app.py`, `backend/pathmemory/service.py`,
`backend/pathmemory/store.py`, `backend/pathmemory/api.py`,
`backend/eval/test_memory_demo.py`, `frontend/src/App.jsx`,
`frontend/src/pages/LiveWebcam.jsx`, `frontend/src/pages/PathMemory.jsx`,
`frontend/src/api/memoryApi.js`

**Added:** `backend/utils/traversal_log.py`, `frontend/src/pages/NotFound.jsx`,
`research/experiments/{reset_experiment,traversal_analysis,demo_lifecycle}.py`,
`research/EXPERIMENT_PROTOCOL.md`, this file

**Untouched:** `backend/models/best.pt` (sha256 `ad678b86fcb41d15…`, 0
modifications), every existing dataset, all 23 files in `research/results/`.

## 3. Two bugs found and fixed — both mine

**`gps` was unbound.** My traversal-log call read `gps`, which is only bound
inside the memory branch of `/detect`. With memory **off** every frame would
have raised `NameError`. Caught before shipping; pre-bound to `None`;
regression re-run clean.

**`test_memory_demo` isolation.** It offset its test site by
`int(time.time()) % 10000 / 100000` degrees — about **1.1 m per elapsed
second**, so two runs a few minutes apart landed inside the association radius
and the second inherited the first's hazards. Running the suite repeatedly
tonight surfaced it as 3 failures (`observations=[5,5,5,5]`). **Pre-existing,
not caused by my changes** — confirmed by a clean-database run passing 14/14.
Fixed with a large random offset; now passes twice back-to-back.

## 4. A correction to something I told you earlier

**The navbar overlap bug does not exist.** I previously reported that
`PathMemory.jsx` and `CivicConnect.jsx` render under the fixed navbar. They do
not — both carry `pt-28` (lines 341 and 255), as do all four other content
pages. My earlier grep only inspected the first few matches per file and those
two define helper components above the main export. **Had I "fixed" it I would
have doubled the padding and broken two working pages.** There is also nothing
named "Pathway" anywhere in the codebase. The only real navigation defect was
the missing catch-all, now fixed. If you are seeing an actual navigation
problem, describe the symptom and I will chase it properly.

## 5. Tests run — exact counts

Run twice, back to back, on a clean database:

| Suite | Checks | Passed | Failed |
|---|---|---|---|
| `test_guidance_matrix.py` | 44 | 44 | **0** |
| `test_memory_demo.py` | 14 | 14 | **0** |
| `test_end_to_end.py` | 62 | 62 | **0** |
| `demo_lifecycle.py` | 16 | 16 | **0** |
| `verify_claims.py` | 73 | 73 | **0** |
| **Total** | **209** | **209** | **0** |

Frontend `npm run build`: **succeeds**, 2309 modules, no errors.
Backend endpoints: `/status`, `/speech-budget`, `/api/memory/stats`,
`/api/memory/events`, `/api/memory/taxonomy`, `POST /api/ground-truth` — all
**200**.

## 6. Demo results (SYNTHETIC — not field evidence)

`research/results/demo_lifecycle.json`, labelled `"data": "SYNTHETIC_DEMO"`.

| Behaviour | Result |
|---|---|
| First sighting → `provisional`, visits 1 | PASS |
| **Repeated frames in one traversal do NOT add visits** | PASS — visits stayed 1 after 3 extra frames |
| Separate traversal increments visits | PASS — visits 2 |
| Two independent visits → `active` | PASS — p = 0.978 |
| Confirmed static hazard is anticipatable | PASS |
| Person classified `recurrent`, stays provisional, never anticipatable | PASS |
| Belief bounded, decays toward ignorance not disproof | PASS |
| Memory retrieves + ranks the hazard while approaching | PASS — 25 m ahead |

The retrieval check returned `rejected={'provisional': 1}`: the transient person
**was** retrieved from memory and then **rejected** from anticipatory warning
because it had not earned persistence. That single line is the contribution
demonstrated.

Also verified through the **real HTTP path** (80 posted frames): 19 lifecycle
events, and every `MATCHED` within one walk kept `visits: 1`, `promoted: false`.

## 7. Available metrics

**Detector — reported separately, never merged with the below:** precision,
recall, F1, mAP@0.5, mAP@0.5:0.95, with confidence and IoU stated.

**System / Path Memory — from `traversal_analysis.py`:** frames, frames with
GPS, mean GPS accuracy, warnings total / vision / memory, memory warnings
suppressed by live, hazards created / matched, negatives applied, lifecycle
events, NEW, MATCHED, promotions to active, static vs transient created,
transient promoted (should be 0), distinct and cumulative anticipatable
hazards, and — when a survey is supplied — GT coverage, mean warning lead
distance, warnings with no surveyed hazard.

## 8. Limitations that stand

* One route, one operator, one camera, one day.
* **No blind or visually impaired participants.** Nothing about usefulness to
  them is supported.
* Ground truth is consumer GPS (5–10 m); coverage matching uses a 15 m radius.
* `best.pt`'s cross-road performance on genuinely unseen roads remains
  **unmeasured** — only 12 uncontaminated images exist in the dataset.
* Memory is an additional knowledge source. **It does not improve detector
  recall and must never be claimed to.**
* The deterministic demo is synthetic and labelled as such.

## 9. What you must do — tonight

`research/EXPERIMENT_PROTOCOL.md` has every command. The short version:

1. `taskkill /IM python.exe /F`
2. `python research/experiments/reset_experiment.py --reset` *(already done — the DB is clean and waiting)*
3. Backend: set `PATHSENSE_TRAVERSAL_LOG=1`, `PATHSENSE_TRAVERSAL_LOG_DIR`, run uvicorn with `--host 0.0.0.0`
4. Frontend: `npm run dev -- --host`
5. Survey walk → `POST /api/ground-truth` per pothole
6. Five passes at `/webcam?memory=1&pass=passN`, **≥10 minutes apart**
7. Person in the path on pass 3 only
8. `python research/experiments/traversal_analysis.py --logs ... --order pass1,...,pass5 --ground-truth ...`

**The 10-minute gap is the one thing that will silently ruin the experiment.**
`REVISIT_GAP_S = 600`: passes closer together count as one visit, nothing is
ever promoted, and the result is a procedural null rather than a scientific one.

## 10. What remains for tomorrow

* Manual walkthrough of the finished system
* Reading the experiment results
* Writing the paper
* **Nothing to build.** No development, debugging, retraining or redesign is
  outstanding.

## 11. Current state

Database: empty, ready. Traversal logs: empty. Four timestamped backups in
`backend/data/backups/`. Backend stopped — start it with the logging
environment variables from the protocol.
