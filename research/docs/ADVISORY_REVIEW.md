# ADVISORY_REVIEW.md — independent assessment

Written as an outside advisor. Prior plans in this repository were **not**
treated as authoritative. Where I previously recommended something and now
think it was wrong, I say so.

---

## 0. The finding that changes my recommendation

Last turn I told you the leakage-inflation measurement was novel because
*Find the Leak, Fix the Split* (arXiv 2511.13944, 2025) defers magnitude
quantification to future work. **That was incomplete advice.** I checked the
other nearest paper properly:

> **Analyzing Information Leakage on Video Object Detection Datasets by
> Splitting Images Into Clusters With High Spatiotemporal Correlation**
> — IEEE, 2024 (ieeexplore 10485397)

Per its abstract, it: identifies leakage from spatially correlated video
frames; proposes a **clustering split** (CLIP features → t-SNE → DBSCAN /
OPTICS / Agglomerative); and evaluates using **YOLOv8** — explicitly to prevent
"inflated performance metrics that occur with random splitting."

That is: same problem, same fix, same detector family, **published in IEEE, one
year ago**. I could not retrieve the full text (403), so I cannot state their
exact numbers — but a reviewer will find this paper in one search, and the
burden will be on us to explain what is left.

**Consequence: "we are the first to quantify leakage inflation" is not
defensible and must be dropped.** My previous novelty assessment was too
optimistic.

---

## A. Thesis validity

**The leakage thesis survives, but not as a novelty claim — only as a
domain-specific replication with released artifacts.**

Honest positioning: *"A known evaluation flaw, applied to a domain that has not
been audited, with corrected splits released and the downstream consequence
measured."* That is a legitimate paper at an **IEEE/Scopus conference**, which
is the tier you named. It would not survive at a selective venue.

What makes it defensible at that tier:
- the audit is real, reproducible and machine-verified;
- the domain (pothole/road-damage) genuinely has not been audited this way;
- the pothole literature reports mAP up to ~99.5%, so the finding has a target;
- you release corrected splits, which is a concrete artifact.

What keeps it from being strong:
- the method is published, in IEEE, with the same detector family;
- one dataset;
- no causal isolation as currently designed (§C).

---

## B. Novelty audit — hostile

| Already done | By whom |
|---|---|
| Leakage from spatially correlated video frames | IEEE 2024 (10485397) |
| Cluster/group-based split to prevent it | IEEE 2024; arXiv 2511.13944 (2025) |
| Evaluating that with YOLOv8 | IEEE 2024 |
| Leakage taxonomy, near-duplicate memorisation | Data Leakage in Visual Datasets, ICCV-W 2025 |
| Leakage in automotive perception | arXiv 2410.23312; 2604.06899 |
| Exact + perceptual duplicate detection (MD5, dHash) | standard, decades old |
| KITTI found leaky | prior work |

**What is actually left for you:**
1. The **pothole/road-damage domain** has not been audited this way (I found no such paper).
2. **Grouping by recording metadata** (timestamps encoding 60-second clips → drives) rather than by visual clustering — cheaper and exact where metadata exists. This is a *minor methodological note*, not a contribution.
3. **Released corrected splits** for specific public datasets.
4. The **seen/unseen within-split measurement** (+0.228 mAP from exposure alone) — a cleaner causal isolation than protocol comparison (§C).

**Are we allowed to say "first"? No.** Not "first to quantify", not "first to
identify", not "first to apply".

**Replacement wording that is safe:**
> "To our knowledge, recording-level leakage has not previously been
> characterised in public pothole detection benchmarks. We apply established
> grouped-splitting methodology [IEEE 2024, arXiv 2025] to this domain and
> report the resulting change in measured performance."

That sentence is honest, survives a prior-art check, and still states a
contribution.

**Is this novel enough?** For an IEEE/Scopus conference: **borderline-yes, if
multi-dataset.** For anything selective: **no.**

---

## C. Causality — the most important methodological problem

**The current design does not support "leakage causes inflation."**

Comparing 0.4633 (original frame-level split) with 0.0801 (grouped split)
compares **two different models on two different test sets**. Confounded by:
test-set content and difficulty, image counts, training diversity (15 vs 31
drives — which you already showed matters, 0.042 → 0.080), class balance, scene
composition. A reviewer will list these in one paragraph.

**The clean causal evidence you already have, and should promote to the
headline, is different:** within *one* grouped test split, the same checkpoint
scores

- **0.6405** on frames that were in training,
- **0.4126** on frames that were not — **from the same drives**,

a **+0.228** gap. Same model, same split, same distribution — the only variable
is *frame-level* exposure. **That is a controlled measurement of memorisation.**

> **Correction.** An earlier version of this passage said "frames whose drives
> were / were not in training". That is wrong and would have put the retracted
> drive-level framing into the paper. Both sets come from the *same* drives;
> only 1 of 972 images in this split came from a drive the checkpoint had never
> seen. The measured effect is memorisation of individual frames, **not**
> cross-road generalisation. See `MODEL_EXPERIMENTS.md` §2.

**Safe wording:**
- ✔ "Measured performance differs substantially between frame-level and recording-level evaluation protocols."
- ✔ "Within a fixed test set, exposure to an individual *frame* during training is associated with a +0.228 mAP@0.5 difference."
- ✘ "…exposure to a *recording*…" — the split does not separate recordings.
- ✘ "Leakage causes a 5.8× inflation."

---

## D. Multi-dataset requirement — and a trap

3 datasets is a realistic minimum; 5 adds little. **But independence is the real
issue, and it is a trap.**

Many Roboflow pothole datasets are **re-exports or derivatives of each other**.
If datasets A and B share source images, they are one dataset, and a
"multi-dataset replication" would be circular.

**Therefore, before any multi-dataset claim, cross-dataset image hashing is
mandatory** (MD5 of decoded pixels + dHash across dataset pairs). Cost: an hour,
CPU.

**This check may itself be the more interesting result.** If public pothole
datasets share images, then cross-dataset evaluation in the existing literature
is also contaminated. I have not seen that reported for this domain. If you want
one genuinely new thing to look for, **that is where I would look** — it is
cheap, it is falsifiable, and a null result is still publishable as due
diligence.

Also: different *versions* of one Roboflow dataset are **not** independent.
Datasets differing greatly in size create weighting problems — report per
dataset, never pooled.

---

## E. Statistics

| Analysis | Verdict |
|---|---|
| **Bootstrap CI with the DRIVE as the resampling unit** | **Essential.** Costs minutes on existing predictions. Fixes effective-n ≈ 2 |
| **Per-drive metrics reported individually** | **Essential.** Exposes that 2 drives dominate |
| Paired per-drive differences + effect size | Strongly recommended |
| Inflation reported as ratio **and** absolute gap | Strongly recommended (ratios explode near zero) |
| Grouped 5-fold CV | High value, not essential if bootstrap CIs are reported |
| p-values / significance tests | **Unnecessary and unsafe** at 7 drives. Report intervals |
| Multiple-comparison correction | Unnecessary — don't run enough tests to need it |

Bootstrapping over **images** would be wrong: images within a drive are not
independent. That error would be caught.

---

## F. Experiment classification

**ESSENTIAL:** cross-dataset duplicate check; bootstrap-over-drives + per-drive
metrics; seen/unseen within-split measurement (already done); ≥2 more datasets
audited (audit only — no training needed for prevalence).

**HIGH VALUE:** random-vs-grouped training on ≥2 datasets; grouped 5-fold CV;
clean latency ×3.

**OPTIONAL:** YOLOv8s as a capacity control; training-diversity sweep.

**UNNECESSARY:** unified-vs-dual detector; model-size zoo; temporal models;
Path Memory; audio re-runs.

**DANGEROUS / DISTRACTING:** any further audio or jitter experiment — the claim
is dead and revisiting it burns time and invites reviewers to ask why it is
there; pedestrian data collection *for this paper* (it belongs to a different,
better paper).

---

## G. Model selection

**Use one fixed baseline: YOLOv8n. Do not build a model zoo.**

The scientific question is about *evaluation protocol*, not architecture. Adding
YOLOv8s/YOLO11n invites "your conclusion may be architecture-specific" without
resolving it, unless you run all datasets × all architectures — which you cannot
afford. One optional YOLOv8s run on one dataset, framed as a capacity check, is
the most I would do.

---

## H. The 0.08 / 0.14 cross-road result

It is **a mixture, and must be framed as one**: insufficient training diversity
(demonstrably — 0.042 → 0.080 when drives doubled), domain narrowness, small
model, and a genuinely hard task. It is **not** clean evidence that "pothole
detection does not generalise."

Frame it as: *"under recording-grouped evaluation, this configuration
generalises poorly to unseen roads; part of the deficit is attributable to
training diversity, and the remainder is not isolated by our experiments."*

Do not build the paper's headline on it. It is supporting evidence and an
honesty signal, not a finding.

---

## I. Reproducibility & licensing

DashCam v14 is **CC BY 4.0** — redistribution with attribution is permitted, but
check each additional dataset separately; **do not assume**. Some Roboflow
datasets are non-commercial or unspecified.

If redistribution is not permitted, you can still release everything that
matters: **split definition files (image filename → split), session/drive
assignments, image hashes, leakage-detection scripts, training configs, seeds,
per-drive results, and evaluation scripts.** That is sufficient for
reproducibility without redistributing pixels.

---

## J. Paper identity

| Identity | Verdict |
|---|---|
| A. Assistive navigation system | **No** — no user evaluation, poor detector, safety exposure |
| B. Pothole detection model | **No** — 0.08 cross-road; nothing to claim |
| C. Audio guidance | **No** — central claim retracted |
| **D. Dataset/evaluation reliability, pothole domain** | **Best available** |
| E. General road-damage benchmark reliability | Stronger in principle, but requires far more datasets than you can audit |

---

## K. Three hostile reviewers

**R1 (novelty):** *"This is IEEE 2024 (10485397) applied to potholes."*
**Valid, and the single most likely rejection reason.** Answerable only by:
never claiming first; multi-dataset replication; the cross-dataset duplication
check; released splits. **Major, not automatically fatal at a Scopus-tier
venue.**

**R2 (methodology):** *"You compare different test sets and call the difference
inflation."* **Valid and currently unanswered.** Answered by promoting the
seen/unseen within-split comparison (+0.228) and reporting drive-level bootstrap
CIs. **Fatal if unaddressed; fully fixable.**

**R3 (relevance/safety):** *"You present an assistive aid for blind users with
recall 0.14."* **Valid.** Answered by removing all assistive framing from the
claims, keeping it as motivation only, and including an explicit
non-deployment disclaimer. **Major; fully fixable by wording.**

### Top 5 residual rejection reasons even after the plan
1. Prior art too close (IEEE 2024).
2. Single dataset, or datasets not independent.
3. Causal overclaim in the inflation framing.
4. Small effective sample (7 drives, 2 dominant).
5. Contribution judged "engineering audit, not research."

---

## L. Gates

**RED — do not submit if:** only one dataset; cross-dataset hashing shows the
"independent" datasets share images and this is not disclosed; the inflation
claim is still stated causally; no drive-level CIs; any "first" claim remains;
any assistive-capability claim remains.

**YELLOW — submit with known risk if:** 2 datasets; CIs wide but exclude zero;
novelty framed purely as domain replication.

**GREEN — reasonably defensible if:** ≥3 verified-independent datasets;
seen/unseen controlled measurement as the headline; drive-level bootstrap CIs;
released splits; no first/causal/assistive claims.

**If the effect does not replicate**, the paper is still publishable as a
negative/limitation study *provided* the framing changes to "we tested whether
this generalises and it did not" — that requires the multi-dataset work anyway.

---

## M. Decision

**Option 2 — CURRENT THESIS IS PROMISING BUT NEEDS MODIFICATION.**

Three modifications:
1. **Drop the novelty claim.** No "first". Reposition as domain replication +
   released artifacts.
2. **Change the causal backbone** from the 0.463 → 0.080 protocol comparison to
   the **seen/unseen within-split +0.228** measurement.
3. **Add the cross-dataset duplication check** before any multi-dataset claim —
   it guards the thesis and may be the most interesting thing you find.

I am not recommending Option 1, because the plan I wrote last turn rested on a
novelty claim I can no longer defend.
