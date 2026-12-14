# REVIEWER_ATTACK.md — trying to reject this paper

Written adversarially, as Reviewer 2. Each objection is scored:
**FATAL** (would sink it), **SERIOUS** (needs a real answer), **ANSWERABLE**
(the paper already handles it or can). Each is followed by the honest status —
fixed, mitigated, or standing.

---

## R1. "The detector is off-the-shelf YOLOv8n. Where is the novelty?" — ANSWERABLE

**Attack.** Fine-tuning YOLOv8n on a public pothole dataset is an
undergraduate exercise. Three 2024-25 papers already do obstacle detection for
visually impaired navigation with YOLO variants.

**Answer.** The paper does not claim detector novelty and must not. Its claim
is about the output stage: the auditory channel. The detector is deliberately
standard so that the bottleneck result is not an artefact of an unusual model.

**Status: fixed** — `LITERATURE.md` §1 states explicitly that YOLO-for-potholes
is not a contribution, and `PAPER_REVISION.md` §D forbids the claim.

## R2. "Your training/test split leaks." — WAS FATAL, now fixed and turned into a result

**Attack.** The dataset is video frames split by shuffling. Adjacent frames of
the same clip sit in train and test. Your mAP is memorisation.

**Answer.** Correct, and the audit found it independently before this review:
99.4% of validation and test images come from recordings that also appear in
train; 18 pixel-identical groups straddle splits; 1,401 cross-split pairs sit
within dHash Hamming 3. The split was rebuilt at the level of whole recording
*drives* (45 units, verified zero cross-split near-duplicates), and the
inflation was **measured**: 0.640 mAP@0.5 on trained-on frames vs 0.413 on
unseen frames within the same split.

**Then the fix went further than the reviewer asked.** An intermediate claim
that 0.413 was the "honest generalisation" figure was **retracted**: those
images are unseen *frames* from roads the model had trained on. Under a fully
drive-disjoint split the same architecture reaches **0.080** (see R16).

**Status: fixed, and promoted to a contribution** (`PAPER_REVISION.md` §B1).
The headline changes from 0.463 to **0.080 cross-road**, with 0.463 and 0.413
retained as the contaminated and within-road comparisons.

## R3. "Your central claim rests on one 15-second video." — WAS FATAL, now mitigated

**Attack.** n=1. The "5.73 command changes per second" and "0.7% valid" numbers
come from a single clip. That is an anecdote.

**Answer.** The scheduling comparison now runs over **25 labelled recording
sequences (1,483 frames)** with mean ± standard deviation reported per
configuration, and the churn decomposition is measured against ground-truth
hazard geometry rather than the detector's own output.

**Status: mitigated, not eliminated.** 25 sequences from **one dataset, one
geography, one camera** is better than one clip but is not a broad evaluation.
The paper must say so. *Standing weakness.*

## R4. "You claim the world changes faster than speech. Prove it." — this attack lands, and the paper's story had to change

**Attack.** Your premise is that vision outpaces speech. But a pothole does not
move. Why would the guidance command change 5.73 times a second unless your
detector is simply unstable?

**Answer — and the reviewer is right.** Measuring the command from ground truth
gives **0.16 changes/s**, not 5.73. Naive speak-on-change is already 70.5% valid
at the native rate and 100% at walking pace. The 5.73/s is the detector, not the
world: 26 A→B→A reversals complete within 80 ms, and the change rate collapses
monotonically with sampling interval — both signatures of flicker.

**Status: fixed by changing the claim.** The paper now argues the audio channel
is saturated by *perception jitter*, which is a sharper and better-supported
statement than the original. This is the single most important correction in
the audit.

## R5. "Your 'validity' metric is self-referential." — fixed

**Attack.** You score utterances against your own detector's output. A
confidently wrong detection produces a 'valid' utterance.

**Answer.** Exactly right about the original experiment. In
`command_churn.py` the scheduler is driven by detector commands but scored
against **ground-truth** commands, so a confidently wrong instruction counts as
invalid.

**Status: fixed.**

## R6. "The governor's benefit is a tuning artefact — you picked α after seeing results." — SERIOUS, partially standing

**Attack.** α is swept and you report the best. That is selection on the test
set.

**Answer.** The full sweep (α ∈ {0, 0.25, 0.5, 0.75, 1.0, 1.5}) is reported for
every configuration, not just the winner, so the trade-off curve is visible and
the reader can see that no α is uniformly best. More importantly the paper's
conclusion is a **negative** result about the governor — that scheduling alone
cannot work at α of any value without collapsing coverage to 41%.

**Status: mitigated.** No held-out tuning split exists for α. *Standing.*

## R7. "Earcons win trivially because they are short. That is not a finding." — ANSWERABLE

**Attack.** Of course a 167 ms tone beats a 1631 ms sentence. You have shown
that short things are short.

**Answer.** The non-trivial part is the *negative* half: that the alternative
repair — scheduling — provably cannot substitute for it. The paper quantifies
the exact price of trying (coverage 100% → 41%) and identifies the constraint
that forces the choice: no policy can fit a 1631 ms utterance into a signal
whose stable runs are shorter than that. The contribution is the constraint,
not the preference for tones.

**Status: answerable, but the framing must be explicit** or the reviewer will
read it as trivial. `PAPER_REVISION.md` §B3 makes the framing mandatory.

## R8. "You trained on car dashcam footage for a pedestrian system." — SERIOUS, standing, unfixable here

**Attack.** Your entire dataset is vehicle-mounted forward-facing road video at
driving speed. Your user walks. Viewpoint, height, scale, blur and approach
rate are all wrong. Your numbers do not transfer.

**Answer.** Fully conceded. No pedestrian-height pothole dataset was available.
This is the largest external-validity threat in the work and it cannot be fixed
by re-splitting or retraining — it requires new data collection.

**Status: standing, disclosed prominently.** *This is the objection most likely
to actually cost the paper.*

## R9. "No user study. You never showed a blind person can use this." — SERIOUS, standing

**Attack.** Utterance validity is a proxy. You have not shown an earcon conveys
enough for a pedestrian to avoid a pothole, nor measured workload, trust, or
safety.

**Answer.** Conceded without qualification. The paper measures a system
property, not a human outcome, and must say so in the abstract as well as the
limitations. No user study was run and none is invented.

**Status: standing.** For a systems/measurement venue this is acceptable if
scoped honestly; for an HCI venue it is close to fatal. **Venue choice matters
more than any other decision here** (see §Verdict in `IEEE_READINESS.md`).

## R10. "Path Memory is in your system diagram but evaluated only in simulation." — fixed by scoping

**Attack.** You present persistent hazard memory with GNSS association and
anticipatory warnings, and every number is from a simulator you wrote.

**Answer.** Correct. Path Memory is therefore **not** the paper's contribution
(`CONTRIBUTION_DECISION.md`), is reported as an implemented but
simulation-only component, and no claim rests on its numbers.

**Status: fixed by scoping.** The risk is presentation: if the paper shows Path
Memory prominently a reviewer will assume it is being claimed. Keep it in
future work.

## R11. "Your latency numbers were measured while a GPU training job was running." — fixed

**Attack.** 108 ms per frame contradicts your own earlier 52 ms.

**Answer.** The measurement records `concurrent_gpu_training: true` in its own
output and is re-run clean. Both numbers are in the artefact; only the clean
one is quoted.

**Status: fixed** — the field exists precisely so this cannot be hidden.

## R12. "Only one training seed." — SERIOUS, depends on final state

**Attack.** Single-seed results have no error bar. YOLO runs vary.

**Answer.** Three seeds were launched. Two failed on hardware limits of a 6 GB
laptop GPU (`CUDNN_STATUS_BAD_PARAM_STREAM_MISMATCH`, then `CUDA out of
memory`) and were retried. Whatever number of seeds actually completed is
reported honestly in `MODEL_EXPERIMENTS.md`, with the failures documented rather
than hidden.

**Status: partially standing.** If only one seed completes, the paper must
report the retrained model without a variance claim.

## R13. "Your 12-image 'clean holdout' is meaningless." — fixed

**Attack.** You report metrics on 12 images, 4 of which are the same frame.

**Answer.** Agreed, and it is labelled as such: 12 files reduce to 9 unique
scenes with exactly one positive. It is reported only to show that the shipped
dataset contains almost no uncontaminated data, never as an accuracy estimate.
The 279-image `clean_test_unseen` set carries the actual claim.

**Status: fixed.**

## R14. "Your 0.6 s frame interval is a guess." — mitigated

**Attack.** You inferred the sampling rate from a filename suffix.

**Answer.** True, and flagged as `[INFERENCE]` everywhere it is used. All
conclusions that depend on it are reported across a sweep of time-dilation
factors k ∈ {1,2,4,8}, so no result rests on the specific value.

**Status: mitigated.**

## R15. "Even your corrected detector is weak — 0.41 mAP@0.5." — ANSWERABLE

**Attack.** Below 0.5 mAP is not a working system.

**Answer.** Published assistive-navigation obstacle detectors report AP in the
same range (YOLO-OD: 30.02%). More to the point, the paper's argument is
**independent of detector accuracy** — the audio bottleneck exists regardless,
and a *better* detector makes it worse by producing more command changes.

**Status: answerable,** and it is one of the paper's more elegant properties.

## R16. "Your detector does not work. Cross-road mAP@0.5 is 0.08." — NEW, SERIOUS, and it is true

**Attack.** You report 0.463, then 0.413, and now under a proper drive-disjoint
split your architecture achieves **0.080**. That is not a working pothole
detector. Why is any of this worth publishing?

**Answer.** Conceded in full — and it is now reported as a negative result
rather than buried. Three separate quantities, never merged:

| | mAP@0.5 |
|---|---|
| contaminated (shipped split, 99.4% session-leaked) | 0.463 |
| within-road (unseen frames, roads seen in training) | 0.413 |
| **cross-road (whole unseen drives)** | **0.080** |

Cross-road recall is 0.1392 — on an unfamiliar road the detector misses about
six of every seven pothole instances.

Two things keep the paper alive:

1. **The audio contribution does not depend on detector quality.** The
   bottleneck exists regardless, and a *better* detector produces *more*
   command changes and therefore more audio load, not less. The measurement is
   about the channel, not the model.
2. **The detector collapse is itself a reportable finding** about
   dashcam-sourced pothole datasets: performance that looks like 0.46 under the
   published split is 0.08 across roads. Anyone training on this dataset — and
   it is a public Roboflow dataset — is measuring memorisation.

**Status: conceded, reframed as a negative result.** The paper must not present
this detector as deployable. *Standing.*

## R17. "Your latency numbers vary by 3.4x." — NEW, fixable

**Attack.** You report 31.9 ms, 48.8 ms and 107.2 ms for the same measurement.
Which is it?

**Answer.** 107.2 ms is explained and labelled in its own artefact
(`concurrent_gpu_training: true`). The 31.9 vs 48.8 gap is **not** explained and
is honestly flagged in `SYSTEM_VALIDATION.md` §1 as an open item, with a
controlled repeat scheduled before any figure is quoted. The paper will state a
range and note load sensitivity rather than pick the flattering value.

Crucially the argument is invariant across the whole range: computation is
3–6% of the cost of speaking the result under every measurement.

**Status: disclosed, controlled repeat pending.**

## R18. "You changed the split until you got a better number." — must be pre-empted

**Attack.** v1 gave 0.042, so you built v2 and got 0.080. That is split
shopping.

**Answer.** The selection criterion for both splits is **distributional balance
computed before any model is trained** — image, annotation and positive-image
fractions against target, by seeded search. No model is trained during
selection, and no split was chosen because it scored better afterwards. v2 was
built to fix a **specific, stated confound** (15 training drives), the change
was a hard constraint (31/7/7) rather than a search over outcomes, and **v1 is
retained and reported alongside**, including its worse result.

The honest reading of v1 → v2 is the opposite of shopping: it shows training
diversity accounts for roughly half the collapse (0.042 → 0.080) and that the
rest is not fixed by more roads.

**Status: pre-empted, but the paper must show both splits and both numbers.**

---

## Summary of what survives

| Objection | Severity | Final status |
|---|---|---|
| R2 dataset leakage | was fatal | **fixed + became a contribution** |
| R4 world-vs-perception premise | was fatal | **fixed by correcting the claim** |
| R3 n=1 evaluation | was fatal | mitigated (n=25, one dataset) |
| R5 self-referential metric | serious | fixed |
| R8 dashcam vs pedestrian domain gap | serious | **standing — unfixable here** |
| R9 no user study | serious | **standing — disclosed** |
| R6 α tuning | serious | mitigated |
| R12 single seed | serious | depends on run completion |
| R1, R7, R11, R13, R14, R15 | answerable | handled |

**Two objections stand and cannot be removed by further analysis: the
dashcam-to-pedestrian domain gap (R8) and the absence of a user study (R9).**
Both are inherent to the available data, both are disclosed, and neither is
concealed by the framing. They are what determines the realistic ceiling on
this paper's reception.
