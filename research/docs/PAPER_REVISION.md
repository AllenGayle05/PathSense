# PAPER_REVISION.md — what changes in the paper, and why

The existing draft (`paper/PathSense_IEEE_Paper.docx`, *"Fast Enough to See,
Too Slow to Say"*) is **the right paper**: its contribution is the audio
bottleneck, which is the contribution this audit independently confirms as the
defensible one (`CONTRIBUTION_DECISION.md`). It does not need rewriting. It
needs four corrections and three additions, all listed here with sourced
numbers.

Paragraph indices refer to `research/results/_paper_text.txt`.

---

## A. Corrections — claims that are now known to be wrong or unsupported

### A1. The detector accuracy figure is leakage-inflated `[para 9, 59-60]`

Current text: *"It reaches mAP@0.5 of 0.463"*, sourced from the validation split
recorded in the checkpoint.

**Problem.** 99.4% of that validation split comes from recordings that also
appear in training (`DATASET_AUDIT.md` §4). The number is not an accuracy; it is
largely a measure of how well the model memorised specific roads.

**RETRACTION — read before writing anything.** An earlier version of this
document proposed **0.413** as the "honest generalisation" replacement. **That
was wrong and must not be used.** Those 279 images are unseen *frames* drawn
from roads the checkpoint had trained on — only 1 of 972 came from a drive the
model had never seen. 0.413 is within-road performance.

**Required replacement.** Report three clearly-labelled quantities and never
collapse them into one:

> The detector is a YOLOv8n backbone of 3.01 M parameters initialised from COCO
> weights and fine-tuned on a single pothole class. Three numbers must be
> distinguished. On the validation split shipped with the dataset it reaches
> mAP@0.5 = 0.463, but 99.4% of that split comes from recordings that also
> contributed training frames. On unseen *frames* from roads it had already
> trained on, it reaches 0.413. On genuinely **unseen roads** — whole recording
> drives held out — a model of the same architecture trained on a
> drive-disjoint split reaches **mAP@0.5 = 0.080**. The first two figures
> measure memorisation of specific roads to differing degrees; only the third
> measures generalisation to new ones.

Sources: `research/results/detector_eval_best_original.json`,
`research/results/detector_eval_v2_default_valid.json`.

### A2. The paper must not describe this detector as adequate

The paper's argument does not depend on detector accuracy — that is one of its
genuine strengths — but no sentence may imply the detector is validated.
Cross-road mAP@0.5 of ~0.08 is **poor**, and the paper must say so plainly
rather than hiding behind the contaminated 0.463.

Two honest framings that are available:

* Published assistive-navigation detectors report AP in a low range too
  (YOLO-OD: 30.02%, `LITERATURE.md` §1), though not this low.
* **A weak detector strengthens the paper's actual claim**, because the audio
  bottleneck exists regardless of detector quality, and a *better* detector
  produces *more* command changes and therefore more audio load, not less.

### A3. The dataset is now identifiable and must be cited properly `[para 53-54, Setup]`

The draft does not name the dataset's true source. Add to Experimental Setup:

> The detector was trained on **DashCam v14**, published on Roboflow Universe
> (workspace `yolo-ewrwa`, project `dashcam-mg6en`) under **CC BY 4.0**:
> 7,074 images at 640x640, 12,221 annotations of a single `pothole` class,
> 2,878 (40.7%) background images. The export applied "Resize to 640x640
> (Stretch)", so aspect ratio is not preserved. 371 of the annotations are
> segmentation polygons rather than boxes; Ultralytics converts these to their
> enclosing box at load time.

**Do not write "8,028 instances"** — an earlier internal count that was wrong.
The correct total is 12,221.

### A4. The single-video validity figures must be presented as one sequence, not as a general result `[para 14]`

Current text: *"Scored on completion the deployed system delivers 5.1 % of its
utterances; scored on validity it delivers 2.6 %."*

**Problem.** Those come from one 15 s clip (n=1). They are reproducible but not
generalisable, and a reviewer will say so.

**Required change.** Keep them as a worked example of a single sequence, and
add the multi-sequence result (§B2 below) as the general claim.

---

## B. Additions — new results that strengthen the paper

### B1. Dataset leakage as a measured quantity (new subsection in Results)

This is a genuinely publishable finding in its own right and costs half a page.

> The split shipped with the dataset was made by shuffling individual video
> frames. 99.4% of validation and test images come from recordings that also
> contributed training frames, 18 groups of pixel-identical images straddle the
> splits, and 1,401 cross-split image pairs fall within a dHash Hamming
> distance of 3. We rebuilt the split at the level of a *drive* — a maximal run
> of 60-second clips recorded within 600 s of each other — yielding 45
> independent units and, by construction and by verification, zero cross-split
> near-duplicates.
>
> Scoring the unmodified checkpoint on nested subsets separates two effects.
> Within one drive-level test split, the model scores **mAP@0.5 = 0.640 on
> frames it trained on against 0.413 on frames it did not**, a gap of 0.228
> attributable to memorisation. Comparing two subsets neither of which was
> back-propagated on, session-level visual leakage accounts for a further
> **+0.050**. The originally reported 0.463 is inflated by roughly 12% relative.

Source: `research/results/dataset_audit.json`, `dataset_split.json`,
`detector_eval_best_original.json`. Table: `DATASET_AUDIT.md` §6.

### B2. The churn decomposition — the strongest new result

This corrects and sharpens the paper's central mechanism.

> The paper's premise is that the guidance command changes faster than speech
> can describe it: on the evaluation clip the command changes 5.73 times per
> second while one spoken alert occupies 1631 ms. That measurement is
> reproduced here. But it does not by itself establish that the *world* changes
> that fast, and it turns out that it does not.
>
> On 25 labelled recording sequences (1,483 frames) we compute the guidance
> command from ground-truth hazard geometry. The command changes **0.16 times
> per second**, with a median stable run of 1.2 s. Driven by ground truth
> alone, a naive speak-on-every-change policy is already 70.5 +/- 27.1% valid at
> the native rate and 100% valid once the sequence is stretched to a walking
> pace.
>
> The gap between 0.16/s and 5.73/s is therefore not the world; it is the
> perception layer. This is confirmed without reference to labels: 26 command
> reversals of the form A -> B -> A complete within **80 ms** on the evaluation
> clip. No real hazard geometry can flip a lateral command and flip it back in
> 80 ms. The command-change rate also collapses monotonically as the sampling
> interval grows (5.73/s at 40 ms, 0.87/s at 600 ms), which is the signature of
> high-frequency flicker rather than genuine motion.
>
> **The audio channel is saturated by perception jitter, not by world change.**

Sources: `research/results/audio_scheduling.json`, `jitter.py` ->
`research/results/jitter.json`, `command_churn_best_original.json`.

### B3. The factorial ablation, and the design rule it reveals

The earlier cumulative ladder (raw → +stabiliser → +governor → +earcon) showed
the full system was better but could not say which mechanism was responsible.
A 2×2×2 factorial can, and it changes the conclusion.

> | stabiliser | governor | encoding | tau (ms) | cmd changes | utt/s | completed | coverage |
> |---|---|---|---|---|---|---|---|
> | raw | none | sentence | 1631 | 86 | 5.80 | 1.1% | 100% |
> | raw | none | earcon | 167 | 86 | 5.80 | 23.0% | 100% |
> | raw | governor | sentence | 1631 | 86 | 0.07 | 100% | **12.6%** |
> | raw | governor | earcon | 167 | 86 | 0.80 | 100% | 79.3% |
> | stabilised | none | sentence | 1631 | 28 | 1.93 | 6.9% | 100% |
> | stabilised | none | earcon | 167 | 28 | 1.93 | **79.3%** | **100%** |
> | stabilised | governor | sentence | 1631 | 28 | 0.20 | 100% | **41.4%** |
> | **stabilised** | **governor** | **earcon** | **167** | 28 | 1.40 | **100%** | **100%** |
>
> The stabiliser is the dominant mechanism: it cuts command changes from 86 to
> 28 and lengthens the median stable command from 80 ms to 360 ms, a factor of
> 4.5. The encoding is what makes scheduling affordable. The governor supplies
> only the final increment — stabiliser plus earcon alone already reaches 79.3%
> completion at full coverage.

Then state the rule that explains every row, which is the paper's most
transferable output:

> The governor admits a command only after a dwell requirement `D = alpha·tau`.
> It is therefore free only when `alpha·tau` is shorter than the typical stable
> lifetime of a guidance command, and otherwise it converts utterance
> completion into discarded guidance. Measured at alpha = 0.75 against a median
> stabilised command lifetime of 360 ms: sentence `D/run = 3.40`, word 2.71,
> earcon 0.35 — which is exactly why the first two collapse coverage to 41.4%
> and 12.6% while the third costs nothing.

Source: `research/results/ablation.json`, `research/results/dwell_rule.json`.

## C. Limitations section — additions that must be made `[para 95-97]`

The current limitations section is good. Add these, none of which can be fixed
by more analysis:

1. **Training data is vehicle dashcam footage; the target user is a
   pedestrian.** Viewpoint (~1.5 m bonnet height vs chest height), approach
   speed, motion blur and scale distribution all differ. No pedestrian-height
   pothole data was available. This is the single largest external-validity
   threat in the work.
2. **Aspect ratio was destroyed by the dataset export** ("Resize to 640x640
   Stretch"), so training geometry does not match an unstretched camera feed.
3. **The 0.6 s frame interval of the labelled sequences is inferred** from the
   `_0060` naming convention. Results are reported across a sweep of time
   dilations so no conclusion rests on it.
4. **No user study.** Utterance validity is an objective proxy for usefulness,
   not a measure of comprehension, trust, workload or safety. Whether an earcon
   carries enough information for a blind pedestrian to act on is **not
   established by this work** and is the obvious next experiment.
5. **n = 25 sequences from one dataset, one geography, one camera.**
6. **Path Memory is implemented but evaluated only in simulation** and is
   reported as such.

---

## D. Things the paper must NOT claim

* Not "first to use YOLO for pothole detection for blind pedestrians."
* Not "first to use earcons instead of speech" — see the 2023 meta-analysis.
* Not "first context-aware audio notification scheduler" — **Nomadic Radio
  (CHI 1999 / ToCHI 2000) must be cited and distinguished.** The distinction to
  draw explicitly: Nomadic Radio schedules on *listener interruptibility*;
  this work schedules on *referent validity* — whether the fact being described
  survives the utterance. In Nomadic Radio the message does not expire.
* No claim that Path Memory's simulated results are real-world results.
* No claim of IEEE acceptance likelihood.

---

## E. Suggested revised abstract

> A camera-based walking aid that names road hazards aloud is normally
> engineered as a detection problem, with detector speed treated as the binding
> constraint. We built such a system — a YOLOv8n pothole detector, a lateral
> guidance rule and a browser speech interface — and instrumented every stage.
> On a laptop CPU the whole perception-to-decision chain completes in about
> 52 ms, while a single spoken alert occupies the auditory channel for 1631 ms,
> measured across 85 renderings spanning two voices and four speaking rates: the
> audio channel is roughly 31x slower than the computation feeding it. We
> formalise an utterance as *valid* only if the instruction it carries remains
> true for its entire duration, and show on 25 labelled road sequences that the
> command instability saturating this channel originates in perception rather
> than in the world — ground-truth hazard geometry changes the guidance command
> 0.16 times per second against the detector's 5.73, including reversals that
> complete within 80 ms. A 2x2x2 ablation then isolates what fixes it:
> temporal stabilisation is the dominant mechanism, lengthening the median
> stable command from 80 ms to 360 ms, while duration-aware scheduling is free
> only when its dwell requirement is shorter than that lifetime — at full
> sentence length it reaches complete utterance delivery while silently
> discarding 59% of guidance events. Finally we show the dataset's published
> split is not independent (99.4% of validation images come from recordings used
> in training) and that under a drive-disjoint split the same architecture
> reaches only **mAP@0.5 = 0.080 on unseen roads**, against 0.463 on the
> contaminated split — a detector result we report as a negative finding rather
> than a system capability. Code, split definitions and all measurement scripts
> are released.

**Note on the abstract's detector claim.** It reports a *negative* result
deliberately. Attempting to present 0.463, or the retracted 0.413, as this
system's accuracy would not survive a reviewer who reads the split definition.
