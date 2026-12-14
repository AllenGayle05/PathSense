# FIELD_STUDY_DESIGN.md — the smallest evaluation that would materially help

**Status: DESIGNED, NOT EXECUTED.** No field data has been collected, no
participants have been recruited, and no results from this design exist. Nothing
in this document may be cited as a result. It is a protocol.

---

## Why this is worth doing, and why it is small

The absence of any human-facing evaluation is the second-largest weakness in the
project (`REVIEWER_ATTACK.md` R9). It is worth knowing what the bar actually is
in this literature before over-engineering a study.

The closest comparable system — *Outdoor Navigation Assistive System…*, Sensors
24(1):166, 2024 — was evaluated with **one blindfolded participant over three
routes** (385 m, 290 m, 232 m). That is the published standard in this venue
class. A modest, carefully-instrumented field evaluation is therefore both
sufficient and achievable, and does not require a full IRB-scale user study.

## Safety constraints — these are hard limits

* **No blind or visually-impaired participants.** A system with recall ≈ 0.43 on
  its own training domain must not be used as a mobility aid by someone who
  depends on it.
* **No blindfolded walking near traffic, kerbs, steps, water or cyclists.**
* Every blindfolded trial has a **sighted spotter within arm's reach** with
  authority to stop the trial.
* Routes are **closed pedestrian areas** surveyed in advance.
* The white cane or normal mobility aid is **used throughout**; PathSense audio
  is supplementary and never the sole information source.
* Participants may stop at any time; no time pressure, no task incentive.

## What the study actually compares

The research claim is about the **audio channel**, not the detector, so the
conditions differ only in the guidance-to-speech path. The detector, thresholds
and camera are identical in every condition — this is what makes it an ablation
rather than a demo.

| Condition | Guidance path |
|---|---|
| **A. Baseline** | raw detector → speak on every command change (the naive policy) |
| **B. Deployed** | + stabiliser, fixed 900 ms hold (what PathSense ships today) |
| **C. Scheduled** | + τ-aware governor at α = 0.75, full sentences |
| **D. Proposed** | + governor + short-token (earcon) encoding |

Conditions are **counterbalanced** (Latin square) across participants and routes
so ordering and route difficulty do not confound the comparison.

## Participants and scale

* **5–8 sighted participants**, blindfolded, each walking **3 routes × 4
  conditions = 12 trials**, ~10 minutes each.
* Total ≈ 60–96 trials. One or two sessions of ~2.5 h per participant.
* This is a **pilot**, and must be reported as one. With n≈6 it supports
  descriptive statistics and within-subject comparison, **not** a claim of
  population-level significance.

## Route and hazard ground truth

* 3 closed pedestrian routes, 200–400 m each.
* Hazards are **surveyed in advance**: each real pothole or surface defect is
  measured and its position logged, so misses and false alarms can be scored
  against truth rather than against the detector's own output — the same
  discipline used in `command_churn.py`.
* Where genuine potholes are scarce, use **safe physical proxies** (taped
  outlines, shallow foam discs) that are visually pothole-like but present no
  trip hazard. This must be disclosed as a limitation: proxies are not potholes.

## Measures — all objective, none requiring self-report

Primary (these test the paper's claim directly):

| Measure | Definition |
|---|---|
| **Utterance completion rate** | fraction of audio events that finish before the next begins |
| **Valid-at-completion rate** | fraction whose instruction still matches surveyed hazard state when it ends |
| **Hazard coverage** | fraction of surveyed hazards announced before the participant reached them |
| **Warning lead time** | seconds between announcement onset and arrival at the hazard |
| **Spurious announcements** | announcements with no surveyed hazard in the corridor |
| **Interruptions per minute** | audio events cut off by a later one |

Secondary:

* time to complete route; number of spotter interventions; number of unplanned
  stops; contacts with a surveyed hazard (scored from the spotter's log and the
  recorded video, not from the system).

Subjective (optional, clearly secondary): NASA-TLX workload and a short
preference ranking. Reported as pilot description only.

## Instrumentation

* Chest-mounted phone camera, the actual deployment posture — this also yields
  the **pedestrian-height footage the project currently lacks**, which is the
  single most valuable by-product of running this study.
* Every trial logs: frames, detections, guidance commands, audio events with
  onset/offset timestamps, and a GNSS trace.
* Video is retained so hazard encounters can be scored offline by a rater blind
  to condition.

## Analysis plan, fixed in advance

* Within-subject comparison across the four conditions; report mean ± SD per
  condition and per-participant paired differences.
* **Pre-registered primary comparison: D vs B** (proposed vs currently
  deployed).
* Report effect sizes and per-participant data points, not only aggregates.
* **No significance claim unless n and variance actually support it**; with
  n≈6 the honest reporting is descriptive with paired differences shown
  individually.

## What this study would and would not settle

**Would settle:** whether the measured audio-channel effects survive contact
with a moving human and a real camera; whether short-token guidance is
actionable at walking speed; whether the coverage cost of scheduling that we
measured offline is perceptible in practice.

**Would not settle:** anything about blind users specifically (they are excluded
on safety grounds), long-term learning effects, or performance in traffic. Those
remain limitations regardless.

## Cheaper fallback if no participants can be recruited

A **single-operator instrumented walk** — one person, chest camera, the same
surveyed routes and the same four conditions, repeated 3× per condition. This
yields no human-performance measures, but it does yield real pedestrian-height
footage with surveyed hazard ground truth, which would let every existing
offline experiment be re-run in the correct domain. That alone would remove the
dashcam-domain objection from the detector analysis.

**Ranked by value per unit of effort, the fallback walk is the single highest-
value piece of missing work in this project** — it is cheap, safe, needs no
recruitment, and it attacks the largest standing weakness (domain mismatch)
rather than the second-largest (no user study).
