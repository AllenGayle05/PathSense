# MEMORY_EVALUATION.md — does persistent hazard memory add anything?

Controlled evaluation of the memory mechanism, run against the deployed system
through its public HTTP API. Every number is produced by the scripts in
`research/experiments/` and stored in `research/results/`.

> **Scope.** Controlled indoor replay of recorded road video along scripted
> coordinate tracks. Every record is tagged `source = stationary_test`. This is
> functional evaluation of a mechanism, **not** field validation. No road was
> walked, no GNSS error was reproduced, and no blind or visually impaired
> participant was involved.

Nothing in `backend/pathmemory/` was modified to produce these results. The
eight algorithm files carry zero diffs and `best.pt` is byte-identical
(`ad678b86fcb41d15…`, 6 248 810 bytes).

### Evidence categories used throughout

| Category | Meaning |
|---|---|
| **REAL MEASUREMENT** | produced by the deployed system from inputs it was not told the answer to |
| **CONTROLLED MANIPULATION** | an input condition we deliberately created, stated as such |
| **ASSUMPTION** | a modelling choice the data cannot test |
| **IMPLEMENTATION-ONLY** | behaviour that follows from the code by construction |

---

## 1. Design

Six route instances, each replaying a different span of the same recorded video
along a different heading, plus one transient-obstacle site.

| Phase | What happens |
|---|---|
| Learning visit 1 | route walked; hazards created `provisional` |
| Real interval | **≥ `REVISIT_GAP_S` = 600 s of wall-clock time**, never shortened |
| Learning visit 2 | same route and waypoints; the deployed algorithm promotes what it chooses |
| Measurement | each confirmed hazard approached from 30 m under two conditions × two arms |

The two arms receive **byte-identical input**; only the `memory` flag differs.

* **C1 — detector misses** *(CONTROLLED MANIPULATION)*. A frame the system
  reports as `path clear` with zero detections is posted at the hazard location.
  This is the condition memory exists to cover. It is **not** a measurement of
  how often the detector misses.
* **C2 — detector fires** *(CONTROLLED MANIPULATION)*. A pothole-bearing frame.
* **Arm A** `memory=false` · **Arm B** `memory=true`.

Each approach posts six frames: a track must survive
`MIN_TRACK_LEN_FOR_MEMORY = 4` frames before the system treats it as a stable
detection. Vision is read from the **last** frame; memory from the **first**
frame that announces, because a hazard is announced once per approach and then
held by the per-hazard cooldown.

> **Method note.** An earlier version of the C1 frame list was taken from a
> cached per-frame detection dump. Three of its six frames in fact produce a
> movement instruction, so 17 of 38 "detector misses" were not misses. The list
> is now verified empirically against the running system, and the primary
> measurement is taken on the sites 30–35 field, which had a single clean
> learning pass. Sites 20–25 received an accidental repeated learning run and
> carry a denser hazard field; results there are consistent but the shorter
> announced distances reflect that density, not the mechanism.

---

## 2. Result 1 — anticipatory recovery · REAL MEASUREMENT

**n = 70 paired trials over 35 confirmed hazards, 6 route instances.**

| | C1 (detector misses) | C2 (detector fires) |
|---|---|---|
| trials | 35 | 35 |
| vision alone said `path clear` | **35** | 0 |
| of those, memory announced | **35 / 35 = 100 %**, 95 % CI **[90 %, 100 %]** | — |
| vision alone flagged a hazard | 0 | 35 |
| announced hazard distance | median **18.1 m**, IQR 14.2–23.0, range 6.1–30.0 | median 18.1 m |
| frames memory spoke on, per approach | 1.00 | 1.00 |

**In every approach where current-frame vision produced no hazard decision,
memory supplied one**, at a median 18.1 m — about 14 s at 1.3 m/s. When vision
did fire, memory added nothing it did not already have (0/35), which is the
correct null result.

The announcement occurs on exactly one frame per approach: the per-hazard
cooldown prevents re-announcing while the user walks in.

---

## 3. Result 2 — live detection suppresses memory · REAL MEASUREMENT

The paired experiment above could not test this: memory announces on frame 1
because retrieval needs only a GPS fix, while vision needs ~4 frames to confirm
a track, so the live channel was genuinely idle whenever memory spoke.

`arbitration.py` isolates the rule. The walker stands still 28 m before a
confirmed hazard. The tracker is warmed with `memory=false`, so no memory
session exists and no ledger is charged; memory is then enabled at the same
position. The arms differ **only** in what the camera sees.

| arm | live channel busy | memory relevant | memory announced | memory suppressed |
|---|---|---|---|---|
| **SUPPRESS** (pothole imagery) | 6 / 6 | 6 / 6 | **0** | **6** |
| **YIELD** (clear imagery) | 0 / 6 | 6 / 6 | **6** | 0 |

95 % CI on each proportion: **[61 %, 100 %]** (n = 6 per arm — small).

Memory was equally available in both arms. The only variable was whether the
live channel was occupied. **This is a clean dissociation of the arbitration
rule**, and it is the evidence for *"live warnings come from the camera;
anticipatory warnings come only when the channel is free."*

---

## 4. Result 3 — the two gates are independent · REAL MEASUREMENT

Promotion requires **both** `visits ≥ CONFIRM_VISITS` **and** belief ≥
`P_ACTIVE`. Two evidence densities arose at identical visit counts.

| condition | obs / hazard | hazards | visits | reached `active` |
|---|---|---|---|---|
| **sparse** (1 observation per visit) | 2.0 | 9 | 2 (all) | **1 / 9 = 11 %** |
| **dense** (6-frame dwell per waypoint) | 6.0 | 69 | 2 | **34 / 69 = 49 %** |

Every hazard satisfied the visit gate; the difference is entirely the belief
gate. **Satisfying the independent-visit requirement is necessary but not
sufficient.** The two conditions are not redundant — measured, not asserted.

---

## 5. Result 4 — what the visit gate changes · REAL MEASUREMENT + ASSUMPTION

A naive policy counting every observation as a visit, versus the deployed
visit-gated policy, on the **same recorded evidence**.

### 5a. Over the hazards used in the paired trials

| | value |
|---|---|
| hazards | 35 |
| mean positive observations per hazard | 10.69 |
| naive confirms within traversal 1 | **24 / 35 = 69 %** |
| visit-gated confirms within traversal 1 | **0 / 35** |

### 5b. Varied-stimulus replication — sites 30–35

Visit 2 posted **different frames of the same scene** at the same waypoints, so
the second visit is a genuinely different observation of the same place. This
removes the confound that the main run replays identical pixels.

| | value |
|---|---|
| hazards matched across two visits | **63** |
| mean positive observations per hazard | 8.21 (2.49 in traversal 1) |
| naive confirms within traversal 1 | **31 / 63 = 49 %**, 95 % CI [37 %, 61 %] |
| visit-gated confirms within traversal 1 | **0 / 63** |

**The same hazard record accumulated evidence from two visually different
observations**, so cross-visit association is not an artefact of replaying the
same pixels. That is a REAL MEASUREMENT.

**Remaining ASSUMPTION, stated because it matters.** That two *real* traversals
carry more independent evidence than one — different lighting, different
approach, different detector state — is a modelling assumption. Replay with
different frames is a step toward it, not a substitute for it.

---

## 6. Result 5 — the utterance consumes lead distance · REAL MEASUREMENT

The relevance layer computes `deadline = TTE − τ/1000 − reaction_margin`: the
latest moment an utterance may *start* if it is to *finish* with margin to act.
Sweeping approach distance × walking speed × output encoding against the real
database (648 queries) gives the lead distance each encoding costs.

At 1.3 m/s, reaction margin 1.5 s:

| encoding | τ (ms) | implied floor `v·(τ+margin)` | measured minimum feasible approach |
|---|---|---|---|
| earcon | 167 | 2.17 m | **3 m** |
| single word | 1302 | 3.64 m | **4 m** |
| full sentence | 1631 | 4.07 m | **5 m** |

At 1.8 m/s the sentence floor rises to 5.64 m (measured minimum 6 m).

**The warning's own duration is a first-class constraint at walking pace.** A
hazard first seen inside ~5 m cannot be announced as a complete sentence.
Memory's median announcement distance of 18.1 m sits comfortably above every
floor, which is the regime in which a full spoken sentence remains feasible.

---

## 7. Result 6 — persistence class changes the *proposition* · REAL MEASUREMENT

A `person` and a `heavy_vehicle` were carried to `visits = 2` across a real
revisit interval — the same visit count a confirmed pothole reaches.

| | observed |
|---|---|
| promoted to `active` | **yes** |
| announced from memory | **yes** (4 / 5 records) |
| text produced | `"large vehicles often here"` |
| proposition type | **place-level rate**, never object-level presence |

**This falsified a claim the project had been making.** The demonstration, the
report and the UI previously stated a transient obstacle "never becomes a route
hazard" and "can never earn an anticipatory warning". That is false.

What is true — and is what `taxonomy.py` ("remembered as a property of the
place") and `relevance.py` implement — is that the **proposition changes with
persistence class**. Checked systematically across all 11 taxonomy classes:

| persistence | classes | assertion | example |
|---|---|---|---|
| `static` (6) | pothole, debris, barrier, pole, street_furniture, vegetation | object-level presence | `"known pothole ahead"` |
| `recurrent` (5) | person, animal, cycle, vehicle, heavy_vehicle | place-level rate | `"large vehicles often here"` |

Memory never asserts that a moving object is present at a location it cannot
see. It states that the place has a history. All affected documents, the UI, the
presenter and both recorded videos were corrected.

---

## 8. What these results do and do not support

**SUPPORTED**

* Memory supplies a hazard decision in approaches where current-frame vision
  produces none: 35/35, 95 % CI [90 %, 100 %], median 18.1 m lead.
* Live detection suppresses the memory channel when it is busy, and yields when
  idle: 6/6 and 6/6, with memory equally available in both arms.
* The visit gate and the belief gate are independently necessary.
* Visit gating changes confirmation outcomes substantially versus naive
  per-observation counting (49–57 % → 0 % within one traversal).
* Cross-visit association survives a change of stimulus (63 hazards).
* Output encoding duration measurably bounds which hazards are announceable.
* Persistence class determines the type of proposition asserted, across all 11
  classes.

**NOT SUPPORTED**

* Any field result. Coordinates are scripted; GNSS error is not reproduced, so
  the association and alignment layers remain implemented but unvalidated.
* That two real traversals carry independent evidence (ASSUMPTION).
* Any statement about usefulness to blind or visually impaired people.
* Any improvement in detector recall. `best.pt` is unchanged and its cross-road
  generalisation remains unmeasured (`MODEL_EXPERIMENTS.md` §2).
* Any safety claim.

---

## 9. Reproducing

```
python research/experiments/memory_benefit.py --learn 1 --varied
#   wait > 600 s
python research/experiments/memory_benefit.py --learn 2 --varied
python research/experiments/memory_benefit.py --measure --varied
python research/experiments/memory_benefit.py --analyse
python research/experiments/arbitration.py
python research/experiments/announcement_deadline.py
python research/experiments/memory_stats.py
```

Outputs: `memory_benefit_trials.json`, `memory_benefit.json`,
`memory_sparse_evidence.json`, `arbitration.json`,
`announcement_deadline.json`, `memory_stats.json`.
