# Before you submit — PathSense IEEE paper

The draft is **8 pages, ~6,944 words**, and every headline number in it is checked
against its source artifact automatically: `python paper/_verify.py` → **45/45 pass**.
What is left is the part only you can do.

---

## 0. Page limit — read this first

The draft is **8 pages**. `paper_inputs.md` still records a 6-page target, but the
target venue is unset, so nobody has confirmed what the real limit is. Many IEEE
conference tracks allow 6 + 2 over-length pages, or 8 outright; some do not.

**Once you know the venue, if you need to reach 6 pages, cut in this order.** Each cut
is listed with what it costs you:

1. **Section III-E + V-E (proximity weighting), and Table IV.** ≈0.8 page. This is the
   weakest of the three contributions — it improves *what* the system says but not the
   delivery rate, which is the paper's actual subject. The remaining argument
   (governor + earcon) survives intact.
2. **The τ rate/voice breakdown**, keeping only the three-encoding summary. ≈0.3 page.
   Costs you the "measured across two voices and four rates" robustness claim.
3. **Table II** (per-stage latency), keeping the prose summary. ≈0.3 page.

Do **not** cut Section V-F, Table V, or Figs. 2–3. That is the contribution.

---

## 1. Fill the remaining `[[NEEDS INPUT]]` markers

| Where | What it needs |
|---|---|
| Title block, p.1 | Your email; co-author and supervisor names + affiliations |
| Section IV | **Dataset name, source, licence, image counts, train/val split.** Still the big one. |
| Section IV | Whether `sample_video.mp4` is held out from training or was seen |
| `paper_inputs.md` §D | Training hardware — `train_args['device']` is `None` in the checkpoint |

The dataset gap is the one a reviewer will catch, and **the local search is now
exhausted** — see `paper_inputs.md` §H.17. `best.pt` records only the bare filename
`data.yaml` with no path; `runs/detect/`, `results.csv`, `args.yaml`, any `*pothole*`
folder and any training notebook are all absent from this machine; and the checkpoint's
`git` block is entirely null. The 50-epoch run was **performed elsewhere**.

So do not search this laptop again. Go to the account you trained on — Colab, Kaggle, or
another machine — and retrieve `data.yaml` plus the image counts and split. That single
file unblocks Phase B (retraining, seeds, baseline) in its entirety.

## 2. References — done, but read them

All 13 references now carry **verified author lists**, checked against the publisher
page on 2026-09-04. No `[[VERIFY AUTHORS]]` markers remain.

One reference was **deleted**: the former [11] (IEEE Xplore document 9342942, *In-door
Obstacle Detection and Avoidance System for Visually Impaired People*). No author list
was obtainable from any source, so the reference and the clause citing it were removed
rather than guessed at. If you can access it through your institution and want it back,
add it to `REFS` in `build_paper.py` and restore the clause in Related Work B.

Note also that reference [13] (Kumari & Hammady) is **2026**, not 2025 as previously
recorded.

**You must still open each one and confirm you have read it.** A verified author list is
not the same as having read the paper.

## 3. Rewrite three sections in your own words

Still the highest-value thing you can do for originality:

- **Section I, Introduction**
- **Section V-G, Discussion**
- **Section VI, Limitations**

Read what is there, close the file, write your own version. The numbers stay; the
sentences should become yours.

## 4. Edit the Acknowledgment

It still opens with `[[EDIT THIS BEFORE SUBMISSION]]`. IEEE requires AI-generated
content be disclosed, naming the system, the sections, and the level of use. Adjust it
to match what you actually did, and check your venue's author kit — some tracks add
rules on top of IEEE's.

## 5. Format against the venue's own template

Built to IEEEtran conference geometry (letter, two columns, 10 pt Times, 0.625 in side
margins). Check the venue kit for A4 vs letter, page numbers, and the copyright block.

## 6. Read it aloud once

Every sentence you stumble over is one a reviewer will stumble over.

---

## What the paper claims, and what backs it

| Claim | Evidence |
|---|---|
| Detector runs 30.3–48.8 ms/frame, CPU only | 4 independent passes, 375 frames each |
| Guidance command lifetime 172.4 ms mean | Run-length analysis over 375 frames |
| One delivered alert occupies 1631 ms | 80 rendered WAVs, 2 voices × 4 rates, decoded |
| …confirmed to 2.0 % | 16 real WAVs the system wrote on 2026-02-19 → 1599.9 ms |
| SAPI5 pads 891 ms onto every utterance | Same sweep, silence-trimmed at −40 dBFS |
| Earcon costs 167 ms | Synthesised by `backend/utils/encodings.py`, decoded |
| Deployed system delivers 2.6 % valid utterances | Replay at the real 110 ms cadence |
| Earcon + governor reaches 72.2 % valid | Same replay, dominating on latency and coverage |
| …or 94.1 % at α = 0.75 | Same replay, costing 1065 ms onset latency |
| Proximity weighting: 40.8 % → 21.6 % uninformative | λ and floor both swept |
| Predicted 2.60/s vs logged 2.59/s | Two independent measurements |
| Faster capture makes the deployed system *worse* | Capture sweep, 55–880 ms, now measured not asserted |
| Proposed config is invariant to voice and rate | All 8 speech conditions give 72.2 % |
| Deployed config never exceeds 5.1 % on any of the 8 | Same sweep |

## What the paper deliberately does not claim

- **No user study**, so no claim about comprehension, trust, safety or preference.
  Validity is a *timing* property only. The earcon result is the most exposed to this.
- No accuracy figure from the evaluation clip — no ground truth, so detections are
  *yield* only.
- No baseline detector comparison — nothing was run against YOLOv5, YOLOv8s or
  Faster R-CNN.
- No significance test — one training run, one seed.
- **No depth claim.** The proximity score is an ordinal cue from box geometry.
- The scheduler results are **replays**, not live trials. Stated in Section IV.

If a reviewer asks for any of these, the honest answer is that they were not run.

---

## Reproducing everything

Order matters: `_detections.py` and `_tau.py` produce inputs the rest consume.

```
python paper/data/_bench.py        # latency, detections, command distribution
python paper/data/_bench2.py       # command run-length stability
python paper/data/_sweep.py        # 320/416/512/640 resolution sweep
python paper/data/_repeat.py       # run-to-run variance at 640
python paper/data/_ablation.py     # deployed stabiliser stages

python paper/data/_detections.py   # cache one perception pass (all replays use it)
python paper/data/_tau.py          # tau across encodings, voices, rates  (~2 min)
python paper/data/_wavcheck.py     # re-measure the 16 live WAVs
python paper/data/_urgency.py      # proximity-weighted guidance + sweeps
python paper/data/_governor.py     # scheduler comparison — the main result
python paper/data/_summary.py      # collect headline numbers
python paper/data/_robustness.py   # capture-rate, tau-condition, within-clip checks

python paper/data/_figs.py         # figs 2-4 of the old draft (now unused)
python paper/data/_fig1.py         # architecture diagram
python paper/data/_figs2.py        # Figs. 2 and 3 of the current draft

python paper/build_paper.py        # rebuild the .docx
python paper/_verify.py            # 45 claims vs their source artifacts
python paper/_topdf.py             # render the .pdf, report page count
```

`_tau.py` renders each (voice, rate) configuration in its own subprocess, because
pyttsx3's SAPI5 driver does not survive repeated `init()`/`runAndWait()` cycles in one
process. That is why the old `_tts.py` appeared to hang.

`_figs.py` still produces `fig2_convergence.png`, `fig3_latency.png` and
`fig4_timescale.png`, which the current draft no longer places. They were cut for space,
not because they are wrong; restore them if you move to a venue with more room.
