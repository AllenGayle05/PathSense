# CONTRIBUTION_DECISION.md — which contribution the paper makes, and why

> ## ⚠ RETRACTION — read before using anything below
>
> This document contains the claim that perception jitter inflates guidance
> command changes by ~36x (0.16/s ground truth vs 5.73/s detector).
> **That claim is RETRACTED and must not be used.**
>
> The two figures were measured on **different data at different sampling
> intervals**: 0.16/s from 25 dataset sequences at 600 ms, 5.73/s from
> `sample_video.mp4` at 40 ms. The comparison is invalid.
>
> The only **matched** comparison (same 25 sequences, same 600 ms, same
> detector, `command_churn_best_original.json`) gives an excess-change factor of
> **0.86x for the baseline rule and 0.83x for the urgency rule** — the detector
> changes the command *less* often than ground truth. There is no measured
> perception-jitter excess.
>
> What survives: 26 A->B->A reversals completing within 80 ms on one video,
> which shows sub-100 ms flicker **exists** but not that it dominates
> world-driven change. See `EXECUTION_PLAN.md` §0.1 and §6.


This is a research-direction decision, so the reasoning is recorded rather than
just the outcome.

## The two candidates

**Option A — τ-bounded speech scheduling.** Vision produces guidance decisions
far faster than speech can deliver them. The system must decide *what to say,
in what encoding, and when*, so that an instruction is still true when the
listener finishes hearing it.

**Option B — Path Memory.** Persistent, GNSS-associated hazard memory across
repeated visits, enabling a warning to be issued before the hazard is visible.

## Decision: **Option A is the paper's contribution. Path Memory becomes a supporting component and future work.**

## Why

### 1. Evidence type — decisive

| | Option A | Option B |
|---|---|---|
| τ (utterance cost) | **measured**: 85 rendered WAVs, 2 voices × 4 rates | — |
| Command dynamics | **measured**: 25 real recording sequences, ground-truth labels | — |
| Detector churn | **measured**: real video at deployment frame rate | — |
| Scheduler effect | **measured**: replay over real sequences, n=25, mean ± std | — |
| Association quality | — | **simulated** (`association.json`: `"data": "SIMULATED"`) |
| Anticipatory lead time | — | **simulated** (`anticipation.json`) |
| Warning relevance | — | **simulated** (`relevance.json`) |
| Repeated real walks | — | **none exist** |
| Real GPS traces | — | **none exist** |
| Surveyed hazard positions | — | **none exist** |

Option B's three headline experiments all declare themselves simulated in their
own metadata. Building a paper's central claim on them would be exactly the
failure mode a reviewer looks for. Collecting the real data Option B needs —
multiple routes, repeated walks at different times, surveyed hazard ground truth,
real GNSS traces — is a field-data-collection project that cannot be done from
this repository.

### 2. Literature position

Both options sit near strong prior work (`LITERATURE.md`):

* Option B's space is **actively contested**: a 2026 paper on VQA-based urban
  event maps motivates itself with the very gap Path Memory claims, and
  crowdsourced accessibility mapping has covered persistent hazard positions
  since at least 2016.
* Option A's closest relative is **Nomadic Radio (CHI 1999 / ToCHI 2000)**,
  which already scales audio presentation across an encoding ladder. But its
  criterion is *listener interruptibility*; PathSense's is *referent validity* —
  whether the physical fact being described survives the utterance. In Nomadic
  Radio the message does not expire; here it does. That distinction is sharp,
  defensible, and — critically — **measurable**, which is what turns it into a
  paper rather than a position.

### 3. It survived being tested, and changed shape honestly

This matters more than either point above. The project's original framing was
"vision is faster than speech, therefore scheduling is needed", supported by a
single 15-second video in which only **0.7%** of utterances were valid.

Re-running the comparison over 25 real sequences **against ground-truth hazard
geometry** did not reproduce that picture: naive speak-on-change is already
**70.5% valid** at the native rate and **100%** at walking pace. The world does
not, in fact, change faster than speech can describe it.

The 0.7% figure came from scoring against *detector output*. Measuring the two
sources of change separately settles it:

| Source of command change | Rate |
|---|---|
| Ground-truth world change (25 labelled sequences, median stable run **1.2 s**) | **0.16 /s** |
| Detector at deployment frame rate (real video, 25 fps) | **5.73 /s** |
| of which A→B→A reversals completing within 80 ms | **1.73 /s** |

A guidance command cannot legitimately flip and flip back in 80 ms. So the
churn that saturates the audio channel is **perception jitter, not world
change** — roughly a 36× inflation over what the world justifies.

The contribution is therefore **stronger and more specific than the original
claim**, not weaker: it identifies the true cause, and it shows what does and
does not fix it (see the ablation: scheduling alone buys completion only by
dropping coverage to 41%; shortening τ is what actually resolves the tension).

### 4. Feasibility inside this repository

Option A's remaining work is measurement and analysis on data that already
exists. Option B's remaining work is fieldwork that does not.

## What this means for Path Memory

Path Memory is **not deleted and not disowned**. It stays in the system and in
the paper as an implemented component with a clearly-labelled simulation-only
evaluation, described as future work pending field data. The paper must not
present its numbers as real-world results, and must not claim the anticipatory
mechanism is validated.

If the field data is ever collected — repeated walks over known routes with
surveyed hazards and logged GNSS — Option B becomes a strong second paper. The
association machinery (`backend/pathmemory/`) is already built and tested; what
is missing is evidence, not code.

## The claim the paper will actually make

> Assistive audio guidance is bounded by the duration of its own utterances. We
> measure that duration for real synthesised speech and non-speech tokens,
> define an utterance as valid only if the instruction it carries remains true
> for its whole duration, and show on real road sequences that the command
> instability which saturates this channel originates in perception rather than
> in the world. We then show that τ-aware scheduling alone cannot resolve the
> resulting conflict without silencing most of the guidance, and that reducing
> utterance duration is the mechanism that does.

Every clause of that is backed by a measurement in `research/results/`.

---

# Phase J — final decision on Path Memory

**Decision: remove Path Memory from the paper's contribution entirely. Keep it
in the codebase. Allow it exactly one sentence in Future Work.**

This is stronger than the earlier "supporting component" position, and the
reason is reviewer value, not code volume.

## Why it cannot appear as a contribution

1. **All three headline experiments are simulated and say so in their own
   metadata.** `association.json`, `anticipation.json` and `relevance.json` each
   carry `"data": "SIMULATED"`. A reviewer who opens the artefacts — and for a
   paper releasing its artefacts, one will — finds this immediately.
2. **No real evidence exists to replace them.** There are no repeated real
   walks, no real GNSS traces, and no surveyed hazard positions. This is missing
   data, not missing analysis, so it cannot be fixed from this repository.
3. **The space is contested.** A 2026 paper on VQA-based urban event maps
   motivates itself with almost exactly Path Memory's premise
   (`LITERATURE.md` §6), and crowdsourced accessibility mapping has covered
   persistent hazard positions since at least 2016.

## Why even "supporting component" is the wrong call

Including a persistent-memory subsystem in the architecture diagram and the
results section invites the reviewer to evaluate it. Once they do, they find
simulated evidence attached to a contested claim, and that contaminates the
credibility of the audio measurements — which are real. The cost of including
it is not neutral; it is negative.

A contribution that is smaller and fully evidenced beats one that is larger and
partly simulated.

## What stays

* The code stays in `backend/pathmemory/` and keeps working; the running
  application is unchanged.
* One sentence in Future Work, phrased so nothing is claimed:
  > *The system also implements a persistent spatial hazard memory with
  > GNSS-aware cross-visit association; it is evaluated only in simulation here
  > and its field validation is left to future work.*
* The simulation artefacts stay in the repository, clearly labelled, so the
  work is not lost.

## What would change this decision

Field data — repeated walks over known routes with surveyed hazards and logged
GNSS (`FIELD_STUDY_DESIGN.md` collects exactly this as a by-product). With that,
Path Memory becomes a strong *second* paper. The machinery is already built and
tested; what is missing is evidence, not code.

---

# Phase F — the framing the evidence actually supports

The suggested framing was *"Robust audio guidance under perception-induced
temporal jitter."* **That framing is rejected**, for an honest reason: it
promises a new robustness *method*, and PathSense does not have one. Its two
mechanisms are both established prior art —

* temporal stability gating of warnings is patented in ADAS
  (`LITERATURE.md` §4);
* short non-speech tokens instead of speech are standard practice, including
  50 ms tones in a 2024 assistive navigation system (`LITERATURE.md` §2).

Claiming robustness novelty on top of those would be exactly the overclaim this
audit exists to prevent.

## What the evidence does support

Three things, each backed by an artefact:

**1. A measurement nobody in this literature appears to make.** How often does
the guidance command genuinely change? Computed from ground-truth hazard
geometry over 25 real sequences: **0.16 changes/s**. Computed from the detector
at deployment frame rate: **5.73 changes/s** — a **35.8x** inflation. The excess
is attributable to perception, not the world, by an argument that needs no
labels: **26 A -> B -> A reversals complete within 80 ms**, and the observed
change rate collapses monotonically as the sampling interval grows.

**2. A design rule that predicts when scheduling is free.** The governor admits
a command only after a dwell requirement `D = alpha * tau`. So a scheduler is
free only when

> **alpha * tau  <  the typical stable lifetime of a guidance command**

and otherwise it converts utterance completion into *lost guidance*. Measured
(`research/results/dwell_rule.json`, alpha = 0.75):

| encoding | tau | D | D / median stable command | outcome |
|---|---|---|---|---|
| sentence | 1631 ms | 1223 ms | **3.40** | costs coverage |
| word | 1302 ms | 976 ms | **2.71** | costs coverage |
| earcon | 167 ms | 125 ms | **0.35** | free |

Median stable command lifetime is 80 ms raw and **360 ms after stabilisation** —
the stabiliser lengthens the typical command **4.5x**, which is what moves the
inequality within reach at all.

**3. An ablation in which that rule predicts the observed behaviour.** The
2x2x2 factorial (`research/results/ablation.json`) is fully explained by it:
the governor drops coverage to 12.6% on raw sentence guidance and to 41.4% after
stabilisation, but costs nothing with a 167 ms earcon — exactly the three rows
where `D/run` is 3.40, 3.40 and 0.35.

## The contribution statement

> Speaking navigation aids are constrained not by detector speed but by the
> duration of their own utterances. We measure that duration for a deployed
> synthesiser, measure how often the guidance command genuinely changes using
> ground-truth hazard geometry, and show that the command churn saturating the
> audio channel is dominated by perception instability rather than
> environmental change (5.73/s against 0.16/s, with reversals completing in
> 80 ms). We then give the condition under which the standard remedy —
> stability-gated scheduling — is free rather than costly: the dwell
> requirement must be shorter than the typical stable lifetime of a guidance
> command. A factorial ablation confirms the prediction, including the failure
> case where scheduling reaches full utterance completion while silently
> discarding 59% of guidance events.

## Honest classification of this contribution

It is a **measurement-and-characterisation paper with a quantitative design
rule**. It is not a new algorithm, not a new architecture, and not a new
interface. Its value is that it explains *why* a widely-used remedy behaves the
way it does, and gives a number a designer can check before adopting it.

That is a real but modest contribution. It suits a systems, sensors,
measurement or applied-AI venue. It is **not** a top-tier novelty claim and must
not be presented as one.

## What changed from the earlier position

The earlier framing was "scheduling alone cannot solve it, so shorten the
utterance." The factorial shows that was too crude. The corrected finding is
that **the stabiliser does most of the work** (86 -> 28 command changes; 4.5x
longer stable commands), the **encoding makes scheduling affordable**, and the
**governor contributes the final increment only once the inequality above is
satisfied**. Stabiliser + earcon with no scheduler at all already reaches 79.3%
completion at 100% coverage.
