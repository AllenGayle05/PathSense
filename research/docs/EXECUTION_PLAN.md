# EXECUTION_PLAN.md — final research execution strategy

Supersedes the audit-mode planning. Written after two claims were invalidated.
Nothing here touches the running `v2_antioverfit` job.

---

## 0. TWO RETRACTIONS THAT DRIVE EVERYTHING BELOW

### 0.1 The perception-jitter claim is DEAD

The "35.8× perception inflation" compared **0.16/s measured on 25 dataset
sequences at 600 ms sampling** against **5.73/s measured on `sample_video.mp4`
at 40 ms sampling**. Different data, different rate. It is not a valid
comparison and I propagated it into six documents.

The **only matched comparison that exists** — same 25 sequences, same 600 ms,
same detector (`command_churn_best_original.json`) — says:

| | GT | detector | excess |
|---|---|---|---|
| baseline rule | 0.16/s | 0.14/s | **0.86×** |
| urgency rule | 0.17/s | 0.14/s | **0.83×** |

**The detector churns *less* than ground truth on the matched test.** There is
no measured perception-jitter excess.

What survives: 26 A→B→A reversals completing within 80 ms on `sample_video`.
That is self-contained evidence that **sub-100 ms flicker exists**. It does
**not** establish that flicker dominates world-driven change, because the
labelled sequences are sampled at 600 ms and cannot see it, and the video with
40 ms sampling has no labels. **The experiment that would settle it does not
exist and cannot be run with current data.**

### 0.2 The leakage *method* is not novel — but the *magnitude* is unmeasured

| Prior work | What it did |
|---|---|
| *Find the Leak, Fix the Split* (arXiv 2511.13944, 2025) | CLIP/DINO + PaCMAP + HDBSCAN clustering to group correlated frames before splitting. Evaluated on ImageNet-VID, UCF101 |
| *Analyzing Information Leakage on Video Object Detection Datasets…* (IEEE, 10485397, 2024) | spatiotemporal cluster splitting for video object detection |
| *Data Leakage in Visual Datasets* (ICCV 2025 Workshop) | leakage taxonomy; memorisation of near-identical samples |

Grouped splitting is **published, including in IEEE**. We must cite it and must
not claim it.

**But** *Find the Leak, Fix the Split* states as its own future work:
> "quantifying the performance gap in image-based object detection models by
> training with and without the proposed approach."

**They proposed the fix and did not measure the damage. We measured the damage.**
0.4633 → 0.0801, a **5.8× collapse**, on a public dataset, with a full
train-and-evaluate loop on both split types. That gap is the opening.

---

## 1. THREE THESES

### THESIS A — safest: single-dataset leakage case study
**Claim.** The public DashCam v14 pothole dataset has severe recording-level
leakage; correcting it collapses mAP@0.5 5.8×.
**Have.** Everything. Fully measured.
**Missing.** Nothing.
**Novelty.** **Weak.** "You fixed your own split." Method is published.
**Attack risk.** High — reviewer says single dataset, no generality.
**Defensibility.** 4/10 as a standalone paper.

### THESIS B — strongest realistic: *quantifying* leakage inflation across the pothole benchmark ecosystem ← **SELECTED**
**Claim.** Public pothole/road-damage detection benchmarks are predominantly
video-derived and split at frame level. We quantify, across **N ≥ 3 public
datasets**, the performance inflation this produces under a train-and-evaluate
protocol — the measurement the leakage literature proposes methods for but has
not reported — and release corrected recording-level splits.
**Have.** Full pipeline, one dataset end-to-end (audit → grouped split →
retrain → evaluate), leakage taxonomy, verification, 5.8× measurement.
**Missing.** 2–4 more public pothole datasets through the same pipeline.
**Novelty.** **Moderate and defensible**: not the method, but the *magnitude*,
in a domain that routinely publishes ≥95% mAP.
**Attack risk.** Medium — "grouped splitting is known" (answer: we cite it and
claim only the measurement).
**Defensibility.** **7/10.**

### THESIS C — ambitious: dataset leakage → downstream assistive-system failure
**Claim.** Leakage-inflated detectors produce measurably worse guidance in a
real assistive pipeline; dataset hygiene has an end-user cost.
**Have.** The detector side; a working pipeline.
**Missing.** The causal link. Requires GT-labelled pedestrian video at high
frame rate — **does not exist and cannot be produced in the available time.**
**Novelty.** High if proven.
**Attack risk.** Very high — this is exactly the claim that just died in §0.1.
**Defensibility.** 3/10 **now**; 8/10 with 3–6 months of data collection.

### SELECTION: **THESIS B.**
Chosen because every component is already built and one dataset is already
through the pipeline end-to-end. C is the better paper and we cannot prove it.
A is provable and not publishable.

---

## 2. NOVELTY SURGERY

**Ten closest works** (all require publisher verification before citing):

| # | Work | Difference from us | Novel or engineering? |
|---|---|---|---|
| 1 | Find the Leak, Fix the Split (2511.13944, 2025) | proposes clustering; **does not measure the performance gap** — names it as future work | **our measurement is the gap they left** |
| 2 | Analyzing Information Leakage on Video Object Detection Datasets (IEEE 10485397, 2024) | spatiotemporal clustering, generic video OD | same method family; different domain, no magnitude |
| 3 | Data Leakage in Visual Datasets (ICCV-W 2025) | taxonomy + memorisation of near-duplicates | conceptual; we supply domain magnitude |
| 4 | Improving Image Data Leakage Detection in Automotive Software (2410.23312) | automotive, detection of leakage | detection not quantification |
| 5 | Data Leakage in Automotive Perception: Practitioners' Insights (2604.06899) | interview/practice study | not empirical measurement |
| 6 | Leakage Detection & De-duplication in Geospatial Datasets (2304.02296) | geospatial | different modality |
| 7 | UDTIRI road inspection benchmark (2304.08842) | road-inspection benchmark suite | does not address split leakage |
| 8 | Road Inspection 4.0 short-video pothole benchmark (BDCC 10(7):234) | video benchmark | our target: is it grouped-split? |
| 9 | Nighttime Pothole Detection: A Benchmark (Electronics 13(19):3790) | night pothole benchmark | audit candidate |
| 10 | High-resolution perspective-view pothole dataset (Sci Data, 2026) | new dataset | audit candidate |

**NOVELTY CLAIM:**
> We provide the first quantitative measurement of how much recording-level
> data leakage inflates reported detection performance in public pothole
> benchmarks, and release recording-grouped splits for them.

**NEAREST PRIOR ART:** Find the Leak Fix the Split (2025); Analyzing
Information Leakage on Video OD Datasets (IEEE 2024); Data Leakage in Visual
Datasets (ICCV-W 2025).

**EXACT DIFFERENCE:** They propose and validate *grouping methods*; we report
the *downstream magnitude* on a domain whose literature routinely publishes
mAP ≥ 0.95, which the nearest work explicitly defers to future work.

**Verdict: NOVELTY SUFFICIENT, but only if N ≥ 3 datasets.** At N = 1 it is
insufficient and the paper should not be submitted.

---

## 3. EXPERIMENT MATRIX

### MANDATORY (paper does not exist without these)

| ID | Question | Test split | Metrics | Positive ⇒ | Negative ⇒ | Cost |
|---|---|---|---|---|---|---|
| **M1** | Does inflation replicate on ≥2 more public pothole datasets? | grouped, per dataset | mAP50/95, P, R, F1, inflation ratio | field-level finding; Thesis B holds | **Thesis B dies** → fall back to A or do not submit | ~2 h/dataset |
| **M2** | Random vs grouped split, same data, same config (paired) | both | Δ mAP + per-drive bootstrap CI | inflation is causal, not incidental | inflation is dataset-specific quirk | ~1.5 h/dataset |
| **M3** | Finish v2 arms; select on validation | v2 valid | mAP50 | winner defined | — | running |
| **M4** | Score winner + best.pt on untouched v2 test | v2 test | full suite | final headline numbers | — | 10 min |
| **M5** | Per-drive metrics + **bootstrap over drives** | v2 test | median, 95% CI | honest uncertainty | — | **minutes, CPU** |

### HIGH VALUE

| ID | Question | Cost |
|---|---|---|
| H1 | Grouped 5-fold CV on the primary dataset | 5–7 h |
| H2 | Controlled latency re-measurement, 3 runs, GPU idle | 20 min |
| H3 | τ/coverage replication on **many synthetic command sequences** (no new data) | 1 h CPU |

### OPTIONAL

| ID | Question | Cost |
|---|---|---|
| O1 | Unified vs dual detector (U2) | 1.5 h |
| O2 | YOLOv8s capacity check | 2 h |

### STOP — do not run

| ID | Why |
|---|---|
| **S1** | **E1 matched-rate jitter experiment** — cannot succeed. 600 ms labels cannot observe 80 ms flicker; the 40 ms video has no labels. No matched high-rate GT exists. **Running it would waste a day and produce an uninterpretable null.** |
| S2 | Multi-seed for every arm — unaffordable; report single-seed without variance claims |
| S3 | Leave-one-drive-out CV — 70–90 h |
| S4 | Any further Path Memory experiment |
| S5 | Frame-interval verification **for the audio thesis** — the audio thesis is demoted; interval only matters there |

---

## 4. MODEL GENERALIZATION — ranked by value / cost

| Rank | Intervention | Value | Cost | Verdict |
|---|---|---|---|---|
| 1 | **F. Additional public datasets** | **highest** — serves M1 *and* generalisation | 2 h each | **DO** |
| 2 | C. v2_antioverfit (running) | completes the ablation | free | **DO** |
| 3 | **G. Dataset merging** (train on 2–3 datasets, test on held-out dataset) | tests cross-dataset generalisation — the real question | 2 h | **DO if time** |
| 4 | D. YOLOv8s | capacity control; cheap sanity | 2 h | optional |
| 5 | E. Stronger augmentation | already tested as `antioverfit` | — | done |
| 6 | H. Alternative architecture | unlikely to change a data-limited result | high | **NO** |
| 7 | I. Temporal model | needs video-sequence labels we lack | high | **NO** |
| 8 | A/B | already measured | — | done |

### Model-selection rule, fixed NOW, before test results

1. Select on **`clean_v2_valid` mAP@0.5** only.
2. Ties within the bootstrap CI → prefer **lower latency**, then **fewer params**.
3. Test split consulted **once**, after selection, and never again.
4. **No model is deployed on the basis of these results.** `best.pt` stays.

### Is "mAP50 ≥ 0.30 and recall ≥ 0.40" justified?

**No. It is arbitrary.** It is an engineering wish, not a derived requirement,
and adopting it would invite a reviewer to ask where it came from.

**Replace with two defensible criteria:**

* **Relative:** report the inflation ratio (contaminated ÷ grouped). This is the
  paper's actual measurement and needs no threshold.
* **Task-referenced:** a miss rate is only meaningful against a stated task
  requirement. We have no validated requirement for pedestrian pothole warning,
  so **we state that no deployment threshold can be justified from our data**
  and report the detector as a negative result. That is stronger than inventing
  a bar and failing it.

---

## 5. STATISTICAL VALIDITY — fixing effective n ≈ 2

The 7-drive test split is dominated by 2 drives. A single mAP is not defensible.

**Minimum defensible approach (cheap, do all three):**

1. **Per-drive metrics.** Report mAP/P/R for each of the 7 test drives
   individually. Exposes the domination directly. *Cost: minutes.*
2. **Bootstrap over drives** (BCa, 10,000 resamples) on **existing predictions**
   — resample drives with replacement, recompute the metric. Gives a real 95%
   CI with **no retraining**. *Cost: minutes, CPU.* **This is the single
   highest-value statistical fix available.**
3. **Paired comparison across folds** for model A vs B: paired differences per
   drive + effect size. Report the difference distribution, not a p-value.

**Not required:** repeated grouped CV (expensive, marginal), any p-value claim.
With 7 drives / 5 folds, **report CIs and effect sizes, never significance.**

---

## 6. AUDIO RESEARCH — verdict

**E1 (matched-rate jitter experiment): DO NOT RUN.** See S1. It cannot produce
an interpretable result with existing data. The honest move is to state the
null and drop the claim.

Formally, what would have rescued/killed it:
* **Rescue:** matched data, matched rate, detector changes/s > GT changes/s with
  a bootstrap CI excluding 1.0, at ≥2 sampling rates.
* **Weaken:** ratio ≈ 1 at coarse rates, > 1 only at ≤ 80 ms.
* **Kill:** ratio ≤ 1 at all matched rates. **← this is what we already observe
  (0.86×, 0.83×).** The claim is killed by evidence already in hand.

**Consequence: the jitter contribution is deleted from the paper.**

---

## 7. FRAME INTERVAL

Ranked verification strength: (1) source video timestamps — **unavailable**;
(2) EXIF — stripped by Roboflow auto-orient; (3) Roboflow export metadata —
does not record source fps; (4) filename inference — what we have; (5) new
controlled recording — possible but only helps future data.

**Decision: DEMOTED TO IRRELEVANT.** The interval only entered through the audio
temporal claims, which are now cut. The leakage thesis does not depend on it.
If any temporal statement survives, report it as a sensitivity band across
40–1000 ms rather than a point value.

---

## 8. τ/COVERAGE — verdict

**Demote from contribution to a short system observation, and only if H3
replicates it.**

It rests on one 15-second clip. Ranked strengthening options:
1. **H3 synthetic timing benchmark** — generate hundreds of command sequences
   with controlled run-length distributions, sweep τ, measure completion vs
   coverage. Cheap, CPU-only, and it tests the *mechanism* rather than one clip.
2. More clips (we have 25 sequences — but at 600 ms, too coarse).
3. Listener experiment — out of scope.

**`D = α·τ` must be DEMOTED.** It is not a discovered law; it is the governor's
own parameter definition. Presenting it as a "rule" dresses a design constant as
a finding. **Keep the arithmetic observation** (a dwell longer than the typical
stable command necessarily suppresses commands — this is trivially true and
therefore safe), **drop the formula and the name.**

---

## 9. LEAKAGE STUDY — the primary contribution

**Taxonomy to report (four levels, increasing subtlety):**
1. **Image-level** — pixel-identical duplicates across splits (found: 18 groups)
2. **Near-duplicate** — dHash Hamming ≤ 3 across splits (found: 1,401 pairs)
3. **Session-level** — same recording clip across splits (found: 95.5%/95.7%)
4. **Recording-session-chain (drive)** — contiguous clips of one traversal
   (found: 45 drives from 162 sessions; this is the level others miss)

**Detection method:** MD5 of decoded pixels (exact) + dHash bucketed Hamming
(near) + timestamp-derived session/drive grouping (structural). Grouping by
**recording metadata** is cheaper and exact where timestamps exist, versus the
visual clustering of prior work — a small, honest methodological note, **not a
novelty claim**.

**Measurement protocol:** train identical config on random-frame split vs
grouped split; evaluate both on the grouped test set; report the ratio.

**"Why is this more than fixing our own bad split?"**
It is more **only if N ≥ 3 datasets**. Then the argument is:
> Public pothole benchmarks are overwhelmingly video-derived and shipped with
> frame-level random splits. The pothole literature routinely reports mAP ≥ 0.95
> and occasionally ~99.5%. We show that under recording-grouped evaluation the
> same models lose the majority of that performance. Published pothole-detection
> numbers are therefore not comparable across papers and are, in general, not
> estimates of road-generalisation.

**At N = 1 that argument cannot be made and the paper should not be submitted.**

---

## 10. DATASET IMPROVEMENT — ranked

| Rank | Option | Verdict |
|---|---|---|
| 1 | **C. Find pedestrian-viewpoint public data** | cheapest path to domain relevance; do a focused search |
| 2 | **D. Merge datasets** (serves M1 too) | **DO** |
| 3 | **B. Collect pedestrian footage** | highest long-term value, but **not required by Thesis B** |
| 4 | **A. Accept mismatch and reframe** | **DO NOW — free.** Thesis B is a *dataset* paper; the pedestrian application becomes motivation, not a validated claim |
| 5 | E. New benchmark | out of scope |

Since Thesis B is selected, **A + D are sufficient**. Data collection moves from
"blocking" to "future work". If collected anyway, protocol: chest height
1.3–1.5 m, 1080p ≥ 25 fps, 3+ road types, 2+ lighting conditions, walking pace,
record continuous clips and **group by clip for splitting**, annotate potholes
only, hold out whole recording sessions. No blind participants.

---

## 11. TWO MODELS VS ONE

| Criterion | Dual | Unified |
|---|---|---|
| Capability | proven complementary (0 potholes from COCO over 307 GT) | unknown |
| Latency | 2 passes when general runs | 1 pass |
| Memory | 6.2 + 5.6 MB | ~6.2 MB |
| Training data | none needed | requires pseudo-labels |
| Failure isolation | good | coupled |
| **Research defensibility** | **irrelevant to Thesis B** | **irrelevant to Thesis B** |

**Decision: U2 is now OPTIONAL and probably should NOT run.** Under Thesis B the
detector architecture is not a claim. Run U2 only if a reviewer forces it. The
U1 capability evidence already answers the question adequately in one paragraph.

---

## 12. REAL-TIME VALIDATION

Single benchmark, GPU idle, no concurrent training, **3 independent runs**,
reporting median / p95 / p99 / SD / range / FPS, separately for:
**model latency** (forward+NMS), **pipeline latency** (stabiliser + guidance +
governor), **audio latency** (τ from rendered files).

Purpose: classify the system as model-, pipeline-, or audio-limited. Current
evidence says **audio-limited by 1–2 orders of magnitude**, and that statement
survives the entire 31.9–107.2 ms spread. Under Thesis B this becomes a short
system-characterisation subsection, not a contribution.

---

## 13. SAFETY — binding language rules

**Prohibited:** "assistive device", "navigation aid for the blind", "ensures
safety", "detects potholes reliably", "real-time warning system for VI users",
any implication of clinical/operational validation, any accuracy framing.

**Required wording:** research prototype; not a mobility aid; not evaluated with
blind or visually-impaired users; detector performance on unseen roads is poor
(mAP@0.5 ≈ 0.08, recall ≈ 0.14) and unsuitable for reliance.

**Required disclaimer (verbatim in Limitations):**
> PathSense is a research prototype. It has not been evaluated with blind or
> visually impaired participants, has not been validated as a mobility aid, and
> must not be relied upon for navigation or hazard avoidance. Its detector fails
> to generalise to unseen roads in our evaluation.

**Safe testing without blind participants:** offline replay on recorded video;
sighted-operator instrumented walks; blindfolded trials only in closed
pedestrian areas with a spotter and a cane retained.

---

## 14. PATH MEMORY — hard decision

**STOP.** Simulation-only. One sentence in Future Work. No further experiments,
no architecture-diagram prominence, no results-section presence. Code stays in
the repo.

---

## 15. FROZEN ARCHITECTURE

Freeze: pothole detector (`best.pt`) → optional general detector (`yolo11n.pt`)
→ stabiliser → guidance (urgency + zone) → governor → audio encoding.
Frozen APIs: `/detect`, `/detect-video`, `/status`.
Frozen research tooling: `research/dataset/`, `research/eval/`,
`research/training/`, `research/experiments/`, `research/verify_claims.py`.
**Removed from the research story:** Path Memory, Civic Connect, Vision
Insights, all frontend work. They remain in the product; they are not in the
paper.

---

## 16. REPOSITORY CLEANUP

| Category | Items |
|---|---|
| **KEEP (evidence chain)** | `dataset_audit.json`, `dataset_split*.json`, `detector_eval_*.json`, `ablation.json`, `dwell_rule.json`, `detector_roles.json`, `verify_claims.py`, all `research/` scripts |
| **ARCHIVE (keep, mark superseded)** | `jitter.json`, `command_churn_*.json`, `audio_scheduling.json` — retain as the evidence that killed the jitter claim |
| **DELETE FROM PAPER** | 36× jitter claim; 0.4126 "honest generalisation"; 8,028 instances; `D = α·τ` as a law; all Path Memory numbers; the 0.463 accuracy framing; the "Fast Enough to See" title |
| **DO NOT DELETE FROM REPO** | everything above — the retractions are part of the method story |
| **RENAME** | `PHASE2_EVAL.md` → already a superseded pointer; keep |
| **REPRODUCE** | latency (3 clean runs); τ/coverage via H3 |
| **DANGEROUS — purge references now** | deleted-run 0.1036 figure (unverifiable); contaminated metrics quoted without labels; old latency numbers without conditions |

---

## 17. PAPER STRUCTURE (evidence-first)

**Title (working):** *How Much Does Recording-Level Leakage Inflate Pothole
Detection? A Multi-Dataset Measurement*

**Abstract:** problem (video-derived benchmarks, frame-level splits) → prior
work proposes grouping but does not quantify the gap → we measure it on N
datasets → magnitude → released splits → implication for the literature.

**RQ1** How prevalent is recording-level leakage in public pothole datasets?
**RQ2** How much does it inflate reported detection performance?
**RQ3** Does the inflation persist under controlled training-diversity budgets?

**Contributions:** (1) leakage taxonomy + audit of N datasets; (2) first
quantification of the inflation gap; (3) released recording-grouped splits and
tooling; (4) a negative result on cross-road generalisation.

**Sections:** Intro · Related Work (leakage; pothole benchmarks) · Leakage
Taxonomy & Detection · Datasets · Grouped Split Protocol · Experimental Setup ·
Results (prevalence, inflation, per-drive CIs) · Discussion (what this means for
published numbers) · Limitations · Safety · Conclusion.

**Audio:** at most one short subsection, only if H3 replicates. Otherwise cut.

---

## 18. FIVE HOSTILE REVIEWERS — top objections and status

**R1 ML/detection:** "grouped splitting is known" → *cite it; claim only
magnitude*. **Neutralised.** "0.08 mAP means your model is broken" → *it is a
negative result, reported as such*. **Neutralised under Thesis B.**
"YOLOv8n only" → **standing**, mitigate with YOLOv8s if time.

**R2 assistive tech:** "no blind users" → **standing, disclosed**; under Thesis B
the paper no longer claims an assistive result, which largely defuses it.
"dashcam ≠ pedestrian" → reframed as motivation. **Mostly neutralised.**

**R3 statistics:** "effective n≈2" → *per-drive + bootstrap CIs* (M5).
**Neutralised if M5 runs.** "no significance test" → *we report CIs and effect
sizes and explicitly decline significance*. **Neutralised.** "single seed" →
**standing.**

**R4 novelty:** "this is just Find-the-Leak applied elsewhere" → *they defer the
magnitude to future work; we supply it, across N datasets*. **Neutralised only
at N ≥ 3.** "one dataset" → **FATAL at N = 1.**

**R5 systems:** "latency varies 3.4×" → *3 clean runs, report distribution*
(H2). **Neutralised.** "audio claims unsupported" → *cut*. **Neutralised.**

**Remaining fatal objection: N = 1.** Everything else is answerable.

---

## 19. STOP/GO GATES

1. **N < 3 datasets audited** → do not submit Thesis B; fall back to A or delay.
2. **Inflation does not replicate on dataset 2** → leakage is dataset-specific;
   Thesis B dies; reconsider entirely.
3. **Matched jitter ratio ≤ 1** → *already true* → **jitter contribution deleted.**
4. **τ/coverage fails to replicate in H3** → delete the audio section entirely.
5. **Bootstrap CI for the inflation ratio includes 1.0** → the headline claim is
   not supported; stop.
6. **v2_antioverfit ≤ v2_default on validation** → the augmentation ablation is
   negative; report it and stop tuning.
7. **Any number in the paper fails `verify_claims.py`** → block submission.
8. **Any citation cannot be verified against the publisher record** → remove it.
9. **Cross-road mAP stays < 0.15 after all interventions** → never describe the
   system as deployable; keep the safety disclaimer verbatim.
10. **If the batch-16 re-run cannot be completed** → report the ablation with the
    batch confound disclosed, or drop the augmentation arm entirely.

---

## 20. EXECUTION ORDER

### TODAY (no GPU — training is running)
* **DO NOW:** purge the retracted jitter claim from all six documents.
* **DO NOW:** M5 — per-drive metrics + bootstrap CIs on existing predictions.
* **DO NOW:** shortlist 3–5 public pothole datasets for M1.
* **DO NOT YET:** any training; any new audio experiment; U2.

### AFTER `v2_antioverfit` FINISHES
1. M3 — evaluate both arms on validation, apply the selection rule.
2. M4 — score winner + `best.pt` on the untouched v2 test split, once.
3. H2 — clean latency, 3 runs.
4. **Decide on the batch-16 re-run** (needs approval).

### WEEK 1 — the paper lives or dies here
5. M1 — download and audit datasets 2 and 3.
6. M2 — random vs grouped, paired, per dataset.
7. **GATE 1 and GATE 2 evaluated.**

### WEEK 2
8. H1 — grouped 5-fold CV on the primary dataset.
9. H3 — synthetic τ/coverage replication. **GATE 4.**
10. Dataset-merging generalisation run if time.

### WEEK 3
11. Freeze all numbers; run `verify_claims.py`; verify every citation.
12. Regenerate figures from final artefacts.

### FINAL WEEK
13. Write the paper. Hostile-review pass. Safety wording check. Submit or delay
    per the gates.
