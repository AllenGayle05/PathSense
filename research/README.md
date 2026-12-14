# research/ — evidence, experiments and documentation

Everything the PathSense paper rests on. Read this first: it says which document
is **authoritative**, which is **historical**, and where each number comes from.

> **Scope of every result in this directory.** Controlled indoor replay of
> recorded road video along scripted coordinate tracks. Every hazard record is
> tagged `source = stationary_test`. This is functional evaluation of a
> mechanism, **not** field validation. No road was walked, no GNSS error was
> reproduced, and no blind or visually impaired participant was involved.

---

## Start here

| Document | What it is |
|---|---|
| [MEMORY_EVALUATION.md](MEMORY_EVALUATION.md) | **Authoritative.** The Path Memory evaluation: design, results, and what each result does and does not support. |
| [docs/MODEL_EXPERIMENTS.md](docs/MODEL_EXPERIMENTS.md) | **Authoritative on the detector.** Which numbers are valid for the deployed `best.pt`, and the retraction of the 0.4126 "generalisation" figure. |
| [docs/DATASET_AUDIT.md](docs/DATASET_AUDIT.md) | **Authoritative on the data.** Leakage quantification, duplicates, session overlap. |
| [docs/DATASET_SPLIT.md](docs/DATASET_SPLIT.md) | The drive-level split and its verification. |
| [docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md) | How to re-run things and where artefacts live. |
| [demo/pathmemory_proof_report.md](demo/pathmemory_proof_report.md) | Generated from the evidence JSON; cannot drift from the database. |

## Directories

| Path | Contents |
|---|---|
| `experiments/` | Every experiment script. Each writes JSON into `results/`. |
| `results/` | **The evidence of record.** Documentation quotes these; `verify_claims.py` enforces the match. |
| `demo/` | The recorded proof: silent and narrated videos, evidence JSON, screenshots, verbatim transcripts, and the two verification scripts. |
| `docs/` | Dataset audits, model experiments, literature, reviews, and the project's planning history. |
| `dataset/` | Scripts that built the audited and drive-level splits. |
| `eval/` | Detector evaluation. |

## Verification

Three commands, all read-only with respect to the algorithm:

```powershell
python research/verify_claims.py            # 94 documented numbers vs their artefacts
python research/demo/verify_proof.py        # 38 checks on the recorded proof
python research/demo/verify_voiceover.py    # 16 checks on the narrated cut
```

`verify_claims.py` fails if a documented number stops matching its JSON **or if
a guarded document goes missing** — documentation cannot silently drift away
from the results.

## Reproducing the Path Memory evaluation

```powershell
python research/experiments/memory_benefit.py --learn 1 --varied
#   wait > REVISIT_GAP_S (600 s), in real time
python research/experiments/memory_benefit.py --learn 2 --varied
python research/experiments/memory_benefit.py --measure --varied
python research/experiments/memory_benefit.py --analyse
python research/experiments/arbitration.py
python research/experiments/announcement_deadline.py
python research/experiments/memory_stats.py
```

## The frozen core

These eight files implement the contribution and are not modified by any
experiment. Their integrity is checked by `demo/verify_proof.py`:

```
backend/pathmemory/{evidence,association,alignment,taxonomy,
                    tracker,localise,relevance,session}.py
backend/models/best.pt   sha256 ad678b86fcb41d15…  6,248,810 bytes
```

## Historical documents

`docs/` also holds the project's planning and review history — `MASTER_PLAN.md`,
`EXECUTION_PLAN.md`, `PAPER_REVISION.md`, `SUBMISSION_CHECKLIST.md`,
`CONTRIBUTION_DECISION.md`, `ADVISORY_REVIEW.md`, `REVIEWER_ATTACK.md`,
`FIELD_STUDY_DESIGN.md`, `PHASE2_EVAL.md`, `IEEE_READINESS.md`.

They are kept deliberately: several record **retractions** — claims that were
made, tested, and withdrawn. That history is evidence of how the numbers were
arrived at, and some of it is quoted by `verify_claims.py`. Where a document
contains a superseded claim it carries a retraction banner in place; do not
quote a figure from these without checking the authoritative document above.
