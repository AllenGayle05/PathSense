# Path Memory — recorded proof

**Controlled indoor demonstration of the deployed PathSense Path Memory implementation.** Generated 2026-09-06 12:40:34 from `pathmemory_proof_evidence.json`, which was read out of the real SQLite database and the running HTTP API.

> This is a functional demonstration of the mechanism. **It is not field validation.** Coordinates are scripted, the imagery is recorded road video, and every record is tagged `source = stationary_test`.

| Artefact | Path |
|---|---|
| Recording (silent, verified) | `research/demo/pathmemory_proof_demo.mp4` |
| Recording (narrated, for presentation) | `research/demo/pathmemory_proof_demo_voiceover.mp4` |
| Evidence | `research/demo/pathmemory_proof_evidence.json` |
| This report | `research/demo/pathmemory_proof_report.md` |
| Screenshots | `research/demo/screenshots/` |
| Verbatim transcripts | `research/demo/artifacts/` |

The narrated cut re-renders the same scenes from the same artefacts and adds a synthesised female voice track and burned-in captions. It introduces no new claim: the silent recording remains the verified artefact, and `research/demo/verify_proof.py` checks it frame by frame against its reference stills.

## The claim being demonstrated

> Route-aware persistent hazard memory for repeated pedestrian traversals: a hazard observed on one traversal is *provisional* and cannot warn anyone; only a hazard re-observed on a **separate visit** earns *active* status and can then be announced from memory before the camera sees it.

## Constants, as reported by the running system

Read from `GET /api/memory/config` on the live backend — not from the source, and not from this report's author.

| Constant | Value |
|---|---|
| `REVISIT_GAP_S` | 600.0 |
| `CONFIRM_VISITS` | 2 |
| `P_ACTIVE` | 0.65 |
| `P_AGING` | 0.35 |
| `L_MAX` / `L_MIN` | 6.0 / -6.0 |

## Stage 1 — clean start

The database was reset with the existing `research/experiments/reset_experiment.py --reset` procedure, which moves the previous file into `backend/data/backups/` and never deletes it. Path Memory started with **0 hazards and 0 observations**.

Transcript: `artifacts/00_clean_start.txt`.

## Stage 2 — first traversal

Recorded road video was replayed through the unmodified detector and the real memory pipeline along a scripted route.

State read directly out of SQLite afterwards:

| | |
|---|---|
| records | 6 |
| by status | 6 provisional |
| by visits | 6 records at visits 1 |
| by source | 6 stationary_test |

**Nothing was active. Nothing could warn anybody.** One traversal is not evidence of persistence, and the implementation treats it that way without being asked to.

Transcript: `artifacts/01_visit1.txt`. Screenshot: `screenshots/02_ui_after_visit1.png`.

## Stage 3 — repeated traversal

The revisit interval was then waited out **in real wall-clock time**. The second traversal used the same route and the same controlled coordinates.

| | |
|---|---|
| hazard | `1da2a95de18e4986b230b7641bcc2243` |
| first observation | 2026-09-06 12:16:20 |
| second visit, first observation | 2026-09-06 12:27:26 |
| elapsed | **663 s** |
| `REVISIT_GAP_S` | 600 s |
| counted as separate visits | **yes** |
| visits recorded | **2** |
| lifecycle status | **active** |

The whole database, before and after:

| | after visit 1 | after visit 2 |
|---|---|---|
| records | 6 | 6 |
| status | 6 provisional | 5 active, 1 aging |
| visits | 6 records at visits 1 | 6 records at visits 2 |

The promotion was produced by `evidence.classify()` reading the stored timestamps. No status was set by hand, no visit count was injected and no timestamp was edited. The two snapshots above were captured at different real times, which is why they differ.

### Bayesian evidence trail

Per-observation log-likelihood ratio and the running belief, read back from `GET /api/memory/hazards/{id}`:

| timestamp | detector | LLR | belief |
|---|---|---|---|
| 2026-09-06 12:16:20 | 0.75 | +0.882 | 70.7% |
| 2026-09-06 12:16:21 | 0.50 | +0.050 | 71.8% |
| 2026-09-06 12:16:22 | 0.48 | +0.038 | 72.5% |
| 2026-09-06 12:16:23 | 0.66 | +0.518 | 81.6% |
| 2026-09-06 12:16:23 | 0.63 | +0.380 | 86.6% |
| 2026-09-06 12:27:26 | 0.75 | +0.882 | 94.0% |
| 2026-09-06 12:27:27 | 0.50 | +0.050 | 94.3% |
| 2026-09-06 12:27:28 | 0.48 | +0.038 | 94.5% |
| 2026-09-06 12:27:29 | 0.66 | +0.518 | 96.6% |
| 2026-09-06 12:27:29 | 0.63 | +0.380 | 97.7% |
| 2026-09-06 12:28:04 | 0.75 | +1.059 | 99.2% |

Transcript: `artifacts/02_visit2.txt`. Screenshot: `screenshots/03_ui_after_visit2.png`.

## Stage 4 — anticipatory memory (VISION vs MEMORY)

With the same session, a frame the detector reports as clear produces no live pothole warning. The memory channel then supplies one, because arbitration only lets memory speak when the live rule is idle. Both outcomes come from the deployed `/detect` path and the existing relevance code.

Transcript: `artifacts/03_live.txt`.

## Stage 5 — transient obstacle

A person is `recurrent` in the taxonomy, not `static`. It produces a live warning and is recorded, but it does not become anticipatable from one observation and cannot be announced from memory as a route hazard.

## Stage 6 — evidence record

| Field | Value |
|---|---|
| hazard id | `1da2a95de18e4986b230b7641bcc2243` |
| class / persistence | pothole / static |
| location | 12.949995, 77.600171 |
| source | `stationary_test` |
| first observation | 2026-09-06 12:16:20 |
| second visit | 2026-09-06 12:27:26 |
| gap | 663 s (≥ 600 required) |
| visits | 2 |
| lifecycle | active |
| belief | 99.2% (log-odds +4.80) |
| observations | 11 |
| SQLite row matches API | yes |

Visit clusters, from the stored observation timestamps:

| visit | observations | from | to |
|---|---|---|---|
| 1 | 5 | 2026-09-06 12:16:20 | 2026-09-06 12:16:23 |
| 2 | 6 | 2026-09-06 12:27:26 | 2026-09-06 12:28:04 |

Whole database: 5 active, 1 aging, 16 provisional. By source: 22 stationary_test.

**Every record in this database is tagged as controlled test data.** None of it can be mistaken for field data.

## Integrity

| Check | Result |
|---|---|
| `best.pt` sha256 | `ad678b86fcb41d15f8158d69e0d1f70bb539e018440eebeefa3755ce7dc417c3` |
| `best.pt` size | 6248810 bytes |
| `best.pt` modified | no |
| core research files with diffs | none |
| branch / commit | livewebcam-fixes @ 7bdb22e |

## What the recording proves

1. Path Memory starts empty and gains records only from real detections.
2. A hazard seen on one traversal is **provisional** — it cannot warn anyone.
3. Two observations separated by **663 s ≥ 600 s** are counted as two independent visits, and only then is the record promoted to **active**.
4. The promotion is produced by the existing evidence and lifecycle code from stored timestamps, with a Bayesian log-odds trail that explains it.
5. A confirmed static hazard is retrieved from memory and announced when the live channel is idle; live detection outranks memory when both fire.
6. A recurrent object is remembered as a property of the place. It is announced as a rate ("large vehicles often here"), never as object-level presence, which is what a fixed road hazard gets.
7. The database and API agree, and every record is tagged as controlled test data.

## What the recording does NOT prove

1. **Not field validation.** No road was walked. Coordinates are scripted.
2. **The GNSS association and alignment layers are not exercised.** They exist to absorb *correlated* GNSS error; a clean scripted track does not produce it. Those components remain **implemented but unvalidated**.
3. **No blind or visually impaired participants.** Nothing here supports any claim about usefulness to them.
4. **No detector improvement.** `best.pt` is unchanged and its recall on unseen roads is weak. Memory is an additional knowledge source, not a fix for detector recall.
5. One route, one video, one operator, one machine — no statistical claim.
6. Indoor GPS is genuinely unusable (~92 m), which is why the documented `stationary_test` verification ceiling is used. That is a demonstration affordance, not a result.

## Claims that must not be made from this recording

* ✘ first-ever or novel persistent hazard memory
* ✘ state-of-the-art detection, or any improvement in mAP or recall
* ✘ real-world field validation, or that a route was physically traversed
* ✘ validation for blind or visually impaired users
* ✘ any safety guarantee, or that the system is a mobility aid
* ✘ that the GNSS association layer is validated
* ✘ statistical significance from one route

