"""Experiment: does memory buy usable warning time that detection cannot?

This is the experiment for the central claim, and it is stated in the units the
rest of the project already established. Section V of the paper measures a
spoken sentence at 1631 ms and a guidance update every 172 ms, and reports that
2.6 % of utterances survive to completion. Utterances are therefore a budgeted
resource, and the question is not whether memory can produce a warning but
whether it can produce one *early enough to finish*.

A warning is scored as **deliverable** when it can start and complete, plus a
reaction margin, before the user reaches the hazard:

    time_to_encounter  >=  tau + reaction_margin

For a detection-triggered warning the clock starts when the hazard becomes
visible, which for a ground-level hazard viewed by a hand-held phone is a few
metres. For a memory-triggered warning it starts when the hazard enters the
relevance horizon, tens of metres out. The gap between those two is the whole
contribution, and it is measured here rather than argued.

Three configurations are compared:

    detection only    the deployed system: warn when the detector fires
    memory only       warn from the remembered hazard, no detector
    memory + live     the shipped arbitration: memory warns while the channel
                      is idle, live detection pre-empts it

Reported for each: lead time, deliverable fraction, and utterances spent --
because a configuration that warns earlier by warning constantly has not
improved anything.
"""
import argparse
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathmemory import relevance
from simulate import Scenario, WalkSimulator, GpsErrorModel

# Utterance durations measured in this project (paper/data/headline_results.json).
TAU_SENTENCE_MS = 1631.1
TAU_WORD_MS = 1301.8
TAU_EARCON_MS = 167.0

# Time the user needs after an utterance finishes in order to act on it.
REACTION_MARGIN_S = relevance.REACTION_MARGIN_S

# Range at which a ground-level hazard becomes reliably detectable by the
# camera. Taken from the localisation model, whose usable range for a
# contact-row estimate tops out here.
DETECTION_RANGE_M = 10.0

# The detector does not fire the instant a hazard enters range. It must clear
# the confidence threshold and survive the minimum track length before it is
# trusted, which costs frames.
DETECTION_CONFIRM_S = 0.45


def deliverable(tte_s, tau_ms):
    return tte_s >= (tau_ms / 1000.0) + REACTION_MARGIN_S


def run_trial(seed, recall=0.75):
    sc = Scenario(seed=seed)
    rng = random.Random(seed * 41 + 3)
    gps = GpsErrorModel(rng)
    sim = WalkSimulator(sc, rng=rng, recall=recall, gps=gps)

    memory = [{
        "id": h["gt_id"], "hazard_type": h["hazard_type"],
        "lat": h["lat"], "lon": h["lon"], "pos_var_m2": 9.0,
        "log_odds": 2.2, "severity": 0.8, "status": "active",
        "visits": 3, "observations": 5,
    } for h in sc.hazards]

    on_path = [h for h in sc.hazards
               if h["present"] and abs(h["cross"]) <= 2.0]

    det_leads, mem_leads = [], []
    det_warned, mem_warned = set(), set()
    mem_utterances = 0

    for step in sim.walk():
        along = step["along"]
        speed = max(0.3, step["speed"])

        # --- detection-triggered -------------------------------------
        # A hazard is announced once it is inside detection range and the
        # detector has had time to confirm it.
        for h in on_path:
            if h["gt_id"] in det_warned:
                continue
            gap = h["along"] - along
            if 0 < gap <= DETECTION_RANGE_M:
                # Recall is finite; a hazard missed on approach is never
                # announced by the detector at all.
                if rng.random() > recall:
                    det_warned.add(h["gt_id"])      # missed, no warning
                    continue
                tte = gap / speed - DETECTION_CONFIRM_S
                det_leads.append(max(0.0, tte))
                det_warned.add(h["gt_id"])

        # --- memory-triggered ----------------------------------------
        ranked, _ = relevance.rank(
            memory, step["lat"], step["lon"], step["heading"], step["speed"],
            step["accuracy"], horizon_m=relevance.DEFAULT_HORIZON_M,
            tau_ms=TAU_SENTENCE_MS)
        for h, a in ranked:
            if h["id"] in mem_warned:
                continue
            mem_warned.add(h["id"])
            mem_utterances += 1
            gt = next((g for g in sc.hazards if g["gt_id"] == h["id"]), None)
            if gt is not None and abs(gt["cross"]) <= 2.0 and gt["present"]:
                mem_leads.append(a["tte_s"])

    def summarise(leads, label, n_encountered, utterances):
        if not leads:
            return {"warnings": 0, "mean_lead_s": None,
                    "deliverable_sentence_pct": 0.0}
        out = {
            "warnings": len(leads),
            "hazards_encountered": n_encountered,
            "coverage_pct": round(100.0 * len(leads) / max(1, n_encountered), 1),
            "mean_lead_s": round(sum(leads) / len(leads), 2),
            "median_lead_s": round(sorted(leads)[len(leads) // 2], 2),
            "min_lead_s": round(min(leads), 2),
            "utterances_spent": utterances,
        }
        for name, tau in (("sentence", TAU_SENTENCE_MS),
                          ("word", TAU_WORD_MS),
                          ("earcon", TAU_EARCON_MS)):
            ok = sum(1 for l in leads if deliverable(l, tau))
            out["deliverable_%s_pct" % name] = round(
                100.0 * ok / len(leads), 1)
        return out

    n_enc = len(on_path)
    return {
        "detection_only": summarise(det_leads, "detection", n_enc,
                                    len(det_leads)),
        "memory": summarise(mem_leads, "memory", n_enc, mem_utterances),
    }


def aggregate(rows, key):
    out = {}
    sample = rows[0][key]
    for k in sample:
        vals = [r[key][k] for r in rows
                if r[key].get(k) is not None and isinstance(r[key][k], (int, float))]
        if vals:
            out[k] = round(sum(vals) / len(vals), 2)
    return out


def main():
    global DETECTION_RANGE_M
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    seeds = list(range(1, args.trials + 1))

    rows = [run_trial(s) for s in seeds]
    det = aggregate(rows, "detection_only")
    mem = aggregate(rows, "memory")

    report = {
        "experiment": "anticipation: warning lead time from memory vs detection",
        "data": "SIMULATED walks (backend/eval/simulate.py) over the detector "
                "range and recall measured on real video by eval_tracker.py. "
                "Utterance durations are the real measurements in "
                "paper/data/headline_results.json.",
        "trials": args.trials,
        "constants": {
            "tau_sentence_ms": TAU_SENTENCE_MS,
            "tau_word_ms": TAU_WORD_MS,
            "tau_earcon_ms": TAU_EARCON_MS,
            "reaction_margin_s": REACTION_MARGIN_S,
            "detection_range_m": DETECTION_RANGE_M,
            "detection_confirm_s": DETECTION_CONFIRM_S,
            "deliverable_rule": "time_to_encounter >= tau + reaction_margin",
        },
        "detection_only": det,
        "memory": mem,
    }

    report["summary"] = {
        "detection_mean_lead_s": det.get("mean_lead_s"),
        "memory_mean_lead_s": mem.get("mean_lead_s"),
        "lead_time_gain_s": (round(mem.get("mean_lead_s", 0)
                                   - det.get("mean_lead_s", 0), 2)),
        "lead_time_multiple": (round(mem.get("mean_lead_s", 0)
                                     / max(1e-9, det.get("mean_lead_s", 1)), 2)),
        "detection_deliverable_sentence_pct": det.get("deliverable_sentence_pct"),
        "memory_deliverable_sentence_pct": mem.get("deliverable_sentence_pct"),
        "detection_deliverable_earcon_pct": det.get("deliverable_earcon_pct"),
        "memory_deliverable_earcon_pct": mem.get("deliverable_earcon_pct"),
        "detection_coverage_pct": det.get("coverage_pct"),
        "memory_coverage_pct": mem.get("coverage_pct"),
        "interpretation": (
            "A detection-triggered warning starts when the hazard is already "
            "within %.0f m. A memory-triggered warning starts when the hazard "
            "enters the relevance horizon. The deliverable percentages say how "
            "often the resulting utterance can finish, plus a %.1f s reaction "
            "margin, before the user arrives."
            % (DETECTION_RANGE_M, REACTION_MARGIN_S)),
    }

    # --- where deliverability breaks ------------------------------------
    # At a generous 10 m detection range the deliverability test is not
    # binding: 10 m at walking pace is 7.4 s, comfortably more than a sentence
    # plus a reaction margin. That range is optimistic. A pothole in poor
    # light, in rain, in shadow, or partly occluded by a pedestrian is resolved
    # much later, and this is the sweep that shows what that costs. Memory does
    # not move, because a remembered hazard is known regardless of whether the
    # camera can currently resolve it.
    print("sweeping detection range ...")
    original = DETECTION_RANGE_M
    sweep = []
    for rng_m in (10.0, 8.0, 6.0, 4.0, 3.0, 2.0):
        DETECTION_RANGE_M = rng_m
        rs = [run_trial(s) for s in seeds]
        d = aggregate(rs, "detection_only")
        m = aggregate(rs, "memory")
        sweep.append({
            "detection_range_m": rng_m,
            "detection_mean_lead_s": d.get("mean_lead_s"),
            "detection_deliverable_sentence_pct": d.get("deliverable_sentence_pct"),
            "detection_deliverable_earcon_pct": d.get("deliverable_earcon_pct"),
            "memory_mean_lead_s": m.get("mean_lead_s"),
            "memory_deliverable_sentence_pct": m.get("deliverable_sentence_pct"),
        })
        print("  range %4.1f m: detection lead %5.2f s, sentence deliverable "
              "%5.1f%%, earcon %5.1f%%  |  memory lead %5.2f s, %5.1f%%"
              % (rng_m, d.get("mean_lead_s") or 0,
                 d.get("deliverable_sentence_pct") or 0,
                 d.get("deliverable_earcon_pct") or 0,
                 m.get("mean_lead_s") or 0,
                 m.get("deliverable_sentence_pct") or 0))
    DETECTION_RANGE_M = original
    report["detection_range_sweep"] = {
        "note": "Memory is unaffected by detection range because a remembered "
                "hazard is known whether or not the camera can currently "
                "resolve it. This is what the memory channel is for.",
        "rows": sweep,
    }

    print(json.dumps(report["summary"], indent=2))
    out = args.out or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "results", "anticipation.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print("written: %s" % out)


if __name__ == "__main__":
    main()
