# LITERATURE.md — related work, and an honest novelty assessment

**Sourcing rule.** Every entry was found by literature search performed for this
audit. Titles, venues and years are as reported by those searches and by the
retrieved documents. **Each citation must be opened and verified against the
publisher's record before it enters a submitted paper.** Numbers taken from an
abstract or retrieved text are marked as such. Nothing here is invented.

**Method note.** Absence of a search hit is weak evidence of novelty. Where the
conclusion below rests on "we did not find X", it is stated that way rather
than as "X does not exist".

---

## 1. Detection for visually-impaired navigation

| Work | Year | Reported | Bearing on PathSense |
|---|---|---|---|
| **YOLO-OD**, *Obstacle Detection for Visually Impaired Navigation Assistance* (Sensors / PMC11645096) | 2024 | **AP 30.02%** on a public dataset (from abstract) | Nearest analogue; shows detection AP in this domain is routinely ~0.3 |
| **YOLO-Extreme**, obstacle detection under fog (PMC12300934) | 2025 | robustness-focused | Weather robustness; PathSense does not address it |
| **TFP-YOLO**, traffic signs + small obstacles for VI pedestrians (PMC12473299) | 2025 | 93.9% accuracy, 90.2% precision (abstract; different task/classes) | Confirms YOLOv8-family use is the default, not a contribution |

**Consequence.** A YOLOv8n pothole detector is **not a contribution**. It is the
field's standard recipe.

## 2. The closest system-level prior art

**Outdoor Navigation Assistive System Based on Robust and Real-Time
Visual–Auditory Substitution Approach**, *Sensors* 24(1):166, 2024
(PMC10781372) — retrieved and read for this audit.

| Aspect | What it does |
|---|---|
| Audio encoding | 3D spatialised sound; direction cues are **"very brief sounds (50 ms) emitted every 500 ms"**; speech reserved for semantic information at decision points |
| Rate limiting | Yes — but on **proximity** (depth threshold) for low-hazard objects; high-hazard objects continuously tracked |
| Guidance change rate | **Not measured or discussed** |
| Detector flicker / temporal jitter / false-positive churn | **Not addressed** |
| Evaluation | **One blindfolded participant**, three routes (385 m, 290 m, 232 m) |
| Latency | GPU stage times (detection 10.4 ms, global 14.2 ms); **no end-to-end sensor-to-speaker measurement** |

This single paper settles several novelty questions at once, and it is the
paper PathSense will be compared against.

## 3. Auditory display and notification scheduling

| Work | Year | Criterion it schedules on |
|---|---|---|
| **Sawhney & Schmandt, *Nomadic Radio*** (CHI 1999; ACM ToCHI 7(3), 2000) | 1999–2000 | **Listener interruptibility**: message priority, user activity, ambient conversation. Presents messages on a ladder — ambient cue → earcon → summary → full speech |
| *Auditory Icons, Earcons, Spearcons and Speech: systematic review and meta-analysis* (Auditory Perception & Cognition 6(3-4)) | 2023 | Establishes that brief non-speech alerts beat speech on latency |
| *"Less is More": Reducing Cognitive Load and Task Drift…* (arXiv 2511.00945) | 2025 | Cognitive load; continuous narration reported "exhausting and unsafe while in motion" |
| *User-Centered Insights into Assistive Navigation Technologies* (arXiv 2504.06379) | 2025 | Confirms audio is the preferred channel and continuous cues overwhelm |

## 4. Warning suppression under unstable detection — prior art in ADAS

Automotive patent literature already suppresses warnings when perception is
temporally unstable:

* *Vehicle-mounted environment recognition device* (US 9,467,687) — warnings are
  suppressed by "analyzing detection results in the chronological direction",
  sounding only when lateral position and yaw angle are stable.
* *Vehicle intersection warning system with false alarm suppression*
  (US 9,598,009; US 10,150,413).
* *False warning suppression in a collision avoidance system* (US 9,626,867).

Related human-factors work reports that overly strict detection produces large
numbers of nuisance warnings and that false warnings erode driver trust.

**This is the most damaging prior art for PathSense's framing**, and it must be
cited. Gating a warning on temporal stability of the detection is *known*.

## 5. Alert fatigue as cross-domain context

Clinical alarm literature reports **72–99% of alarms are false** and override
rates of 49–96%. PathSense's finding that ~88% of naive utterances are wasted is
the same phenomenon in a new channel — useful framing, but it means
"most alerts are spurious" is not itself a surprising claim.

## 6. Path Memory's space

| Work | Persistent across visits? | GNSS association? | Anticipatory? |
|---|---|---|---|
| *Urban Risk-Aware Navigation via VQA-Based Event Maps for Low Vision* (arXiv 2605.11782) | event maps; no cross-visit persistence found in retrieved text | not found | reactive |
| *Indoor-Guided Navigation … Crowdsourcing for Route Mapping* (Applied Sciences 12(1):523) | yes (indoor, crowdsourced) | indoor | no |
| *Position Validation in Crowdsourced Accessibility Mapping* | yes | yes | no |

The 2026 event-map paper motivates itself with almost exactly Path Memory's
premise, so the space is **actively contested**.

---

## 7. Answers to the eight novelty questions

**Q1 — What is already known?**
YOLO detectors for VI obstacle/pothole detection; short non-speech audio tokens
and spatialised cues; encoding ladders selected by user context; temporal-
stability gating of warnings (ADAS); alert fatigue from over-notification.

**Q2 — What has already been proposed?** All of the above, plus persistent
hazard/event maps for low-vision navigation.

**Q3 — What is genuinely different about PathSense?** Only the measurement and
the design constraint it implies — see Q8.

**Q4 — Is the audio-jitter characterisation novel?**
**Partly, and weakly.** The *phenomenon* — unstable detection producing spurious
warnings — is well known and already patented in ADAS (§4). What we did not find
in the assistive-navigation literature is a **quantification** of it: nobody
appears to report how often the guidance command actually changes, nor separates
that rate into environmental change and perception noise. The closest system
(§2) does not measure it at all.

**Q5 — Is the world-change vs perception-change comparison novel?**
**Plausibly yes, as a measurement**, and we found no instance of it. PathSense
measures 0.16 command changes/s from ground-truth hazard geometry against
5.73/s from the detector at deployment frame rate, and attributes the gap using
A→B→A reversals completing within 80 ms. This is the strongest single novelty
claim available — but it is a measurement, not a mechanism.

**Q6 — Is "scheduling alone cannot solve it" novel?**
**Weakly.** The underlying sensitivity/false-alarm trade-off is a standard
result in ADAS and clinical alarms. What is new is expressing it in this
domain's own units: utterance completion versus **coverage of guidance events**,
against a **measured** speech duration τ. The trade-off is old; the
quantification against τ is new.

**Q7 — Is short-form/structured guidance as the solution already known?**
**Yes — clearly known, and this must not be claimed.** Sensors 2024 (§2) already
uses 50 ms tones every 500 ms, and the earcon/spearcon literature is large and
mature. PathSense's earcon result *confirms* established practice; it does not
discover it.

**Q8 — What combination is defensible?**

> A measurement study of the audio channel in a speaking navigation aid: we
> measure the utterance duration of the deployed synthesiser, measure how often
> the guidance command genuinely changes using ground-truth hazard geometry,
> show that the command churn saturating the channel is dominated by perception
> instability rather than environmental change, and quantify the coverage cost
> of the standard stability-gating remedy against that measured duration.

**That is a measurement-and-characterisation contribution, not a new
algorithm.** It is narrow, but each clause is backed by an artefact in
`research/results/`, and none of it is claimed by the papers above.

## 8. What must NOT be claimed

* Not first YOLO pothole detector for the blind (§1).
* **Not** first/novel use of short non-speech tokens instead of speech (§2, §3) —
  this is established practice.
* Not first context-aware audio notification scheduler — Nomadic Radio, 1999.
* **Not** first to suppress warnings on temporal detection stability — ADAS
  patents predate it (§4).
* Not first persistent hazard map (§6).
* No claim that "most alerts are spurious" is a surprising finding (§5).
* No claim resting on Path Memory's simulated numbers as real-world evidence.
