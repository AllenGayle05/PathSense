# PathSense → IEEE-Level Submission: Improvement Plan

> ## STATUS — updated 2026-09-04 (second pass)
>
> **Phase C is complete and in the repo. Phase A is partly complete. Phases B and D
> remain blocked on you.** See `paper/CHECKLIST.md` for what to do next.
>
> | | Item | State |
> |---|---|---|
> | A1–A3 | Dataset provenance, training hardware | **BLOCKED — local search exhausted, see `paper_inputs.md` §H.17; the run was performed off this machine** |
> | A4 | Read refs [1]–[9] | **Needs you** |
> | A5 | Verify author lists [10]–[14] | **DONE** — 4 verified, 1 unverifiable and deleted |
> | A6 | Email, co-authors, venue | **Needs you** |
> | B1–B4 | Retrain, seeds, baseline | **BLOCKED on A1** |
> | C1 | Adaptive speech governor | **DONE** — `backend/utils/governor.py`, swept over α |
> | C2 | Output-encoding ablation | **DONE** — `backend/utils/encodings.py`, 3 encodings |
> | C3 | Proximity-weighted guidance | **DONE** — `backend/utils/urgency.py`, λ and floor swept |
> | C4 | τ as a distribution | **DONE** — 85 measurements, 2 voices × 4 rates |
> | C5 | Multi-clip generalisation | **Needs source clips from you** — a within-clip 5-segment spread was done instead and is labelled as such, not as an interval |
> | D1–D3 | User study | **Needs you** — the binding limitation |
> | E | Paper rewrite | **DONE** — 8 pages, `_verify.py` 45/45 |
> | F1 | Capture-rate sweep | **DONE** — the "faster detector is worse" claim is now measured, not asserted |
> | F2 | τ-condition robustness | **DONE** — 8 voice/rate conditions; proposed config is invariant |
> | F3 | Within-clip variance | **DONE** — 5 segments, with an explicit boundary-effect warning |
>
> **Headline outcome:** the deployed system delivers **2.6 %** valid utterances. The
> governor + earcon combination reaches **72.2 %** while announcing *more* commands
> *sooner*, or **94.1 %** if ~1 s of onset latency is acceptable.
>
> **One plan assumption turned out wrong.** C3 was expected to calm the command stream.
> It does not — it improves *what* is said (uninformative output 40.8 % → 21.6 %) but
> slightly worsens run length and switch rate. That negative result is reported as such
> in Section V-E, and it is what motivates the governor being a separate mechanism
> rather than a better guidance rule.
>
> **Two results added in the second pass that were not in the original plan.** The
> capture-rate sweep turns the paper's most counterintuitive claim into a measurement:
> the deployed system's validity *rises* from 0.0 % to 20.0 % as the capture period is
> slowed from 55 ms to 880 ms, while the proposed configuration moves the other way and
> saturates at 100 % by 220 ms. And the τ-condition sweep shows the proposed design
> scores 72.2 % at **every** one of the eight voice/rate conditions, because an earcon's
> duration does not depend on a synthesiser setting — which retires the "your constant is
> SAPI5-specific" objection rather than merely conceding it.

**Status of the original plan text below:** written before implementation; retained as
the record of what was proposed.
**Ground rule carried over from `paper_inputs.md`:** every number that ends up in the
paper must come from a real artifact in this repo or a real measurement run on this
machine. Nothing is invented, rounded from memory, or filled in to make a table look
complete. Where a task needs something only you have (the training dataset, human
participants), the plan says so instead of guessing.

---

## 0. Where this starts from

The current draft (`PathSense_IEEE_Paper.docx`) is a measurement study, not a systems
paper: *"we built a standard detector pipeline, then found the bottleneck is speech,
not vision."* That framing is sound and the numbers behind it are real. What's missing
for an IEEE-level submission is (a) the reproducibility gaps that get a paper desk-
rejected, and (b) a contribution beyond diagnosis — right now the paper ends by
*proposing* a fix in the Conclusion instead of building and measuring one.

This plan closes both, in five phases. Phases A, C and E are things I can execute
directly against this codebase. Phases B and D each contain one item that depends on
something outside the repo (a dataset, a set of participants) — those are called out
explicitly so we don't quietly fabricate around them.

---

## Phase A — Close the reproducibility gaps (blocking, do first)

These are the items that get a paper desk-rejected regardless of how good the results
are. Nothing else in this plan matters if Section IV isn't reproducible.

| # | Task | What it needs | Who |
|---|---|---|---|
| A1 | Recover `data.yaml` / dataset provenance | You: locate wherever the 50-epoch run was trained (Colab, Kaggle, local disk) and pull the dataset name, source URL, licence, image/instance counts, split ratio | **You** |
| A2 | If A1 truly can't be recovered, re-derive it | Fall back: re-download the dataset you believe was used, from the URL you remember, and cite that as the source — stated as such, not disguised as certain | **You**, I can help search/verify once you have a candidate |
| A3 | Record training hardware | `train_args['device']` is `None` in the checkpoint. If you remember the machine (local GPU / Colab T4 / CPU), state it; otherwise mark it permanently unknown rather than guessing | **You** |
| A4 | Verify references [1]–[9] | Open each one, confirm you've read it | **You** |
| A5 | Complete author lists for [10]–[14] | Pull exact author lists from publisher pages, or delete the reference + citing sentence if unconfirmable | I can fetch and verify via WebFetch/WebSearch, you make the keep/delete call |
| A6 | Fill title-block placeholders | Your email, any co-authors/supervisor, target venue name + kit URL | **You** |

**Estimate:** 2–4 hours of your time (A1 is the long pole — depends how far back the
training run was). I can do A5 in parallel once you say go.

---

## Phase B — Model enhancement

| # | Task | Detail | Blocker? |
|---|---|---|---|
| B1 | Retrain past convergence | mAP@0.5 was still rising (+0.048 over the last 10 epochs) when training stopped at 50. Re-run with `patience` raised (or removed) and enough epochs that the curve visibly plateaus. Needs the dataset from A1. | **Needs A1 done first** |
| B2 | Multi-seed training | 3 total seeds (0, 1, 2), report mean ± std on mAP@0.5 / mAP@0.5:0.95. Turns "one run, no significance test" into an actual statistical claim. | Needs A1 |
| B3 | One baseline comparison | Train YOLOv8s (same data, same schedule) as a second point of reference — not to "win," just so Section V has *a* comparison instead of none. | Needs A1 |
| B4 | Re-run the full measurement suite on the new checkpoint | `_bench.py`, `_bench2.py`, `_sweep.py`, `_repeat.py`, `_ablation.py` all read from `best.pt` — once B1–B3 land, every downstream number in Section V changes and must be regenerated, not hand-edited. | I can run this once a new checkpoint exists |

**Why this is gated on you:** I don't have the dataset, and I'm not going to invent
image counts or a `data.yaml` to unblock B1–B3 — that's exactly the fabrication this
paper's provenance file was built to prevent. The moment A1 lands, B1–B4 are same-day
work.

**If A1 genuinely can't be recovered:** the fallback is to state the model as-is
(unconverged, single seed, no baseline) as an explicit, honest limitation — which the
current draft already does — and put the novelty weight entirely on Phase C, which
doesn't touch the detector at all. That's a legitimate paper; it's just a narrower one.

---

## Phase C — Novelty additions (this is what actually moves the needle)

The current draft's strongest move is realizing the detector isn't the bottleneck. Its
weakest move is stopping there. Section V-F and the Conclusion both *propose* a fix
(shorter tokens, adaptive throttling) without building it. Phase C builds it. This is
where a "we measured a problem" paper becomes a "we measured a problem, built a
general solution, and validated it" paper — the difference that gets past a program
committee.

### C1. Adaptive Speech-Rate Governor (flagship contribution)

Right now the stabiliser (Algorithm 2) is a fixed-parameter heuristic (900 ms hold, 7
misses) tuned by hand. The paper's own formalism in III-A already defines what "valid"
means: a speech event is valid iff the command doesn't change for the full duration
τ_u of the utterance. Nothing currently *enforces* that definition — it's used only to
diagnose failure after the fact.

**Build:** a governor that measures its own utterance duration at runtime (Web Speech
API `onstart`/`onend`, or the WAV-write timestamps already logged server-side), keeps
a running estimate of τ, and rate-limits emission to keep expected command lifetime
≥ measured τ — instead of hand-tuned constants. Concretely: hold duration becomes
`max(900ms, k · τ_estimate)` instead of a fixed 900. This is a closed-loop controller,
not a bigger lookup table, and it's the direct, buildable version of what Section V-F
currently only argues for in prose.

**Measure:** re-run the exact ablation methodology already in `_ablation.py` against
the governor instead of the fixed stabiliser, on the same evaluation clip(s), and
report completion rate against Table III's existing 0.7% → 7.7% baseline.

**Effort:** ~1 day (governor logic + wiring into `LiveWebcam.jsx` and/or
`backend/utils/audio.py`, re-run of `_ablation.py`-equivalent script, one new figure).
**Blocker:** none — fully buildable against current code and current evaluation clip.

### C2. Output-encoding ablation (turns "future work" into a result)

The Conclusion currently promises this as the next thing to do. Doing it now, instead
of promising it, is the single highest-value use of a weekend on this paper.

**Build:** three alternative encodings for the same guidance commands —
(a) current full sentence, (b) single word (`"left"`, `"right"`, `"stop"`, `"clear"`),
(c) short non-speech tone (distinct pitch/pattern per command, ≤150 ms, generated with
a simple tone synthesiser — no new dependency needed).

**Measure:** τ for each encoding (same WAV-duration methodology as H.8), then replay
the *same* measured command stream from `guidance_sequence.csv` through the *same*
ablation methodology, reporting completion rate per encoding. This directly answers
the question the current draft raises and doesn't answer: does shortening the token
actually close the gap, and by how much?

**Effort:** ~1 day. **Blocker:** none.

### C3. Depth-proxy urgency (fixes Limitation #10 cheaply)

Limitation #10 states guidance uses horizontal position only, so a distant and an
imminent pothole produce the same command. Full depth estimation is out of scope, but
bounding-box height/area is a standard cheap monocular proxy for "how close is this,"
already available for free from every detection the model already produces.

**Build:** extend Algorithm 1 to weight target selection by box area (bigger box =
closer = higher priority) instead of only "closest to frame centre," and suppress or
demote small/distant detections in the governor's urgency signal — meaning C1's rate
limiting can let *urgent* commands through faster than routine ones.

**Measure:** re-run the guidance-distribution analysis (H.6/H.7) with and without the
urgency weighting on the same clip(s); report whether it shifts weight away from the
low-value `pothole detected` centre-frame command (currently 40.8% of output — the
draft itself flags this as the least useful command being the most frequent).

**Effort:** ~0.5 day. **Blocker:** none. **Note:** this is a proxy, not real depth —
the paper must say so plainly, not imply monocular depth estimation.

### C4. τ as a distribution, not a constant

Limitation #7 already concedes the 1600 ms figure is specific to Windows SAPI5 at 150
wpm. 16 WAV files over 6.18 s is the entire current evidence base for that number.

**Build:** a script that synthesizes each of the 5 guidance commands × N repeats ×
{120, 150, 180 wpm} (and Web Speech API voices if available, as a second engine),
decodes each WAV, and reports τ as a distribution/range per condition — same method
already used for H.8, just parameterized instead of run once.

**Effort:** ~0.5 day (mostly scripting, reusing the decode logic already in
`_tts.py`/forensics script). **Blocker:** none — runs entirely on this machine.

### C5. Multi-clip generalization

Everything in H.5–H.9 comes from one 15 s clip — the draft says so and refuses to
generalize from it. Running the same measurement pipeline (`_bench.py`, `_bench2.py`,
`_ablation.py`) over 5–8 additional clips (different scenes/lighting, sourced by you
or captured fresh) turns single-clip numbers into a reported range and would explain
the current unexplained `move left` (3.7%) vs `move right` (16.3%) asymmetry as either
a property of this one clip or a real effect.

**Effort:** ~0.5 day of my time once clips exist. **Blocker:** needs source video —
either footage you provide, or freshly captured (a phone/laptop walking clip is enough
for the runtime-timing measurements this paper makes; it does not need to be
labeled/ground-truthed, since the paper already reports yield, not accuracy).

---

## Phase D — Human evaluation

The paper's biggest structural weakness for a *competitive* venue (ASSETS, CHI,
similar) is that every claim is about timing, not about what a person actually
experiences. Limitation #5 already says this outright.

| # | Task | Detail | Blocker? |
|---|---|---|---|
| D1 | Pilot study design | 6–10 sighted, blindfolded participants (workshop/mid-tier bar) comparing full-sentence vs. word vs. tone output (from C2) on response time and comprehension accuracy to a randomized hazard sequence. I can draft the protocol, consent script, and task sheet. | I can draft; **you run it** |
| D2 | Run sessions | Actual data collection | **You** (or a lab/course TA) — I cannot recruit or run human subjects |
| D3 | Analysis | Once D2 produces real response-time/accuracy data, I can analyze and write it up | Needs D2 |

**Be direct about this one:** without D1–D3, this paper caps out at a workshop or a
mid-tier regional IEEE conference, which is a legitimate and reachable target on
Phases A–C alone. With D1–D3, it becomes competitive for ASSETS/CHI-adjacent venues.
That's a real scope decision — a pilot with even 6 participants is a few days of your
time (or a class assignment), not a formal study. I'd suggest treating it as optional
Phase D, attempted only if Phases A–C land with time to spare before your deadline.

---

## Phase E — Paper rewrite

Once B/C produce new numbers, the draft needs a real rewrite, not a find-and-replace:

1. Regenerate `paper_inputs.md` provenance table against every new/changed number
   (same 25/25 automated-match discipline the current version was built with).
2. Rewrite Abstract, Introduction, and Section V-F Discussion to lead with the
   governor (C1) and the encoding ablation (C2) as the contribution, with the
   original mismatch measurement as the motivating evidence rather than the whole
   paper.
3. New Section: "Closing the Loop" or similar, covering C1–C3, with its own algorithm
   box, table, and figure, in the same style as the existing Algorithm 1/2.
4. Rewrite Limitations to drop whichever items C1–C4 actually resolve, and be equally
   blunt about what's still open (dataset provenance if A1 fails, no human study if
   Phase D is skipped).
5. Re-verify every number against source data one more time before rebuild.
6. `python paper/build_paper.py` → `python paper/_topdf.py`, check page count against
   the venue's limit (adding a whole new section will very likely push past 6 pages —
   budget for cutting Related Work or the resolution sweep to make room).

**Effort:** ~1 day once B/C are done.

---

## Sequencing & effort summary

```
A (repro gaps)      ── 2–4h, you        ── BLOCKING, do first
  │
  ├── B (model)      ── needs A1 ── 1–2 days once dataset recovered
  │
  └── C (novelty)     ── no blockers ── ~3 days total, can start immediately,
        C1 governor        1 day        can run in parallel with A/B
        C2 encoding        1 day
        C3 depth proxy     0.5 day
        C4 τ distribution  0.5 day
        C5 multi-clip      0.5 day + your source clips

D (human eval)      ── optional, days-to-weeks, you ── only if time allows

E (rewrite)         ── needs B and/or C landed ── ~1 day
```

**Recommended path if you want to start now:** Phase C doesn't need anything from you
except a go-ahead — I can implement C1, C2, C4 immediately against the existing
codebase and evaluation clip, and re-run every measurement script the same way the
current draft's numbers were produced (no shortcuts, same provenance discipline). In
parallel, you chase A1 (dataset recovery), which unlocks Phase B. C5 needs a few clips
from you whenever convenient. Phase E happens last, after we see what actually lands.

**What this plan does *not* do:** invent a dataset, invent training hardware, invent
authors, or invent user-study data. Every item above either runs on data already in
this repo, produces new data on this machine, or explicitly waits on you.

---

## Immediate next step

Tell me which of these to start on first:
1. Phase C (C1 governor + C2 encoding ablation) — buildable right now, highest
   novelty-per-hour, no blockers.
2. Phase A5 (verify/complete references [10]–[14]) — I can run this in the
   background via web search while you work on A1.
3. Both in parallel.
